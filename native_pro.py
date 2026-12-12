"""In-window football workspace for the Windows application."""
import queue
import threading
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk, filedialog

import forecasts
import macnet
import pro_models
import pro_live
import theme
from widgets import add_tree

C=theme.C
FONT=theme.FONT


def grid(parent, labels, widths, height=6):
    frame, tree=add_tree(parent,[(str(i),label,w,"w") for i,(label,w) in enumerate(zip(labels,widths))],height=height)
    frame.pack(fill="both",expand=True)
    return tree


def fill(tree,rows):
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("","end",values=["—" if v is None else v for v in row])


class Metrics(tk.Canvas):
    def __init__(self,parent,desk):
        super().__init__(parent,bg=C["bg"],height=86,highlightthickness=0,cursor="hand2")
        self.desk=desk
        self.counts=(0,0,0,0)
        self.bind("<Configure>",self.draw)
        self.bind("<Button-1>",self.choose)

    def choose(self,event):
        i=min(3,event.x*4//max(1,self.winfo_width()))
        self.desk.winfo_toplevel().open("scores" if i==1 else "board")
        if i==1:self.desk.live.set(True)
        if i==2:self.desk.day.set("Yarın")
        if i==3:
            self.desk.day.set("Tümü")
            self.desk.watch_only.set(True)
        self.desk.render()

    def update_counts(self):
        desk=self.desk
        import match_center
        board=desk.snap["board"]["rows"]
        today=datetime.now(forecasts.TR).date()
        days=[macnet.day_of(r["ts"]) for r in board.values()]
        self.counts=(days.count(str(today)),sum(r["state"] in macnet.LIVE and macnet.day_of(r["ts"])==str(today)
                     for r in desk.snap["scores"]["rows"].values()),days.count(str(today+timedelta(days=1))),
                     sum(k in desk.watch or match_center.matches(r,desk.favs) for k,r in board.items()))
        self.draw()

    def draw(self,*_):
        self.delete("all")
        width=self.winfo_width()/4
        if width<80:return
        for i,(name,color,symbol) in enumerate(zip(("Bugünkü maçlar","Canlı maçlar","Yarın","Takip listesi"),
                ("#54e7ba","#ff8597","#87baff","#f3c570"),("≡","●","→","★"))):
            x=i*width
            end=x+width-8
            self.create_rectangle(x,2,end,80,outline="#25354b",fill=C["panel"])
            self.create_rectangle(x,16,x+3,66,fill=color,outline="")
            self.create_text(x+18,21,anchor="w",text=name,fill=C["muted"],font=(FONT,10))
            self.create_text(x+18,54,anchor="w",text=self.counts[i],fill=C["text"],font=("Bahnschrift",21,"bold"))
            self.create_oval(end-52,23,end-16,59,fill=C["panel2"],outline="")
            self.create_text(end-34,40,text=symbol,fill=color,font=(FONT,14,"bold"))


class Analysis(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,style="Panel.TFrame",padding=6)
        self.summary=ttk.Label(self,style="PanelMuted.TLabel",wraplength=330)
        self.summary.pack(anchor="w",pady=5)
        self.options=ttk.Combobox(self,state="readonly",values=("Model karşılaştırması","Gol, skor ve İY/MS","Birlikte görülme"))
        self.options.current(0)
        self.options.pack(fill="x",pady=4)
        self.options.bind("<<ComboboxSelected>>",self.render)
        self.body=ttk.Frame(self)
        self.body.pack(fill="both",expand=True)
        self.key=None
        self.data={}

    def show(self,row):
        key=(row["ts"],row["home"],row["away"],row["state"],str(row["odds"].get("Maç Sonucu"))) if row else None
        if self.key!=key:
            self.key=key
            self.data=pro_models.explain(row) if row else {}
            self.render()

    def render(self,*_):
        for child in self.body.winfo_children():child.destroy()
        d=self.data
        if not d.get("models"):
            self.summary.configure(text="Başlamamış bir maç seçin. Tam 1-X-2 oranı ve en az 30 örnek gerekir.")
            return
        self.summary.configure(text=f"{d['n']} benzer maç · Maç öncesi 1-X-2 oranlarına göre")
        choice=self.options.current()
        if choice==0:
            tree=grid(self.body,["Model","1","X","2"],[100,54,54,54])
            fill(tree,[[k,*[f"{n:.1%}" for n in v]] for k,v in d["models"].items()])
        elif choice==1:
            tree=grid(self.body,["Sonuç","Örnek","Sıklık","%95 aralık"],[78,58,55,102])
            fill(tree,[[s,f"{k}/{n}",p,w] for s,k,n,p,w in d["stats"]])
        else:
            tree=grid(self.body,["Sonuçlar","Birlikte","Korelasyon"],[160,60,85])
            fill(tree,[[a+" + "+b,f"{k}/{n}",c] for a,b,k,n,c in d["pairs"]])


class Workspace(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,padding=(20,16))
        self.serial=0
        self.page=None

    def run(self,work,render):
        self.serial+=1
        serial=self.serial
        response=queue.Queue()
        self.note.configure(text="Veriler hazırlanıyor…")
        def worker():
            try:response.put((work(),None))
            except Exception as e:response.put((None,str(e)))
        def poll():
            if self.serial!=serial:return
            if response.empty():
                self.after(120,poll)
                return
            data,error=response.get()
            self.note.configure(text="İşlem tamamlanamadı · "+error if error else "")
            if not error:render(data)
        threading.Thread(target=worker,daemon=True).start()
        self.after(100,poll)

    def show(self,page):
        self.serial+=1
        self.page=page
        for child in self.winfo_children():child.destroy()
        header=ttk.Frame(self)
        header.pack(fill="x",pady=(0,10))
        ttk.Label(header,text={"test":"Geçmiş test","espn":"Kadro ve olaylar","moves":"Oran hareketleri","data":"Veri merkezi"}[page],style="Title.TLabel").pack(side="left")
        self.note=ttk.Label(self,style="Muted.TLabel",wraplength=740)
        self.note.pack(anchor="w",pady=4)
        getattr(self,page)(header)

    def test(self,header):
        day=ttk.Entry(header,width=13)
        day.insert(0,datetime.now(forecasts.TR).date().isoformat())
        def start():
            try:end=datetime.strptime(day.get(),"%Y-%m-%d").replace(tzinfo=forecasts.TR)+timedelta(days=1)
            except ValueError:
                self.note.configure(text="Tarihi YYYY-AA-GG olarak girin.")
                return
            fill(tree,[])
            self.run(lambda:pro_models.backtest(min(end.timestamp(),datetime.now().timestamp())),display)
        def display(rows):
            fill(tree,rows)
            if not rows:self.note.configure(text="Bu tarih için yeterli arşiv kaydı yok.")
        ttk.Button(header,text="Testi çalıştır",command=start,style="Cyan.TButton").pack(side="right")
        day.pack(side="right",padx=10)
        ttk.Label(self,text="Son 100 uygun maç  /  Her maç için önceki kayıtlarla hesaplanır. Daha düşük Brier puanı daha iyidir.",style="Subtitle.TLabel",wraplength=760).pack(anchor="w",pady=12)
        tree=grid(self,["Model","Maç","Doğru","İsabet","Brier"],[140,70,70,80,90])
        start()

    def espn(self,header):
        league=ttk.Combobox(header,values=list(pro_live.LEAGUES),state="readonly")
        league.current(0)
        fixtures=ttk.Frame(self)
        fixtures.pack(fill="x")
        games=grid(fixtures,["Ev sahibi","Deplasman","Durum · ESPN","Ev","Dep"],[150,150,155,45,45],4)
        tabs=ttk.Notebook(self)
        tabs.pack(fill="both",expand=True,pady=10)
        tables=[]
        for label,heads,widths in (("İstatistik",["İstatistik","Ev","Dep"],[170,100,100]),("Kadro",["Takım","Kadro","No","Oyuncu"],[120,80,45,180]),("Olaylar",["Dakika","Takım","Olay"],[70,120,410])):
            pane=ttk.Frame(tabs)
            tabs.add(pane,text=label)
            tables.append(grid(pane,heads,widths))
        def details(data):
            for i,h in enumerate(data["head"][:3]):tables[0].heading(str(i),text=h)
            for table,key in zip(tables,("stats","squads","events")):fill(table,data[key])
            self.note.configure(text=data["venue"] or "ESPN · Stat bilgisi yok")
        def pick(*_):
            ids=games.selection()
            if not ids:return
            for tree in tables:fill(tree,[])
            code=pro_live.LEAGUES[league.get()]
            self.run(lambda:pro_live.load(code,ids[0]),details)
        def display(rows):
            for event,*row in rows:games.insert("","end",iid=event,values=row)
            if rows:games.selection_set(str(rows[0][0]))
            else:self.note.configure(text="Bugün bu lig için ESPN kaydı yok.")
        def load(*_):
            for tree in [games,*tables]:fill(tree,[])
            code=pro_live.LEAGUES[league.get()]
            self.run(lambda:pro_live.load(code),display)
        games.bind("<<TreeviewSelect>>",pick)
        league.bind("<<ComboboxSelected>>",load)
        ttk.Button(header,text="Yenile",command=load).pack(side="right")
        league.pack(side="right",padx=10)
        load()

    def moves(self,header):
        import odds_radar
        limit=ttk.Combobox(header,state="readonly",values=("5","10","15","20","30"),width=5)
        limit.current(1)
        limit.pack(side="right")
        ttk.Label(header,text="En az değişim %  ").pack(side="right")
        tree=grid(self,["Lig","Maç","Seçim","Açılış","Güncel","Değişim"],[110,225,60,65,65,80])
        def render(*_):
            rows=[]
            for r in odds_radar.bulletin(self.master.tab_bulletin.snap["board"]):
                if r["market"]!="Maç Sonucu":continue
                delta=odds_radar.movement(r)
                if delta is not None and abs(delta)>=float(limit.get()):
                    rows.append((abs(delta),[r["league"],r["match"],r["side"],f"{r['opening']:.2f}",f"{r['price']:.2f}",f"{delta:+.1f}%"]))
            fill(tree,[r for _,r in sorted(rows,reverse=True)])
            self.note.configure(text=f"{len(rows)} seçim · Maç öncesi 1-X-2 fiyatları")
        limit.bind("<<ComboboxSelected>>",render)
        self.refresh_prices=render
        render()

    def data(self,header):
        import pilot
        import pro
        def backup():
            self.run(pro.backup,lambda path:self.note.configure(text=f"Yedek doğrulandı · {path}"))
        def export():
            from html import escape
            from pathlib import Path
            file=filedialog.asksaveasfilename(parent=self,defaultextension=".html",filetypes=[("Çevrimdışı bülten","*.html")])
            if not file:return
            day=datetime.now(forecasts.TR).date().isoformat()
            items=['<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Oddscope Pro</title><style>body{font:16px system-ui;background:#101927;color:white;margin:5%}article{border-bottom:1px solid #375561;padding:1em 0}b{color:#62e7ba}</style><h1>Oddscope · '+day+'</h1>']
            for r in pro.snapshot()["rows"]:
                if r["day"]==day:
                    prices=" / ".join(str(q[1] or "–") for q in r["prices"])
                    items.append("<article>"+escape(r["time"]+" · "+r["league"])+"<br><b>"+escape(r["home"]+" – "+r["away"])+"</b><br>"+escape(r["score"]+" · MS "+prices)+"</article>")
            Path(file).write_text("".join(items)+"</html>",encoding="utf-8")
            self.note.configure(text="Bülten kaydedildi · "+file)
        ttk.Button(header,text="Mobil bülten",command=export).pack(side="right",padx=6)
        ttk.Button(header,text="Yedekle",command=backup,style="Cyan.TButton").pack(side="right")
        ttk.Button(header,text="Performans karnesi",command=lambda:pilot.window(self)).pack(side="right",padx=8)
        ttk.Label(self,text="Son yedi ölçüm günü",style="Subtitle.TLabel").pack(anchor="w",pady=10)
        tree=grid(self,["Gün","Lig","Maç",*pilot.PICKS],[90,155,48]+[46]*7)
        fill(tree,pilot.coverage())

