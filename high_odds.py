"""Daily, odds-only evidence for high-priced football outcomes."""
import math
import queue
import threading
import time
from collections import defaultdict
from datetime import datetime
from tkinter import ttk

import forecasts
import macnet
import research
import score_model
from odds_filters import search_key
from widgets import add_tree

HALF = "İlk Yarı/Maç Sonucu"
SCORE = "Maç Skoru"
GOALS = "Toplam gol"
TURNS = ("1/2","2/1","1/0","2/0")


def selection(market, side):
    if market == HALF and side.replace("X","0") in TURNS:
        return HALF, side.replace("X","0")
    if market == SCORE and score_model.half(side) is not None:
        return SCORE, ":".join(map(str,score_model.half(side)))
    if (market,side) in (("Altı/Üstü 5,5","Üst"),("Toplam Gol","6+ gol")):
        return GOALS,"6+"


def history(now):
    con = research.connection()
    result = defaultdict(dict)
    query = """SELECT p.event,p.market,p.side,p.price,MAX(p.ts),g.hs,g.vs,h.h,h.a
        FROM settled_games s JOIN archive_games g ON g.event='mac:'||s.event
        JOIN price_moves p ON p.event=s.event AND p.ts<g.ts
        LEFT JOIN halftime_archive h ON h.event=g.event
        WHERE s.state='4' AND g.ts+21600<? AND p.market IN (?,?,?,?)
        GROUP BY p.event,p.market,p.side"""
    for event,market,side,price,_,h,a,hh,ha in con.execute(query,(now,HALF,SCORE,"Altı/Üstü 5,5","Toplam Gol")):
        key = selection(market,side)
        if not key or h is None or a is None: continue
        if key[0]==HALF:
            if hh is None or ha is None: continue
            outcome=(forecasts.outcome(hh,ha)+"/"+forecasts.outcome(h,a)).replace("X","0")
            hit = outcome==key[1]
        elif key[0]==GOALS: hit = h+a>=6
        else: hit = f"{h}:{a}"==key[1]
        quotes = result[key]
        if event not in quotes or price>quotes[event][0]: quotes[event]=(price,hit)
    return {key:list(events.values()) for key,events in result.items()}


def candidates(board, now, publish=False):
    today=macnet.day_of(now)
    past=history(now)
    rows=[]
    records=[]
    for event,game in board["rows"].items():
        kickoff=game["ts"]
        observed=game.get("observed") or board.get("source_time") or board.get("received",0)
        if game["state"]!="0" or game.get("retained") or kickoff<=now or macnet.day_of(kickoff)!=today or not 0<=now-observed<=3600:
            continue
        offers={}
        for market in (HALF,SCORE,"Altı/Üstü 5,5","Toplam Gol"):
            for side,(_,price) in game["odds"].get(market,{}).items():
                key=selection(market,side)
                if key and price and math.isfinite(price) and price>=3:
                    offers[key]=max(price,offers.get(key,0))
        if not offers: continue
        dist=score_model.predict(game,now)
        fallback={}
        for market,options in dist.items():
            for side,_,_,hits,n in options:
                key=selection(market,side)
                if key: fallback[key]=(hits,n)
        scores=dist.get(SCORE,[])
        if scores:
            fallback[GOALS,"6+"]=(sum(r[3] for r in scores if sum(score_model.half(r[0]))>=6),scores[0][4])
        for key,price in offers.items():
            near=[hit for q,hit in past.get(key,[]) if price*.9<=q<=price*1.1]
            if len(near)>=30:
                hits,n=sum(near),len(near)
                reason=f"Aynı seçim için maç öncesi son oranı {price*.9:.2f}–{price*1.1:.2f} aralığında olan"
            else:
                hits,n=fallback.get(key,(0,0))
                if n<30: continue
                reason=f"Aynı seçim ve ±%10 fiyat aralığında {len(near)} geçmiş maç var. Maç sonucu (1-0-2) oranları en yakın"
            if not hits: continue
            rows.append((kickoff,game["home"]+" – "+game["away"],*key,price,hits,n,observed,reason))
            if publish:records.append((event,kickoff,*key,price,hits/n))
    if publish:
        import winners
        winners.save_candidates(records,time.time())
    return sorted(rows,key=lambda r:(-r[5]/r[6],r[0],r[1],r[3]))


