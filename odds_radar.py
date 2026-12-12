"""Public football prices and match lines with explicit source and market phase."""
import json
import math
import re
import time
import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import requests
from bs4 import BeautifulSoup

import db
import macnet
from forecasts import TR
from odds_filters import odds_range, search_key
from widgets import add_tree

LIVE_URL="https://sports.bzzoiro.com/odds-pro/live-example.json"
LINES_URL="https://www.totalcorner.com/match/today"
BOOK_URL="https://www.oranmerkezi.com/index.php/giris/bookmakerorananalizi/futbol.html"
LIVE="Canlı büro oranları"
BOARD="Bülten hareketleri"
LINES="Canlı maç çizgileri"
BOOKS="Büro kataloğu"


def number(value):
    try:n=float(value)
    except (ValueError,TypeError):return None
    return n if math.isfinite(n) and n>1 else None


def catalogue(html):
    soup=BeautifulSoup(html,"html.parser")
    options=soup.select("select[name=bookmaker] option[value]")
    names=sorted({o.get_text(strip=True).replace("\u200c","") for o in options if o["value"]})
    if not names:raise ValueError("Büro listesi bulunamadı")
    return names


def live_prices(payload):
    if "state" not in payload:raise ValueError("Canlı akış biçimi tanınmadı")
    rows=[]
    if payload["state"]!="live":return rows
    m=payload["match"]
    for tab in payload["tabs"]:
        market={"1x2":"Maç Sonucu","total":"Alt/Üst","btts":"Karşılıklı Gol","ah":"Asya handikapı","1h":"İlk yarı"}.get(tab["key"],tab["title"])
        for p in tab["prices"]:
            for k,label in zip(tab["outcomes"],tab["labels"]):
                price=number(p["odds"].get(k))
                if price is None:continue
                opening=number((p.get("opening") or {}).get(k))
                rows.append(dict(league=m["league"],match=m["home"]+" – "+m["away"],book=p["bookmaker"],
                    market=market,line=str(tab.get("line") or ""),side={"Over":"Üst","Under":"Alt","Yes":"Var","No":"Yok","Home":"Ev","Away":"Dep"}.get(label,label),
                    opening=opening,price=price,minute=m.get("minute"),score="–".join(map(str,m.get("score") or [])),
                    ts=p.get("changed_at") or payload.get("updated_at")))
    return rows


def bulletin(snap):
    now=time.time()
    for r in snap["rows"].values():
        if r["state"]!="0" or r["ts"]<=now:continue
        for market,options in r["odds"].items():
            for side,(opening,price) in options.items():
                if price:
                    yield dict(league=r["league"],match=r["home"]+" – "+r["away"],book="İddaa bülteni",market=market,line="",
                        side=side,opening=opening,price=price,ts=r.get("observed") or snap["received"],score="",minute=None)


def lines(html):
    soup=BeautifulSoup(html,"html.parser")
    table=soup.select_one("#inplay_match_table")
    if table is None:raise ValueError("Canlı maç tablosu bulunamadı")
    output=[]
    for tr in table.select("tr[data-match_id]"):
        def cell(selector):
            node=tr.select_one(selector)
            return node.get_text(" ",strip=True) if node else ""
        state=cell(".match_status")
        if not re.fullmatch(r"(?:\d{1,3}(?:\s*\+\s*\d+)?['′]?|HT)",state):continue
        output.append((cell(".td_league"),cell(".match_home a")+" – "+cell(".match_away a"),state,cell(".match_goal"),
            cell(".match_handicap"),cell(".match_total_goal_div"),cell(".match_corner"),cell(".match_total_corner_div"),cell(".match_dangerous_attacks_div")))
    return output


def fetch(mode):
    url={LIVE:LIVE_URL,LINES:LINES_URL,BOOKS:BOOK_URL}[mode]
    response=requests.get(url,timeout=(4,14))
    response.raise_for_status()
    source_time=None
    if mode==LIVE:
        payload=response.json()
        rows=live_prices(payload)
        source_time=payload.get("updated_at")
    elif mode==LINES:rows=lines(response.content)
    else:rows=catalogue(response.content)
    snap=dict(rows=rows,received=time.time(),source_time=source_time)
    db.set_meta("radar_"+mode,json.dumps(snap,ensure_ascii=False))
    return snap


def timestamp(value):
    if not value:return "–"
    if isinstance(value,str):
        try:value=datetime.fromisoformat(value.replace("Z","+00:00")).timestamp()
        except ValueError:return "–"
    return datetime.fromtimestamp(value,TR).strftime("%d.%m %H:%M:%S")


def movement(row):
    return 100*(row["price"]/row["opening"]-1) if row["opening"] else None


