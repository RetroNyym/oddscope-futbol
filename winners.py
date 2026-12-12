"""All-time individual results, independent of the other legs in a ticket."""
import json
from datetime import datetime
from tkinter import ttk

import forecasts
import research
from widgets import add_tree

HALF = "İlk Yarı/Maç Sonucu"
SCORE = "Maç Skoru"
MS = "Maç Sonucu"


LEVELS = ("Standart", "Riskli", "Yüksek risk", "Çok yüksek risk")


def risk_level(row):
    if row["ticket_level"]:
        return LEVELS[row["ticket_level"]], "Kupon sınıfı"
    price, prob = row["price"], row["prob"]
    if price:
        level = sum(price >= threshold for threshold in (2, 3, 10))
        return LEVELS[level], "Kayıtlı orana göre"
    if prob is not None:
        level = sum(prob <= threshold for threshold in (.5, 1/3, .1))
        return LEVELS[level], "Model yüzdesine göre"
    return "Belirsiz", "Oran ve yüzde yok"


def connection():
    con = research.connection()
    con.execute("""CREATE TABLE IF NOT EXISTS high_candidates(
        event TEXT, kickoff REAL, saved REAL CHECK(saved<kickoff), market TEXT,
        pick TEXT, price REAL, probability REAL, PRIMARY KEY(event,kickoff,market,pick))""")
    return con


def save_candidates(records, saved):
    con = connection()
    with con:
        con.executemany("""INSERT OR IGNORE INTO high_candidates
            (event,kickoff,saved,market,pick,price,probability) VALUES(?,?,?,?,?,?,?)""",
            ((event,ts,saved,market,pick,price,prob) for event,ts,market,pick,price,prob in records if saved<ts))


def won(market,pick,h,a,hh,ha):
    if market==HALF:
        if hh is None or ha is None:return False
        result=forecasts.outcome(hh,ha)+"/"+forecasts.outcome(h,a)
        return result.replace("X","0")==pick.replace("X","0")
    if market==SCORE:return pick.replace("-",":")==f"{h}:{a}"
    if market=="Toplam gol":return h+a>=int(pick.rstrip("+"))
    return research.status(market,pick,"4",h,a)=="İsabetli"


def collect(tickets):
    con=connection()
    games={r["event"]:r for r in con.execute("""SELECT 'mac:'||s.event AS event,
        s.state,s.hs,s.vs,h.h,h.a,g.home,g.away,g.ts FROM settled_games s
        LEFT JOIN halftime_archive h ON h.event='mac:'||s.event
        LEFT JOIN archive_games g ON g.event='mac:'||s.event""")}
    hits={}

    def add(event,kickoff,match,market,pick,price,prob,source,saved,ticket_level=0):
        game=games.get(event)
        if game and game["state"]!="4":return
        side=pick.replace("X","0") if market in (MS,HALF) else pick
        key=(event,kickoff,market,side)
        if key not in hits:
            score="MS "+side if market==MS else "—"
            if game and game["hs"] is not None and game["vs"] is not None:
                score=f"{game['hs']}-{game['vs']}"
                if game["h"] is not None and game["a"] is not None:
                    score=f"{game['h']}-{game['a']} / "+score
            hits[key]=dict(kickoff=kickoff,match=match,market=market,pick=side,score=score,
                           price=price,prob=prob,sources=[],saved=saved,ticket_level=0)
        item=hits[key]
        item["ticket_level"]=max(item["ticket_level"],ticket_level)
        if source not in item["sources"]:item["sources"].append(source)
        if item["price"] is None and price:item["price"]=price
        if item["prob"] is None:item["prob"]=prob

    for t in tickets:
        for leg in t["legs"]:
            if leg["status"]=="İsabet" and t["created"]<leg["kickoff"]:
                add(leg["event"],leg["kickoff"],leg["home"]+" – "+leg["away"],leg.get("market",MS),
                    leg["pick"],leg.get("price"),leg["probability"],t["title"],t["created"],
                    3 if "/risk/ek/" in t["code"] else 2 if t["risky"] else 0)
    for r in forecasts.connection().execute("SELECT * FROM daily_forecasts WHERE pick=result AND saved<kickoff"):
        add(r["event"],r["kickoff"],r["home"]+" – "+r["away"],MS,r["pick"],None,
            r["probability"],r["product"]+" · "+r["model"],r["saved"])

    def check(event,r,market,pick,price,prob,source):
        g=games.get(event)
        if not g or g["state"]!="4" or g["ts"]!=r["kickoff"] or None in (g["hs"],g["vs"]):return
        if won(market,pick,g["hs"],g["vs"],g["h"],g["a"]):
            add(event,g["ts"],g["home"]+" – "+g["away"],market,pick,price,prob,source,r["saved"])

    tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "special_forecasts" in tables:
        for r in con.execute("SELECT * FROM special_forecasts WHERE saved<kickoff"):
            for market,options in json.loads(r["choices"]).items():
                # The match panel presents only its leading result as a prediction.
                if options:
                    pick,prob,price,*_=options[0]
                    check("mac:"+r["event"],r,market,pick,price,prob,"Skor ve İY/MS")
    if "odds_notes" in tables:
        import odds_journal
        for r in odds_journal.connection().execute("SELECT * FROM odds_notes WHERE saved<kickoff"):
            check("mac:"+r["event"],r,r["market"],r["outcome"],r["current"],None,"Oran kayıtlarım")
    for r in con.execute("""SELECT c.* FROM high_candidates c JOIN settled_games s
            ON c.event=s.event WHERE s.state='4' AND c.saved<c.kickoff"""):
        check("mac:"+r["event"],r,r["market"],r["pick"],r["price"],r["probability"],"Yüksek oranlar · aday")
    for item in hits.values():
        item["risk"], item["basis"] = risk_level(item)
    return sorted(hits.values(),key=lambda r:(-datetime.fromtimestamp(r["kickoff"],forecasts.TR).date().toordinal(),
        -(r["price"] or 0),-r["kickoff"],r["match"],r["market"]))


