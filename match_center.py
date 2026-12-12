"""Match-centre observations, favourites and in-app notifications."""
import json
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import db
import forecasts
from odds_filters import search_key
from widgets import add_tree


def connection():
    con=db.get_conn()
    con.execute("""CREATE TABLE IF NOT EXISTS score_checkpoint(
        event TEXT PRIMARY KEY, observed REAL, state TEXT, home INTEGER, away INTEGER)""")
    con.execute("""CREATE TABLE IF NOT EXISTS match_changes(
        id INTEGER PRIMARY KEY, event TEXT, observed REAL, title TEXT, detail TEXT, followed INTEGER)""")
    con.execute("CREATE INDEX IF NOT EXISTS match_change_event ON match_changes(event,id)")
    return con


def favourites():
    return {key:set(json.loads(db.get_meta("follow_"+key,"[]"))) for key in ("teams","leagues")}


def matches(row,favs):
    return (search_key(row["league"]) in favs["leagues"] or
            any(search_key(row[k]) in favs["teams"] for k in ("home","away")))


def score(row):
    try:
        h,a=int(row["hs"]),int(row["vs"])
    except (ValueError,TypeError):
        return None,None
    return (h,a) if min(h,a)>=0 else (None,None)


def record(rows):
    from macnet import STATES
    con=connection()
    favs=favourites()
    watch=set(json.loads(db.get_meta("watched_matches","[]")))
    with con:
        con.execute("BEGIN IMMEDIATE")
        for event,row in rows.items():
            ts=row.get("observed")
            if not ts:continue
            old=con.execute("SELECT * FROM score_checkpoint WHERE event=?",(event,)).fetchone()
            if old and old["observed"]>=ts:continue
            state=row["state"]
            h,a=score(row)
            changes=[]
            if old:
                if state and state!=old["state"]:
                    changes.append(STATES.get(state,"Durum güncellendi"))
                if h is not None and old["home"] is not None and (h,a)!=(old["home"],old["away"]):
                    changes.append("Skor düzeltmesi" if h<old["home"] or a<old["away"] else "Skor değişti")
            detail=row["home"]+" – "+row["away"]
            if h is not None:detail+=f"   {h}–{a}"
            for change in changes:
                con.execute("INSERT INTO match_changes(event,observed,title,detail,followed) VALUES(?,?,?,?,?)",
                    (event,ts,change,detail,int(event in watch or matches(row,favs))))
            if h is None and old:h,a=old["home"],old["away"]
            con.execute("INSERT OR REPLACE INTO score_checkpoint VALUES(?,?,?,?,?)",(event,ts,state,h,a))


def period_scores(row):
    from score_model import half
    ht=None if row["state"] in ("0","1") else half(row.get("half"))
    h,a=score(row)
    second=None
    if row["state"] in ("3","4") and ht and h is not None and h>=ht[0] and a>=ht[1]:
        second=(h-ht[0],a-ht[1])
    return ht,second


def stamp(t):
    return datetime.fromtimestamp(t,forecasts.TR).strftime("%d.%m %H:%M")


class MatchCenter(ttk.Frame):
    def __init__(self,parent,desk):
        super().__init__(parent,padding=6)
        self.desk=desk
        self.row=None
        self.summary=ttk.Label(self,style="Title.TLabel")
        self.summary.pack(anchor="w")
        self.buttons={}
        for key in ("home","away","league"):
            button=ttk.Button(self,command=lambda k=key:self.toggle(k))
            button.pack(fill="x",pady=1)
            self.buttons[key]=button
        frame,self.table=add_tree(self,[("time","Gözlem · TSİ",100,"w"),("action","Olay",100,"w"),("score","Karşılaşma",150,"w")],height=4)
        frame.pack(fill="both",expand=True,pady=4)
        self.note=ttk.Label(self,style="Muted.TLabel");self.note.pack(anchor="w")
        ttk.Button(self,text="Takip bildirimleri",command=lambda:notifications(desk)).pack(anchor="w")

    def toggle(self,key):
        if not self.row:return
        group="leagues" if key=="league" else "teams"
        values=favourites()[group]
        values.symmetric_difference_update([search_key(self.row[key])])
        db.set_meta("follow_"+group,json.dumps(sorted(values)))
        self.desk.favs=favourites()
        self.desk.render()

    def show(self,event,row):
        self.row=row
        self.table.delete(*self.table.get_children())
        for k,b in self.buttons.items():
            title=row[k] if row else "–"
            group="leagues" if k=="league" else "teams"
            tracked=search_key(title) in self.desk.favs[group]
            b.configure(text=("★ Takipte" if tracked else "☆ Takip et")+" · "+title,state="normal" if row else "disabled")
        ht,second=period_scores(row) if row else (None,None)
        def fmt(s):return f"{s[0]}–{s[1]}" if s else "–"
        self.summary.configure(text=f"İlk yarı  {fmt(ht)}     İkinci yarı  {fmt(second)}")
        for r in connection().execute("SELECT * FROM match_changes WHERE event=? ORDER BY id DESC",(event,)):
            self.table.insert("","end",values=(stamp(r["observed"]),r["title"],r["detail"]))
        self.note.configure(text="" if self.table.get_children() else "Bu maçta henüz kaydedilmiş bir değişiklik yok.")


def notifications(desk):
    win=tk.Toplevel(desk);win.title("Takip bildirimleri")
    frame,table=add_tree(win,[("time","Gözlem · TSİ",115,"w"),("event","Olay",125,"w"),("score","Karşılaşma ve skor",250,"w")])
    frame.pack(fill="both",expand=True)
    note=ttk.Label(win);note.pack(anchor="w")
    def render():
        if not win.winfo_exists():return
        table.delete(*table.get_children())
        for r in connection().execute("SELECT * FROM match_changes WHERE followed=1 ORDER BY id DESC LIMIT 300"):
            table.insert("","end",values=(stamp(r["observed"]),r["title"],r["detail"]))
        note.configure(text=f"{len(table.get_children())} bildirim · Uygulama açıkken skor kaynağı yenilendikçe güncellenir.")
        win.after(5000,render)
    render()

