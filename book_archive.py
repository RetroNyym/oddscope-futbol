"""Downloadable football-data historical provider tables."""
import csv
import io
import json
import queue
import time
import zlib
import threading
import tkinter as tk
from tkinter import ttk

import db
import sources
from odds_filters import odds_range, search_key
from widgets import add_tree


BOOK_CODES={"B365":"Bet365","BFD":"Betfred","BMGM":"BetMGM","BV":"BetVictor","BW":"Bwin",
    "CL":"Coral","LB":"Ladbrokes","PS":"Pinnacle","PP":"Paddy Power","SKB":"Sky Bet","WH":"William Hill",
    "VC":"VC Bet","IW":"Interwetten","SB":"Sportingbet","SJ":"Stan James","GB":"Gamebookers",
    "1XB":"1xBet","BF":"Betfair","BFE":"Betfair Exchange","Max":"Piyasa maksimumu","Avg":"Piyasa ortalaması"}


def books_for(rows):
    codes=set()
    for r in rows:
        for k,v in r.items():
            if k and k.endswith("H") and v:
                for suffix in ("CH","H"):
                    prefix=k[:-len(suffix)]
                    if prefix in BOOK_CODES and k.endswith(suffix) and all(r.get(prefix+suffix[:-1]+side) for side in "HDA"):
                        codes.add(prefix)
                        break
    return {BOOK_CODES.get(code,code):code for code in sorted(codes)}


def archive_store():
    con=db.get_conn()
    con.execute("CREATE TABLE IF NOT EXISTS book_files(season TEXT,league TEXT,raw BLOB,saved REAL,PRIMARY KEY(season,league))")
    return con


def local_rows(season,league):
    row=archive_store().execute("SELECT raw FROM book_files WHERE season=? AND league=?",(season,league)).fetchone()
    if row:return list(csv.DictReader(io.StringIO(zlib.decompress(row[0]).decode("utf-8"))))
    return json.loads(db.get_meta("book_archive_"+season+league,"[]"))


def fetch(season,league,train=True):
    response=sources.mirror_csv(season,league)
    raw=sources.decode(response).lstrip("\ufeff")
    rows=list(csv.DictReader(io.StringIO(raw)))
    if not rows or "HomeTeam" not in rows[0]:
        raise ValueError("Lig ve sezon için arşiv yok.")
    con=archive_store()
    with con:con.execute("INSERT OR REPLACE INTO book_files VALUES(?,?,?,?)",(season,league,zlib.compress(raw.encode()),time.time()))
    # Interactive imports also supply the score model; bulk history stays compressed.
    if train or db.get_meta("book_archive_"+season+league,""):
        db.set_meta("book_archive_"+season+league,json.dumps(rows,ensure_ascii=False))
    return rows


def window(parent):
    win=tk.Toplevel(parent)
    win.title("Büro oran arşivi · Football-Data")
    win.geometry("980x560")
    top=ttk.Frame(win,padding=6);top.pack(fill="x")
    def choice(label,options,width):
        ttk.Label(top,text=label).pack(side="left")
        cb=ttk.Combobox(top,values=options,state="readonly",width=width)
        cb.current(0);cb.pack(side="left",padx=3)
        return cb
    leagues=sorted(sources.MIRROR_LEAGUES,key=lambda k:k!="T1")
    league=choice("Lig",[sources.MIRROR_LEAGUES[k][0] for k in leagues],17)
    season=choice("Sezon",[sources.SEASON_LABELS[k] for k in reversed(sources.SEASONS)],9)
    books={"Bet365":"B365"}
    season.current(0)
    book=choice("Büro",list(books),16)
    phase=choice("Oran",["İlk kayıt","Kapanış"],10)
    side=choice("MS",["1","X","2"],3)
    filters=ttk.Frame(win,padding=6);filters.pack(fill="x")
    def entry(label,width):
        ttk.Label(filters,text=label).pack(side="left")
        var=tk.StringVar()
        ttk.Entry(filters,textvariable=var,width=width).pack(side="left",padx=3)
        return var
    team=entry("Takım",18);low=entry("En az",7);high=entry("En çok",7)
    info=ttk.Label(win);info.pack(anchor="w",padx=8)
    f,table=add_tree(win,[("date","Tarih",90,"w"),("home","Ev sahibi",145,"w"),("away","Deplasman",145,"w"),
        ("1","MS 1",60,"e"),("X","MS X",60,"e"),("2","MS 2",60,"e"),("score","Skor",60,"center"),("won","Kazanan oran",100,"e")])
    f.pack(fill="both",expand=True,padx=6,pady=4)
    rows=[];feedback=[""];mail=queue.Queue()
    def render(*_):
        table.delete(*table.get_children())
        try:l,h=odds_range(low.get(),high.get())
        except ValueError:
            info.configure(text="Oran aralığını kontrol edin.");return
        cols=[books[book.get()]+("C" if phase.current() else "")+k for k in "HDA"]
        hits=total=0
        for r in rows:
            if search_key(team.get()) not in search_key(r["HomeTeam"]+" "+r["AwayTeam"]):continue
            prices=[r.get(c) or "–" for c in cols]
            try:price=float(prices[side.current()])
            except ValueError:continue
            if l is not None and price<l or h is not None and price>h:continue
            res=r.get("FTR")
            if res not in ("H","D","A"):continue
            idx="HDA".index(res);hits+=idx==side.current();total+=1
            table.insert("","end",values=(r["Date"],r["HomeTeam"],r["AwayTeam"],*prices,r["FTHG"]+" – "+r["FTAG"],prices[idx]))
        info.configure(text=f"{feedback[0]}   ·   {total} maç   ·   MS {side.get()} gerçekleşen {hits}/{total}")
    def key():
        return list(reversed(sources.SEASONS))[season.current()],leagues[league.current()]
    def cached(*_):
        rows[:]=local_rows(*key())
        books.clear()
        books.update(books_for(rows) or {"Bet365":"B365"})
        book.configure(values=list(books))
        if book.get() not in books:book.current(0)
        feedback[0]="Kayıtlı arşiv" if rows else "Bu lig ve sezonu yüklemek için Arşivi getir düğmesine basın."
        render()
    def download(all_leagues=False):
        pair=key()
        button.state(["disabled"]);batch.state(["disabled"])
        feedback[0]="Arşiv alınıyor…";render()
        def run():
            missing=[]
            targets=list(sources.MIRROR_LEAGUES) if all_leagues else [pair[1]]
            for target in targets:
                try:fetch(pair[0],target,train=not all_leagues)
                except Exception:missing.append(target)
            mail.put("Eksik ligler: "+", ".join(missing) if missing else f"{len(targets)} lig güncellendi.")
        def poll():
            if mail.empty():win.after(200,poll);return
            msg=mail.get();button.state(["!disabled"]);batch.state(["!disabled"]);cached()
            if msg:feedback[0]=msg;render()
        threading.Thread(target=run,daemon=True).start();win.after(200,poll)
    button=ttk.Button(filters,text="Arşivi getir",command=download);button.pack(side="left")
    batch=ttk.Button(filters,text="Sezonun tüm liglerini getir",command=lambda:download(True));batch.pack(side="left")
    for cb in (league,season):cb.bind("<<ComboboxSelected>>",cached)
    for cb in (book,phase,side):cb.bind("<<ComboboxSelected>>",render)
    for var in (team,low,high):var.trace_add("write",render)
    cached()

