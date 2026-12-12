"""League standings from ESPN, with cached results for offline viewing."""
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

import requests

import db
from match_center import stamp
from widgets import add_tree

LEAGUES={"Süper Lig":"tur.1","Premier League":"eng.1","La Liga":"esp.1","Bundesliga":"ger.1",
         "Serie A":"ita.1","Ligue 1":"fra.1"}
STATS=("rank","gamesPlayed","wins","ties","losses","pointsFor","pointsAgainst","pointDifferential","points")


def parse(data):
    rows=[]
    titles=[]
    for group in data.get("children",[]) or [data]:
        table=group.get("standings") or {}
        title=group.get("name") or table.get("seasonDisplayName","")
        if table.get("entries"):titles.append(title)
        for entry in table.get("entries",[]):
            team=entry.get("team",{}).get("displayName")
            if not team:continue
            stats={s["name"]:s.get("displayValue",s.get("value","–")) for s in entry.get("stats",[])}
            values=[stats.get(k,"–") for k in STATS]
            rows.append([values[0],team,*values[1:]])
    if not rows:raise ValueError("Lig tablosu boş")
    return {"title":" · ".join(titles),"rows":rows,"received":time.time()}


def fetch(code):
    response=requests.get(f"https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings",timeout=(4,10))
    response.raise_for_status()
    snapshot=parse(response.json())
    db.set_meta("standings_"+code,json.dumps(snapshot,ensure_ascii=False))
    return snapshot


def window(parent):
    win=tk.Toplevel(parent);win.title("Lig puan durumu");win.geometry("830x530")
    bar=ttk.Frame(win,padding=8);bar.pack(fill="x")
    pick=ttk.Combobox(bar,state="readonly",values=list(LEAGUES),width=20)
    pick.current(0);pick.pack(side="left")
    notice=ttk.Label(bar,style="Muted.TLabel");notice.pack(side="left",padx=8)
    frame,table=add_tree(win,[("rank","Sıra",50,"center"),("team","Takım",200,"w"),
        *[(k,label,48,"e") for k,label in zip(STATS[1:],("O","G","B","M","AG","YG","Averaj","Puan"))]])
    frame.pack(fill="both",expand=True,padx=8,pady=5)
    mail=queue.Queue();pending=set()
    def show(suffix=""):
        code=LEAGUES[pick.get()]
        cached=json.loads(db.get_meta("standings_"+code,"{}"))
        table.delete(*table.get_children())
        for row in cached.get("rows",[]):table.insert("","end",values=row)
        title=cached.get("title",pick.get())
        when=stamp(cached["received"])+" TSİ" if cached else "Kayıt yok"
        notice.configure(text=" · ".join(filter(None,("ESPN",title,when,suffix))))
    def load(*_,force=False):
        code=LEAGUES[pick.get()]
        cached=json.loads(db.get_meta("standings_"+code,"{}"))
        if not force and time.time()-cached.get("received",0)<1800:
            show();return
        show("Yenileniyor…")
        if code in pending:return
        pending.add(code)
        def work():
            try:fetch(code);message=""
            except (requests.RequestException,ValueError,KeyError):message="Kaynak güncellenemedi"
            mail.put((code,message))
        threading.Thread(target=work,daemon=True).start()
    def poll():
        while not mail.empty():
            code,message=mail.get_nowait();pending.discard(code)
            if code==LEAGUES[pick.get()]:show(message)
        win.after(250,poll)
    ttk.Button(bar,text="Yenile",command=lambda:load(force=True)).pack(side="right")
    pick.bind("<<ComboboxSelected>>",load)
    load();poll()

