"""Stadium scoreboard and historical odds terminal for the selected fixture."""
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk

import forecasts
import research
from widgets import fmt

LIME = "#62e7ba"
INK = "#0d1927"
LINES = ("#6cdeef","#f6c566","#92a6ff")


class Stadium(tk.Canvas):
    def __init__(self,parent):
        super().__init__(parent,height=106,highlightthickness=0,background="#0c241d")
        path=Path(__file__).with_name("stadium.png")
        self.photo=tk.PhotoImage(file=str(path)) if path.exists() else None
        self.row=None
        self.section="Futbol bülteni"
        self.bind("<Configure>",self.draw)

    def show(self,section,row):
        self.section,self.row=section,row
        self.draw()

    def draw(self,*_):
        self.delete("all")
        w,h=self.winfo_width(),self.winfo_height()
        if w<30:return
        if self.photo:self.create_image(w/2,h/2,image=self.photo)
        self.create_rectangle(0,h-3,w,h,fill=LIME,outline="")
        row=self.row
        if not row:
            self.create_text(18,h/2,text=self.section,fill="white",font=("Segoe UI",20,"bold"),anchor="w")
            return
        self.create_text(16,12,anchor="w",text=self.section+"   /   "+row["league"],fill=LIME,font=("Segoe UI",9,"bold"))
        score=f"{row['hs']} – {row['vs']}" if row["state"]!="0" and None not in (row["hs"],row["vs"]) else datetime.fromtimestamp(row["ts"],forecasts.TR).strftime("%H:%M")
        mid=w/2
        y=h*.56
        self.create_rectangle(mid-42,y-19,mid+42,y+19,fill="#10251c",outline=LIME,width=2)
        self.create_text(mid,y,text=score,fill="white",font=("Bahnschrift",16,"bold"))
        if h>80:
            state={"0":"Başlama · TSİ","1":"İlk yarı","2":"Devre arası","3":"İkinci yarı","4":"Maç sonu"}.get(row["state"],"")
            self.create_text(mid,y+32,text=state,fill="#e2f4e8",font=("Segoe UI",9))
        for x,team,anchor in ((mid-51,row["home"],"e"),(mid+51,row["away"],"w")):
            size=16 if h>80 else 12
            face=font.Font(family="Bahnschrift",size=size,weight="bold")
            while face.measure(team)>mid-59 and size>9:
                size-=1;face.configure(size=size)
            self.create_text(x,y,text=team,anchor=anchor,fill="#ffffff",font=(face.actual("family"),size,"bold"))


class Terminal(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,style="Panel.TFrame")
        self.quotes=[]
        self.picks=[]
        self.bands=[]
        self.points=[]
        for keys,target in ((("MS 1","MS X","MS 2"),self.quotes),(("Skor tahmini","İlk yarı / Maç sonucu"),self.picks)):
            if target is self.picks:
                self.chart=tk.Canvas(self,height=42,background=INK,highlightthickness=0)
                self.chart.pack(fill="both",expand=True,pady=(5,4))
                self.chart.bind("<Configure>",self.draw)
                self.chart.bind("<Motion>",self.inspect)
                self.chart.bind("<Leave>",lambda _:self.chart.delete("cursor"))
            strip=ttk.Frame(self,style="Panel.TFrame");strip.pack(fill="x")
            for i,key in enumerate(keys):
                box=tk.Frame(strip,bg="#1a3041",padx=8,pady=4)
                box.grid(row=0,column=i,sticky="ew",padx=(0,3))
                strip.columnconfigure(i,weight=1,uniform="odds")
                tk.Label(box,text=key,bg="#1a3041",fg="#b6c6ce",font=("Segoe UI",8)).pack(anchor="w")
                label=tk.Label(box,bg="#1a3041",fg=LINES[i] if target is self.quotes else LIME,font=("Bahnschrift",13,"bold"))
                label.pack(anchor="w")
                target.append(label)
                if target is self.quotes:
                    band=tk.Label(box,bg="#1a3041",fg="#becfd7",font=("Segoe UI",8))
                    band.pack(anchor="w")
                    self.bands.append(band)

    def show(self,event,row,model):
        ms=row["odds"].get("Maç Sonucu",{}) if row else {}
        for label,side in zip(self.quotes,forecasts.OUTCOMES):
            label.configure(text=fmt(ms.get(side,[None,None])[1]) or "–")
        vector=forecasts.vector({s:q[1] for s,q in ms.items()})
        for i,band in enumerate(self.bands):
            band.configure(text=f"Piyasa %{100*vector[i]:.0f}" if vector else "Piyasa –")
        for label,market in zip(self.picks,("Maç Skoru","İlk Yarı/Maç Sonucu")):
            values=model.get(market)
            label.configure(text=f"{values[0][0]}  ·  %{values[0][1]*100:.0f}" if values else "–")
        self.points=list(research.connection().execute("SELECT side,ts,price FROM price_moves WHERE event=? AND market='Maç Sonucu' ORDER BY ts",(event,))) if event else []
        self.draw()

    def inspect(self,event):
        c=self.chart
        c.delete("cursor")
        if not self.points or c.winfo_width()<100:return
        start,end=self.points[0][1],self.points[-1][1]
        ratio=max(0,min(1,(event.x-36)/(c.winfo_width()-51)))
        side,stamp,price=min(self.points,key=lambda r:abs(r[1]-start-ratio*(end-start)))
        x=36+(c.winfo_width()-51)*(stamp-start)/max(1,end-start)
        c.create_line(x,22,x,c.winfo_height()-15,fill="#e9fff9",dash=(3,4),tags="cursor")
        label=datetime.fromtimestamp(stamp,forecasts.TR).strftime("%d.%m %H:%M")
        c.create_text(c.winfo_width()-10,11,text=f"{label}    MS {side}    {price:.2f}",anchor="e",fill=LIME,tags="cursor")

    def draw(self,*_):
        c=self.chart
        c.delete("all")
        w,h=c.winfo_width(),c.winfo_height()
        if w<80 or h<45:return
        c.create_text(9,11,text="Oran geçmişi",anchor="w",font=("Segoe UI",9,"bold"),fill="#e6f1f5")
        series={side:[(ts,p) for s,ts,p in self.points if s==side] for side in forecasts.OUTCOMES}
        if not self.points:
            c.create_text(w/2,h*.6,text="Henüz oran gözlemi yok",fill="#a6bac4")
            return
        times=[v[1] for v in self.points];prices=[v[2] for v in self.points]
        start,end=min(times),max(times)
        lo,hi=min(prices),max(prices)
        steps=4 if h>150 else 1
        for i in range(steps+1):
            y=25+i*(h-45)/steps
            v=hi-i*(hi-lo)/steps
            c.create_line(35,y,w-12,y,fill="#2b4051")
            c.create_text(3,y,text=fmt(v),anchor="w",fill="#94a8b6",font=("Segoe UI",7))
        for side,color in zip(forecasts.OUTCOMES,LINES):
            points=series[side]
            coords=[n for t,p in points for n in (36+(w-51)*(t-start)/max(1,end-start),h-20-(h-45)*(p-lo)/max(.01,hi-lo))]
            if len(coords)>=4:c.create_line(*coords,fill=color,width=2)
            if coords:
                x,y=coords[-2:]
                c.create_oval(x-2,y-2,x+2,y+2,fill=color,outline=color)
        for x,t,anchor in ((35,start,"w"),(w-10,end,"e")):
            c.create_text(x,h-7,text=datetime.fromtimestamp(t,forecasts.TR).strftime("%d.%m %H:%M"),anchor=anchor,fill="#94a8b6",font=("Segoe UI",7))

