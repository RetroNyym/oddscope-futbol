"""Statof public fixtures and Turkish notes on football-docs metric cards."""
import json
import queue
import threading
import tkinter as tk
import webbrowser
from datetime import date, datetime
from tkinter import ttk

import requests

import forecasts
from widgets import add_tree

CARDS = {
    "xg": ("xG · Beklenen gol", "Her şutun gol olma olasılığı hesaplanır. Bu olasılıkların toplamı üretilen pozisyonların kalitesini gösterir. Değer sağlayıcının modeline bağlıdır."),
    "npxg": ("npxG · Penaltısız beklenen gol", "Penaltılar çıkarıldıktan sonra kalan şutların xG toplamıdır."),
    "xa": ("xA · Beklenen asist", "Tamamlanan bir pasın gol pasına dönüşme olasılığını pasın özelliklerinden tahmin eder."),
    "xg_assisted": ("Şuta hazırlık · xG assisted", "Pası izleyen şutun xG değeri pası veren oyuncuya yazılır."),
    "ppda": ("PPDA · Pres yoğunluğu", "Pres bölgesinde rakibin yaptığı pas sayısı aynı bölgedeki savunma aksiyonlarına bölünür. Daha düşük değer genellikle daha yoğun prese işaret eder."),
    "field_tilt": ("Hücum bölgesi payı", "İki takımın hücum üçte birindeki toplam pas veya topa temasları içinde takımın payıdır. Karşılaştırırken aynı olay tanımını kullanın."),
    "pass_completion": ("İsabetli pas yüzdesi", "Takım arkadaşına ulaşan pas sayısının denenen pas sayısına oranıdır."),
    "progressive_carries": ("İlerletici top taşıma", "Oyuncunun topla koşarak rakip kaleye belirgin biçimde yaklaştığı hareketler sayılır. Mesafe eşiği sağlayıcıya bağlıdır."),
    "progressive_passes": ("İlerletici pas", "Topu rakip kaleye belirgin biçimde yaklaştıran paslar sayılır. Mesafe eşiği sağlayıcıya bağlıdır."),
    "xt": ("xT · Beklenen tehdit", "Topun hareket öncesi ve sonrasındaki saha bölgelerinin gol üretme değerleri arasındaki farktır."),
    "vaep": ("VAEP · Aksiyon değeri", "Topla yapılan hareketin takımın kısa vadede gol atma ve gol yeme olasılıklarını nasıl değiştirdiğini birlikte değerlendirir."),
}


def fetch(day, team="", league=""):
    args = dict(date=day, timezone="Europe/Istanbul", limit=50)
    args.update({k:v for k,v in (("team",team),("league",league)) if v})
    response = requests.post("https://statof.com/api/mcp",
        headers={"Accept":"application/json, text/event-stream"},
        json={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_fixtures","arguments":args}},
        timeout=(5, 20))
    response.raise_for_status()
    raw = response.content.decode("utf-8-sig")
    if "text/event-stream" in response.headers.get("Content-Type",""):
        raw = next((line[5:] for line in raw.splitlines() if line.startswith("data:")), "")
    result = json.loads(raw).get("result", {})
    data = result.get("structuredContent") or {}
    if result.get("isError") or not isinstance(data.get("matches"), list) or data.get("from") != day:
        raise ValueError("Kaynak bu sorgu için fikstür döndürmedi.")
    return data


def window(parent):
    win = tk.Toplevel(parent)
    win.title("Futbol veri merkezi")
    win.geometry("950x530")
    book = ttk.Notebook(win)
    book.pack(fill="both", expand=True, padx=10, pady=10)
    fixtures = ttk.Frame(book, padding=8)
    guide = ttk.Frame(book, padding=8)
    book.add(fixtures, text="Statof fikstürü")
    book.add(guide, text="Metrik rehberi")
    bar = ttk.Frame(fixtures)
    bar.pack(fill="x")
    fields = []
    for label, value in (("Tarih",datetime.now(forecasts.TR).date().isoformat()),("Takım",""),("Lig","")):
        ttk.Label(bar,text=label).pack(side="left")
        entry = ttk.Entry(bar,width=16)
        entry.pack(side="left",padx=(3,8))
        entry.insert(0,value)
        fields.append(entry)
    status = ttk.Label(fixtures, wraplength=850)
    status.pack(anchor="w",pady=7)
    frame, table = add_tree(fixtures, [(k,title,width,"w") for k,title,width in (
        ("time","Başlama · TSİ",115),("league","Lig",120),("match","Maç",225),("state","Durum",135),
        ("ht","İY",50),("ft","Skor",50),("ref","Hakem",125))])
    frame.pack(fill="both",expand=True)
    def open_match(*_):
        selected = table.selection()
        if selected and selected[0].isdigit():
            webbrowser.open("https://statof.com/match/"+selected[0])
    table.bind("<Double-1>",open_match)
    ttk.Button(fixtures,text="Seçili maçı Statof’ta aç",command=open_match).pack(anchor="e",pady=4)
    inbox = queue.Queue()
    states = {"finished":"Bitti","scheduled":"Planlandı","upcoming":"Planlandı","in_play_or_awaiting_result":"Oynanıyor / sonuç bekleniyor"}
    def poll():
        try:
            data, error = inbox.get_nowait()
        except queue.Empty:
            win.after(150,poll)
            return
        button.state(["!disabled"])
        if error:
            status.configure(text=error)
            return
        for row in data["matches"]:
            table.insert("","end",iid=str(row["id"]),values=(row.get("kickoff_local","–"),row["league"],
                row["home"]+" – "+row["away"],states.get(row["status"],row["status"]),row.get("ht_score") or "–",
                row.get("score") or "–",row.get("referee") or "–"))
        stamp = data.get("data_as_of")
        when = datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone(forecasts.TR).strftime("%d.%m %H:%M") if stamp else "–"
        note = " · İlk 50 maç gösteriliyor. Takım veya lig girerek daraltın." if data.get("truncated") else ""
        status.configure(text=f"{len(data['matches'])} maç · Kaynak güncellemesi {when} TSİ{note}")
    def refresh(*_):
        if button.instate(["disabled"]): return
        args = [f.get().strip() for f in fields]
        try:
            args[0] = date.fromisoformat(args[0]).isoformat()
        except ValueError:
            status.configure(text="Tarihi YYYY-AA-GG biçiminde girin.")
            return
        table.delete(*table.get_children())
        button.state(["disabled"])
        status.configure(text="Statof fikstürü alınıyor…")
        def work():
            try:
                inbox.put((fetch(*args),None))
            except (requests.RequestException, ValueError) as err:
                inbox.put((None,"Fikstür alınamadı. "+str(err)))
        threading.Thread(target=work,daemon=True).start()
        win.after(150,poll)
    button = ttk.Button(bar,text="Fikstürü getir",command=refresh)
    button.pack(side="left")
    for entry in fields: entry.bind("<Return>",refresh)
    metric = ttk.Combobox(guide,state="readonly",values=[v[0] for v in CARDS.values()],width=42)
    metric.pack(anchor="w")
    metric.current(0)
    detail = ttk.Label(guide,wraplength=650,padding=(0,16))
    detail.pack(anchor="w")
    def selected(): return list(CARDS)[metric.current()]
    def explain(*_): detail.configure(text=CARDS[selected()][1])
    metric.bind("<<ComboboxSelected>>",explain)
    explain()
    ttk.Button(guide,text="football-docs kaynak kartını aç", command=lambda:webbrowser.open(
        "https://github.com/withqwerty/football-docs/blob/main/docs/metric-cards/"+selected()+".md")).pack(anchor="w")
    refresh()
    return win