class Picks(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,padding=12)
        self.rows=[]
        self.busy=False
        self.version=None
        self.inbox=queue.Queue()
        ttk.Label(self,text="Günün yüksek oranları",style="Title.TLabel").pack(anchor="w")
        bar=ttk.Frame(self)
        bar.pack(fill="x",pady=8)
        self.filters=[]
        for title,values in (("Seçim",("Tümü",*TURNS,"6+","Skor","3-3","4-2")),("En az oran",("3","5","10","20","30"))):
            ttk.Label(bar,text=title).pack(side="left")
            box=ttk.Combobox(bar,values=values,width=10,state="readonly")
            box.current(0);box.pack(side="left",padx=5)
            box.bind("<<ComboboxSelected>>",self.render)
            self.filters.append(box)
        ttk.Label(bar,text="Takım ara").pack(side="left")
        self.search=ttk.Entry(bar,width=20);self.search.pack(side="left",padx=5)
        self.search.bind("<KeyRelease>",self.render)
        self.status=ttk.Label(self);self.status.pack(anchor="w")
        frame,self.table=add_tree(self,[(k,t,w,"w") for k,t,w in (
            ("time","Saat · TSİ",80),("game","Maç",220),("market","Pazar",140),("pick","Seçim",65),
            ("quote","Oran",65),("rate","Geçmiş sıklık",95),("sample","İsabet / örnek",95))])
        frame.pack(fill="both",expand=True)
        self.table.bind("<<TreeviewSelect>>",self.detail)
        self.note=ttk.Label(self,wraplength=820,padding=(0,10))
        self.note.pack(anchor="w")
        self.visible={}

    def refresh(self,board):
        version=(board.get("received"),macnet.day_of(time.time()))
        if self.busy: return
        if version==self.version:
            self.render()
            return
        self.busy=True
        self.status.configure(text="Günün bülteni ve geçmiş oranlar karşılaştırılıyor…")
        def work():
            try: self.inbox.put((candidates(board,time.time(),publish=True),None))
            except Exception as err: self.inbox.put(([],str(err)))
        threading.Thread(target=work,daemon=True).start()
        def poll():
            try: rows,error=self.inbox.get_nowait()
            except queue.Empty:
                self.after(150,poll)
                return
            self.busy=False
            self.rows=rows
            scores=sorted({r[3].replace(":","-") for r in rows if r[2]==SCORE} | {"3-3","4-2"})
            self.filters[0].configure(values=("Tümü",*TURNS,"6+","Skor",*scores))
            if not error:self.version=version
            self.render()
            if error:self.status.configure(text="Analiz alınamadı · "+error)
        self.after(150,poll)

    def render(self,*_):
        selected=self.table.selection()
        self.table.delete(*self.table.get_children())
        self.visible={}
        kind,minimum=(w.get() for w in self.filters)
        now=time.time()
        for i,row in enumerate(self.rows):
            ts,match,market,pick,price,hits,n,observed,_=row
            if ts<=now or now-observed>3600 or price<float(minimum) or search_key(self.search.get()) not in search_key(match):continue
            if kind!="Tümü" and kind!=pick.replace(":","-") and not (kind=="Skor" and market==SCORE):continue
            iid=str(i);self.visible[iid]=row
            self.table.insert("","end",iid=iid,values=(datetime.fromtimestamp(ts,forecasts.TR).strftime("%H:%M"),
                match,market,pick.replace(":","-"),f"{price:.2f}",f"%{100*hits/n:.1f}",f"{hits} / {n}"))
        self.status.configure(text=f"{len(self.visible)} seçim · Geçmiş sıklığa göre sıralı" if self.visible else "Güncel oran, geçmiş örnek ve filtrelere uyan seçim bulunamadı.")
        if self.visible:self.table.selection_set(selected[0] if selected and selected[0] in self.visible else next(iter(self.visible)))
        self.detail()

    def detail(self,*_):
        row=self.visible.get(next(iter(self.table.selection()),None))
        if not row:self.note.configure(text="");return
        _,match,market,pick,price,hits,n,observed,reason=row
        label=pick.replace(":","-")
        stamp=datetime.fromtimestamp(observed,forecasts.TR).strftime("%H:%M")
        self.note.configure(text=f"{match} · {label}\n{reason} {n} maçın {hits} tanesinde bu sonuç görüldü (%{100*hits/n:.1f}). "
            f"Bülten oranı {price:.2f} ({stamp} TSİ). Bu oranın başabaş yüzdesi %{100/price:.1f}.")