def best_prices(rows):
    result={}
    for row in rows:
        key=(row["league"],row["match"],row["market"],row["line"],row["side"])
        result[key]=max(result.get(key,0),row["price"])
    return result


def window(parent):
    win=tk.Toplevel(parent);win.title("Oran radarı");win.geometry("1190x660")
    head=ttk.Frame(win,padding=8);head.pack(fill="x")
    mode=ttk.Combobox(head,state="readonly",width=25,values=(LIVE,BOARD,LINES,BOOKS));mode.current(0);mode.pack(side="left")
    info=ttk.Label(win,style="Muted.TLabel",wraplength=1050);info.pack(anchor="w",padx=8)
    filters=ttk.Frame(win,padding=6);filters.pack(fill="x")
    def entry(title,width):
        ttk.Label(filters,text=title).pack(side="left")
        var=tk.StringVar();ttk.Entry(filters,width=width,textvariable=var).pack(side="left",padx=3);return var
    def combo(title,values,width):
        ttk.Label(filters,text=title).pack(side="left")
        box=ttk.Combobox(filters,state="readonly",width=width,values=values);box.current(0);box.pack(side="left",padx=3);return box
    search=entry("Ara",16);book=combo("Büro",["Tümü"],14);market=combo("Market",["Tümü"],16)
    side=combo("Seçim",["Tümü"],8);direction=combo("Açılışa göre",["Tümü","Düşen","Artan","Sabit"],8)
    low=entry("Min",6);high=entry("Maks",6)
    best=tk.BooleanVar()
    best_button=ttk.Checkbutton(head,text="Her seçimde en iyi oran",variable=best)
    best_button.pack(side="left",padx=5)
    minutes=ttk.Frame(win)
    ttk.Label(minutes,text="Dakika aralığı").pack(side="left")
    start_min=tk.StringVar();end_min=tk.StringVar()
    for var in (start_min,end_min):ttk.Entry(minutes,width=5,textvariable=var).pack(side="left",padx=2)
    frame,table=add_tree(win,[("league","Lig",105,"w"),("match","Maç",170,"w"),("clock","Dk / Skor",75,"w"),
        ("book","Büro",95,"w"),("market","Market / çizgi",120,"w"),("side","Seçim",55,"w"),("open","İlk",54,"e"),("now","Oran",55,"e"),
        ("move","Fark %",65,"e"),("time","Veri · TSİ",120,"w")]);frame.pack(fill="both",expand=True)
    aux,other=add_tree(win,[("league","Lig",110,"w"),("match","Maç",190,"w"),("state","Dk",45,"e"),("score","Skor",58,"e"),
        ("ah","Handikap",90,"w"),("goal","Gol çizgisi",90,"w"),("corner","Korner",85,"w"),("cline","Korner çizgisi",95,"w"),("attack","Tehlikeli atak",95,"w")])
    cat,catalog=add_tree(win,[("book","OranMerkezi büro adı",190,"w")])
    snapshots={k:json.loads(db.get_meta("radar_"+k,"{}")) for k in (LIVE,LINES,BOOKS)}
    pending=set();messages=queue.Queue();errors={};prev=[None]
    def choices(box,values):
        options=["Tümü",*sorted(set(values))]
        box.configure(values=options)
        if box.get() not in options:box.current(0)
    board_rows=[None,[]]
    def render(*_):
        key=mode.get();first=(prev[0]!=key);prices=key in (BOARD,LIVE)
        if key!=prev[0]:
            prev[0]=key
            for box in (book,market,side,direction):box.current(0)
            for widget in (minutes,frame,aux,cat):widget.pack_forget()
            if key in (LIVE,LINES):minutes.pack(fill="x",padx=8)
            best_button.configure(state="normal" if key==LIVE else "disabled")
            {BOOKS:cat,LINES:aux,LIVE:frame,BOARD:frame}[key].pack(fill="both",expand=True)
        query=search_key(search.get());snap=snapshots.get(key,{})
        note=errors.get(key) or ("Yenileniyor…" if key in pending else "")
        if key==BOARD:
            snap=snapshots.get(BOARD)
            if not snap:snap=snapshots[BOARD]=macnet.cached("board")
            if board_rows[0] is not snap:
                board_rows[:]=[snap,list(bulletin(snap))]
            rows=board_rows[1]
        else:rows=snap.get("rows",[])
        for box in (book,market,side,direction):box.configure(state="readonly" if prices else "disabled")
        try:
            min_m,max_m=[int(v.get().strip()) if v.get().strip() else None for v in (start_min,end_min)] if key in (LIVE,LINES) else (None,None)
            if (min_m is not None and min_m<0 or max_m is not None and max_m<0 or min_m is not None and max_m is not None and min_m>max_m):raise ValueError
        except ValueError:
            table.delete(*table.get_children());other.delete(*other.get_children())
            info.configure(text="Dakika aralığını kontrol edin.");return
        def minute_ok(value):
            if min_m is None and max_m is None:return True
            if not re.fullmatch(r"\d+(?:\s*\+\s*\d+)?['′]?",str(value)):return False
            minute=sum(map(int,re.findall(r"\d+",str(value))))
            return (min_m is None or minute>=min_m) and (max_m is None or minute<=max_m)
        if not prices:
            view=catalog if key==BOOKS else other
            view.delete(*view.get_children())
            for r in rows:
                values=(r,) if key==BOOKS else r
                if key==LINES and not minute_ok(r[2]):continue
                if query in search_key(" ".join(values)):view.insert("","end",values=values)
            count=len(view.get_children())
        else:
            choices(book,(r["book"] for r in rows))
            choices(market,(r["market"] for r in rows))
            if first and key==BOARD and any(r["market"]=="Maç Sonucu" for r in rows):market.set("Maç Sonucu")
            choices(side,(r["side"] for r in rows if market.get() in ("Tümü",r["market"])))
            table.delete(*table.get_children())
            try:l,h=odds_range(low.get(),high.get())
            except ValueError:info.configure(text="Oran aralığını kontrol edin.");return
            maximum=best_prices(rows) if key==LIVE and best.get() else {}
            filtered=[]
            for r in rows:
                if book.get() not in ("Tümü",r["book"]) or market.get() not in ("Tümü",r["market"]) or side.get() not in ("Tümü",r["side"]):continue
                if query not in search_key(r["league"]+" "+r["match"]+" "+r["book"]):continue
                price=r["price"];diff=movement(r)
                if key==LIVE and not minute_ok(r["minute"]):continue
                if maximum and price!=maximum[(r["league"],r["match"],r["market"],r["line"],r["side"])]:continue
                if l is not None and price<l or h is not None and price>h:continue
                if direction.get()!="Tümü" and (diff is None or direction.get()!=("Artan" if diff>0 else "Düşen" if diff<0 else "Sabit")):continue
                filtered.append((r,diff))
            filtered.sort(key=lambda pair:abs(pair[1] or 0),reverse=True)
            for r,diff in filtered[:2000]:
                table.insert("","end",values=(r["league"],r["match"],f"{r['minute'] or ''}  {r['score']}",r["book"],
                    (r["market"]+" "+r["line"]).strip(),r["side"],f"{r['opening']:.2f}" if r["opening"] else "–",
                    f"{r['price']:.2f}",f"{diff:+.1f}" if diff is not None else "–",timestamp(r["ts"])))
            count=len(filtered)
        source={BOARD:"MacSonuclari1 · Maç öncesi",LIVE:"BSD · Açık yayın: bir maç, market başına en fazla 8 büro",LINES:"TotalCorner · Kaynaktaki canlı çizgiler ve skorlar",BOOKS:"OranMerkezi · Katalog (fiyat içermez)"}[key]
        if key==LIVE and snap.get("source_time"):
            try:age=time.time()-datetime.fromisoformat(snap["source_time"].replace("Z","+00:00")).timestamp()
            except ValueError:age=float("inf")
            if age>120:note+=" · Gecikmiş kaynak kaydı"
        shown=" · İlk 2000 satır gösteriliyor" if prices and count>2000 else ""
        info.configure(text=f"{source} · {count} sonuç{shown} · Kaynak/son alım {timestamp(snap.get('source_time') or snap.get('received'))} TSİ   {note}")
    def refresh(*_):
        key=mode.get()
        if key in pending:return
        pending.add(key);render()
        def work():
            try:messages.put((key,macnet.download("board") if key==BOARD else fetch(key),""))
            except (requests.RequestException,KeyError,TypeError,ValueError) as exc:messages.put((key,None,f"Güncellenemedi · Son kayıt ({type(exc).__name__})"))
        threading.Thread(target=work,daemon=True).start()
    def switch(*_):
        render()
        if mode.get()!=BOARD and time.time()-snapshots.get(mode.get(),{}).get("received",0)>30:refresh()
    def poll():
        while not messages.empty():
            key,snap,error=messages.get_nowait();pending.discard(key);errors[key]=error
            if snap:snapshots[key]=snap
            if mode.get()==key:render()
        win.after(400,poll)
    def auto():
        if mode.get()==LIVE:refresh()
        win.after(30000,auto)
    ttk.Button(head,text="Yenile",command=refresh).pack(side="left",padx=5)
    mode.bind("<<ComboboxSelected>>",switch)
    for box in (book,market,side,direction):box.bind("<<ComboboxSelected>>",render)
    best_button.configure(command=render)
    for var in (search,low,high,start_min,end_min):var.trace_add("write",render)
    switch();poll();win.after(30000,auto)

