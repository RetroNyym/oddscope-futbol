"""Seçilen maçın oran hareketi ve kişisel analiz defteri."""
import sqlite3
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox

import research
import research_ui
import db
from forecasts import TR
from widgets import add_tree, fmt


def connection():
    con = db.get_conn()
    con.execute("""CREATE TABLE IF NOT EXISTS odds_notes (
        id INTEGER PRIMARY KEY, saved REAL NOT NULL, source_time REAL,
        event TEXT NOT NULL, match TEXT NOT NULL, market TEXT NOT NULL,
        outcome TEXT NOT NULL, opening REAL, current REAL NOT NULL, note TEXT NOT NULL)""")
    if "kickoff" not in {r[1] for r in con.execute("PRAGMA table_info(odds_notes)")}:
        con.execute("ALTER TABLE odds_notes ADD COLUMN kickoff REAL")
    return con


def stamp(value):
    return datetime.fromtimestamp(value, TR).strftime("%d.%m.%Y %H:%M") if value else "–"


def movement(opening, current):
    if not opening or not current:
        return "–"
    return f"{(current / opening - 1) * 100:+.1f}%"


def history(parent):
    win = tk.Toplevel(parent)
    win.title("Oran kayıtlarım")
    win.geometry("990x440")
    cols = [("time","Kayıt · TSİ",125,"w"),("source","Bülten · TSİ",125,"w"),
            ("match","Maç",180,"w"),("market","Market",105,"w"),("side","Seçim",65,"w"),
            ("open","Açılış",62,"e"),("now","Oran",55,"e"),("change","Değişim",70,"e"),("result","Sonuç",100,"w"),("note","Notum",180,"w")]
    frame, table = add_tree(win, cols)
    frame.pack(fill="both", expand=True, padx=10, pady=10)
    connection()
    rows = research.connection().execute("""SELECT n.*,g.state,g.hs,g.vs FROM odds_notes n
            LEFT JOIN settled_games g ON g.event=n.event ORDER BY n.id DESC""").fetchall()
    period=ttk.Combobox(win,state="readonly",values=("Tümü","Bugün","Bu ay"),width=12)
    period.current(0)
    period.pack(anchor="w")
    summary=ttk.Label(win)
    summary.pack(anchor="w")
    def render(*_):
        table.delete(*table.get_children())
        outcomes=[]
        today=datetime.now(TR).date()
        for r in rows:
            day=datetime.fromtimestamp(r["saved"],TR).date()
            if period.get()=="Bugün" and day!=today or period.get()=="Bu ay" and (day.year,day.month)!=(today.year,today.month):
                continue
            result=research.status(r["market"],r["outcome"],r["state"],r["hs"],r["vs"])
            outcomes.append(result)
            table.insert("", "end", values=(stamp(r["saved"]),stamp(r["source_time"]),r["match"],r["market"],r["outcome"],
                fmt(r["opening"]) or "–",fmt(r["current"]),movement(r["opening"],r["current"]),result,r["note"]))
        hit=outcomes.count("İsabetli")
        settled=hit+outcomes.count("İsabetsiz")
        rate=f"%{100*hit/settled:.1f}" if settled else "–"
        summary.configure(text=f"{hit}/{settled} isabet · {rate} · {outcomes.count('Bekliyor')} bekleyen · "
                               f"{outcomes.count('İade')} iade · {outcomes.count('Değerlendirme dışı')} değerlendirme dışı")
    period.bind("<<ComboboxSelected>>",render)
    render()
    if not table.get_children():
        ttk.Label(win, text="Henüz kayıt yok. Bir maçın oran analizinden ilk kaydınızı ekleyin.").pack(pady=10)