class Winners(ttk.Frame):
    def __init__(self,parent,open_tickets):
        super().__init__(parent)
        bar=ttk.Frame(self)
        bar.pack(fill="x",pady=8)
        ttk.Label(bar,text="Tutanlar",font=("Segoe UI",18,"bold")).pack(side="left")
        self.count=ttk.Label(bar,style="Muted.TLabel")
        self.count.pack(side="left",padx=18)
        ttk.Button(bar,text="Tutan kuponlar",command=open_tickets,style="Cyan.TButton").pack(side="right")
        filters=ttk.Frame(self)
        filters.pack(fill="x",pady=(0,6))
        self.active="Tümü"
        self.buttons={}
        for i,name in enumerate(("Tümü",*LEVELS)):
            filters.columnconfigure(i,weight=1,uniform="risk")
            button=ttk.Button(filters,command=lambda label=name:self.apply_filter(label))
            button.grid(row=0,column=i,sticky="ew",padx=3)
            self.buttons[name]=button
        ttk.Label(self,style="Muted.TLabel",wraplength=900,
            text="Kupon sınıfı önceliklidir. Diğer seçimlerde risk eşikleri sırasıyla 2,00 / 3,00 / 10,00 oran veya oran yoksa %50 / %33,3 / %10 ve altıdır.").pack(anchor="w",pady=(0,8))
        self.detail=ttk.Label(self,wraplength=810,style="Panel.TLabel",padding=12)
        self.detail.pack(side="bottom",fill="x",pady=8)
        frame,self.table=add_tree(self,[
            ("day","Maç · TSİ",123,"w"),("match","Karşılaşma",225,"w"),("type","Pazar",92,"w"),
            ("pick","Seçim",62,"center"),("price","Oran",62,"center"),("prob","Yüzde",66,"center"),
            ("score","İY / MS",90,"center"),("risk","Risk sınıfı",117,"w"),("source","Kaynak",145,"w")])
        frame.pack(fill="both",expand=True)
        self.table.tag_configure("turn",foreground="#62e7ba")
        self.table.bind("<<TreeviewSelect>>",self.describe)
        self.rows=[]
        self.all_rows=[]

    def render(self,tickets):
        rows=collect(tickets)
        if rows==self.all_rows and rows:return
        self.all_rows=rows
        self.apply_filter(self.active)

    def apply_filter(self,label):
        self.active=label
        for name,button in self.buttons.items():
            count=len(self.all_rows) if name=="Tümü" else sum(r["risk"]==name for r in self.all_rows)
            button.configure(text=f"{name}  ·  {count}",style="Cyan.TButton" if label==name else "Quick.TButton")
        rows=[r for r in self.all_rows if label=="Tümü" or r["risk"]==label]
        selected=self.table.selection()
        previous=self.rows[int(selected[0])] if selected else None
        self.rows=rows
        self.table.delete(*self.table.get_children())
        self.count.configure(text=f"Tüm günler   ·   {len(rows)} isabetli seçim")
        for i,r in enumerate(rows):
            market="İY/MS" if r["market"]==HALF else r["market"]
            self.table.insert("","end",iid=str(i),tags=("turn",) if market=="İY/MS" else (),values=(
                datetime.fromtimestamp(r["kickoff"],forecasts.TR).strftime("%d.%m.%y %H:%M"),r["match"],market,
                r["pick"],f"{r['price']:.2f}" if r["price"] else "—",f"{r['prob']:.1%}" if r["prob"] is not None else "—",
                r["score"],r["risk"]," · ".join(r["sources"])))
        if rows:
            index=str(rows.index(previous)) if previous in rows else "0"
            self.table.selection_set(index)
            self.table.see(index)
        self.describe()

    def describe(self,*_):
        selected=self.table.selection()
        if not selected:
            self.detail.configure(text="Bu sınıfta isabet yok. Tümü ile diğer seçimleri görebilirsin." if self.all_rows else "Henüz kesinleşen isabetli seçim yok.")
            return
        r=self.rows[int(selected[0])]
        stamp=datetime.fromtimestamp(r["saved"],forecasts.TR).strftime("%d.%m.%Y %H:%M")
        self.detail.configure(text=f"{r['match']}   ·   {r['market']}   {r['pick']}   ·   {r['risk']} ({r['basis']})   ·   Kayıt {stamp} TSİ\n"+"   /   ".join(r["sources"]))

