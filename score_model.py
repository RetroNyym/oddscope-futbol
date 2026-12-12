"""Empirical score and HT/FT distributions from completed, comparable fixtures."""
import json
import re
import time
from collections import Counter
from datetime import datetime, timedelta

import db
import forecasts
import research

_cache = None


def half(value):
    match=re.fullmatch(r"\s*(\d+)\s*[-:]\s*(\d+)\s*",str(value))
    return tuple(map(int,match.groups())) if match else None


def examples():
    global _cache
    con=research.connection()
    if _cache and _cache[0] is con and time.monotonic()-_cache[1]<60:
        return _cache[2]
    con.execute("CREATE TABLE IF NOT EXISTS halftime_archive(event TEXT PRIMARY KEY,h INTEGER,a INTEGER)")
    data={}
    for r in con.execute("""SELECT g.*,p.h,p.a FROM archive_games g LEFT JOIN halftime_archive p USING(event)
        ORDER BY g.event"""):
        vec=forecasts.vector(json.loads(r["odds"]))
        if vec:
            key=(r["ts"],r["home"].casefold(),r["away"].casefold())
            part=None if r["h"] is None else (r["h"],r["a"])
            if key not in data or part:
                data[key]=(r["ts"],vec,r["hs"],r["vs"],part)
    for blob, in con.execute("SELECT value FROM meta WHERE key LIKE 'book_archive_%'"):
        for g in json.loads(blob):
            try:
                day=g["Date"]
                date=datetime.strptime(day,"%d/%m/%Y" if len(day)==10 else "%d/%m/%y").replace(tzinfo=forecasts.TR)
                ts=(date+timedelta(days=1)).timestamp()
                vec=forecasts.vector({k:float(g["B365"+v]) for k,v in zip(forecasts.OUTCOMES,"HDA")})
                h,a=int(g["FTHG"]),int(g["FTAG"])
                ht=(int(g["HTHG"]),int(g["HTAG"]))
                if vec and 0<=ht[0]<=h and 0<=ht[1]<=a:
                    data.setdefault((ts,g["HomeTeam"].casefold(),g["AwayTeam"].casefold()),(ts,vec,h,a,ht))
            except (TypeError,ValueError,KeyError):
                continue
    _cache=con,time.monotonic(),list(data.values())
    return _cache[2]


def predict(row,now=None):
    now=time.time() if now is None else now
    if row["state"]!="0" or row["ts"]<=now:return {}
    target=forecasts.vector({s:q[1] for s,q in row["odds"].get("Maç Sonucu",{}).items()})
    if target is None:return {}
    ranked=sorted((g for g in examples() if g[0]+6*3600<min(now,row["ts"])),key=lambda g:sum((a-b)**2 for a,b in zip(target,g[1])))
    output={}
    for market in ("Maç Skoru","İlk Yarı/Maç Sonucu"):
        sample=[g for g in ranked if market=="Maç Skoru" or g[4] is not None][:120]
        if len(sample)<30:continue
        counts=Counter()
        for _,_,h,a,ht in sample:
            label=f"{h}:{a}" if market=="Maç Skoru" else forecasts.outcome(*ht)+"/"+forecasts.outcome(h,a)
            counts[label]+=1
        if market=="İlk Yarı/Maç Sonucu":
            for a in forecasts.OUTCOMES:
                for b in forecasts.OUTCOMES:counts.setdefault(a+"/"+b,0)
        prices=row["odds"].get(market,{})
        output[market]=[(s,n/len(sample),prices.get(s.replace("X","0"),prices.get(s,[None,None]))[1],n,len(sample))
            for s,n in sorted(counts.items(),key=lambda item:(-item[1],item[0]))]
    return output


def for_event(event,row):
    con=research.connection()
    con.execute("""CREATE TABLE IF NOT EXISTS special_forecasts(event TEXT PRIMARY KEY,kickoff REAL,
        saved REAL,choices TEXT,CHECK(saved<kickoff))""")
    saved=con.execute("SELECT choices FROM special_forecasts WHERE event=? AND kickoff=?",(event,row["ts"])).fetchone()
    if saved:return json.loads(saved[0])
    now=time.time()
    choices=predict(row,now)
    if choices and row.get("observed") and 0<=now-row["observed"]<=3600 and time.time()<row["ts"]:
        with con:
            con.execute("INSERT OR IGNORE INTO special_forecasts VALUES(?,?,?,?)",(event,row["ts"],now,json.dumps(choices)))
    return choices


def forecast_tab(book,event,row):
    from tkinter import ttk
    from widgets import add_tree
    pane=ttk.Frame(book,padding=10)
    book.add(pane,text="Skor ve İY/MS")
    head=ttk.Frame(pane);head.pack(fill="x")
    ttk.Label(head,text="Oran filtresi").pack(side="left")
    odds=ttk.Combobox(head,state="readonly",values=("Tümü","3,00 ve üzeri","5,00 ve üzeri","10,00 ve üzeri"),width=16)
    odds.current(0);odds.pack(side="left",padx=6)
    frame,table=add_tree(pane,[("market","Bahis türü",145,"w"),("pick","Seçim",70,"center"),
        ("prob","Model olasılığı",95,"e"),("price","Analiz anı oranı",85,"e"),("count","Görülme / maç",140,"e")])
    frame.pack(fill="both",expand=True,pady=8)
    choices=for_event(event,row)
    note=ttk.Label(pane,wraplength=830);note.pack(anchor="w")
    def render(*_):
        table.delete(*table.get_children())
        minimum=(0,3,5,10)[odds.current()]
        for market,items in choices.items():
            for side,p,quote,count,total in items:
                if minimum and (not quote or quote<minimum):continue
                table.insert("","end",values=(market,side,f"%{p*100:.1f}",f"{quote:.2f}" if quote else "–",f"{count} / {total}"))
        note.configure(text="Benzer maç öncesi 1-X-2 oranlarına sahip en fazla 120 bitmiş maçın sonuç sıklığı. İY/MS için devre skoru bilinen maçlar kullanılır."
                       if table.get_children() else "Bu seçim için yeterli geçmiş veri veya eşleşen oran yok.")
    odds.bind("<<ComboboxSelected>>",render);render()