def analyze(parent, event, row, source_time, preferred,special=False):
    win = tk.Toplevel(parent)
    match = f"{row['home']} – {row['away']}"
    win.title(f"Oran analizi · {match}")
    win.geometry("920x600")
    book=ttk.Notebook(win)
    book.pack(fill="both",expand=True)
    panel = ttk.Frame(book, padding=14)
    book.add(panel,text="Oran analizi")
    import score_model
    score_model.forecast_tab(book,event,row)
    if special:book.select(1)
    research_ui.archive_tabs(book,event,row)
    from native_pro import ArchiveContext
    club=ArchiveContext(book)
    book.add(club,text="Club geçmişi")
    def show_club(*_):
        if book.select()==str(club):
            club.show(row)
    book.bind("<<NotebookTabChanged>>",show_club,add="+")

    ttk.Label(panel, text=match, style="Title.TLabel").pack(anchor="w")
    ttk.Label(panel, text=f"{row['league']}   ·   Bülten {stamp(source_time)} TSİ").pack(anchor="w", pady=(0,10))
    cols = [("market","Market",160,"w"),("side","Seçim",72,"w"),("open","Açılış",70,"e"),
            ("now","Güncel",70,"e"),("change","Değişim",80,"e"),("prob","İma edilen¹",90,"e")]
    frame, table = add_tree(panel, cols, height=9)
    frame.pack(fill="both", expand=True)
    quotes = {}
    initial = None
    for market, options in row["odds"].items():
        for side, (opening, current) in options.items():
            if not current or current < 1:
                continue
            iid = table.insert("", "end", values=(market,side,fmt(opening) or "–",fmt(current),
                                                 movement(opening,current),f"%{100/current:.1f}"))
            quotes[iid] = (market,side,opening,current)
            if tuple(preferred[:2]) == (market, side):
                initial = iid
    ttk.Label(panel, text="¹ Oranın ima ettiği olasılık (1 / oran), bahis şirketi marjını içerir.").pack(anchor="w", pady=6)
    ttk.Label(panel, text="Analiz notum").pack(anchor="w")
    note = ttk.Entry(panel)
    note.pack(fill="x", pady=4)
    status = ttk.Label(panel)
    status.pack(anchor="w")

    def save():
        selected = table.selection()
        if not selected:
            return
        if row.get("state") in ("4","6","12","17") or research.connection().execute("SELECT 1 FROM settled_games WHERE event=?",(event,)).fetchone():
            status.configure(text="Sonucu belli olan maça yeni tahmin kaydedilemez.")
            return
        con = connection()
        try:
            with con:
                con.execute("""INSERT INTO odds_notes
                    (saved,source_time,event,match,market,outcome,opening,current,note,kickoff)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""", (time.time(),source_time,event,match,*quotes[selected[0]],note.get().strip(),row["ts"]))
        except sqlite3.Error as exc:
            messagebox.showerror("Kayıt başarısız", str(exc), parent=win)
            return
        win.destroy()
        history(parent)

    alertbar=ttk.Frame(panel);alertbar.pack(fill="x",pady=3)
    direction=ttk.Combobox(alertbar,state="readonly",values=("≥","≤"),width=4)
    direction.current(0);direction.pack(side="left")
    threshold=ttk.Entry(alertbar,width=8);threshold.pack(side="left",padx=4)
    def arm():
        from odds_filters import odds_range
        if not table.selection():return
        try:
            value,_=odds_range(threshold.get(),"")
            if value is None:raise ValueError
        except ValueError:
            status.configure(text="Uyarı için geçerli bir oran eşiği girin.");return
        market,side,_,_=quotes[table.selection()[0]]
        con=research.connection()
        with con:
            con.execute("INSERT OR REPLACE INTO alerts VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                        (event,market,side,direction.get(),value,match,time.time()))
        status.configure(text=f"{market} {side} · {direction.get()} {value} oran uyarısı kuruldu.")
    ttk.Button(alertbar,text="Seçili orana uyarı kur",command=arm).pack(side="left")
    button = ttk.Button(panel, text="Seçili oranı ve notumu kaydet", command=save)
    button.pack(anchor="e")
    if quotes:
        initial = initial or next(iter(quotes))
        table.selection_set(initial)
        table.see(initial)
    else:
        status.configure(text="Bu maç için kaydedilebilir güncel oran yok.")
        button.state(["disabled"])
