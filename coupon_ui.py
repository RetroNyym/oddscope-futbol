"""Coupon desk with frozen daily selections and settled tickets."""
import math
from datetime import datetime
from tkinter import ttk

import coupons
import forecasts
from widgets import add_tree


def local(ts):
    return datetime.fromtimestamp(ts,forecasts.TR).strftime("%d.%m %H:%M")


class CouponDesk(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,padding=(16,12))
        from winners import Winners
        self.body=ttk.Frame(self)
        self.all_hits=Winners(self,self.show_tickets)
        self.back=ttk.Button(self.body,text="← Tüm isabetler",command=lambda:self.show(True))
        self.body.pack(fill="both",expand=True)
        self.title=ttk.Label(self.body,style="Title.TLabel")
        self.title.pack(anchor="w")
        filters=ttk.Frame(self.body,style="Panel.TFrame",padding=10)
        filters.pack(fill="x",pady=8)
        self.period=self.choice(filters,"Dönem",("Bugün","Tüm günler"))
        self.product=self.choice(filters,"Program",("Tümü","İddaa","Spor Toto"))
        self.scope=self.choice(filters,"Göster",("Tümü","Yüksek risk","Çok yüksek risk","Takibimdekiler"))
        self.notice=ttk.Label(filters,style="PanelMuted.TLabel")
        self.notice.pack(side="right")
        strip=ttk.Frame(self.body);strip.pack(fill="x",pady=(0,5))
        self.stats=[]
        for col,(title,color) in enumerate((("Kupon","StatBlue.TLabel"),("Bekleyen","StatBlue.TLabel"),("Tutan","Stat.TLabel"))):
            card=ttk.Frame(strip,style="Card.TFrame",padding=(12,5))
            card.grid(row=0,column=col,sticky="ew",padx=(0,5))
            strip.columnconfigure(col,weight=1)
            ttk.Label(card,text=title,style="CardTitle.TLabel").pack(side="left")
            value=ttk.Label(card,style=color);value.pack(side="right")
            self.stats.append(value)
        self.empty=ttk.Label(self.body,style="Muted.TLabel",wraplength=790)
        self.empty.pack(anchor="w",pady=3)
        frame,self.listing=add_tree(self.body,[("date","Oluşturuldu · TSİ",125,"w"),("name","Kupon",180,"w"),
            ("count","İsabet / maç",95,"center"),("price","Toplam oran¹",100,"e"),("state","Durum",105,"w")],height=6)
        frame.pack(fill="x")
        self.listing.tag_configure("risk",foreground="#f4c575")
        self.listing.bind("<<TreeviewSelect>>",self.detail)
        toolbar=ttk.Frame(self.body)
        toolbar.pack(fill="x",pady=(8,3))
        self.caption=ttk.Label(toolbar,style="Title.TLabel")
        self.caption.pack(side="left")
        self.follow_button=ttk.Button(toolbar,text="Takibe al",command=self.toggle_follow)
        self.follow_button.pack(side="right")
        self.risk_note=ttk.Label(self.body,style="Warn.TLabel",wraplength=800)
        self.risk_note.pack(anchor="w")
        frame,self.legs=add_tree(self.body,[("time","Başlama · TSİ",100,"w"),("match","Maç",175,"w"),("market","Tür",85,"w"),("pick","Seçim",50,"center"),
            ("prob","Model %",70,"e"),("price","Oran",55,"e"),("result","Sonuç",60,"center"),("state","Durum",75,"w"),
            ("model","Model / örnek",110,"w"),("implied","1 / oran",75,"e"),("opening","Açılış",60,"e")],height=8)
        frame.pack(fill="both",expand=True)
        self.legs.tag_configure("İsabet",foreground="#77e9c2")
        self.legs.tag_configure("Kaçtı",foreground="#ffa397")
        ttk.Label(self.body,text="¹ İddaa seçimlerinin kayıt anındaki oran çarpımı. Spor Toto programında 15 maç değerlendirilir.",style="Muted.TLabel").pack(anchor="w",pady=5)
        self.rows={}
        self.winners=False

    def choice(self,parent,label,values):
        ttk.Label(parent,text=label,style="PanelMuted.TLabel").pack(side="left")
        cb=ttk.Combobox(parent,state="readonly",values=values,width=12)
        cb.current(0);cb.pack(side="left",padx=(4,12))
        cb.bind("<<ComboboxSelected>>",self.render)
        return cb

    def show_tickets(self):
        self.all_hits.pack_forget()
        self.body.pack(fill="both",expand=True)
        self.back.pack(before=self.title,anchor="w",pady=3)

    def show(self,winners):
        self.back.pack_forget()
        self.all_hits.pack_forget()
        self.body.pack_forget()
        panel=self.all_hits if winners else self.body
        panel.pack(fill="both",expand=True)
        self.winners=winners
        self.period.set("Tüm günler" if winners else "Bugün")
        self.scope.set("Tümü")
        self.product.set("Tümü")
        self.render()

    def render(self,*_):
        self.title.configure(text="Tutan kuponlar" if self.winners else "Günün kuponları")
        today=datetime.now(forecasts.TR).date().isoformat()
        before=self.listing.selection()
        self.rows.clear()
        self.listing.delete(*self.listing.get_children())
        tickets=coupons.tickets()
        if self.winners:self.all_hits.render(tickets)
        for r in tickets:
            active_toto=r["product"]=="Spor Toto" and max(v["kickoff"] for v in r["legs"])>=datetime.now(forecasts.TR).timestamp()
            if self.period.get()=="Bugün" and r["day"]!=today and not active_toto:continue
            if self.winners and r["status"]!="Tuttu":continue
            if self.product.get() not in ("Tümü",r["product"]):continue
            if self.scope.get()=="Yüksek risk" and not r["risky"] or self.scope.get()=="Takibimdekiler" and not r["followed"]:continue
            if self.scope.get()=="Çok yüksek risk" and "/risk/ek/" not in r["code"]:continue
            self.rows[r["code"]]=r
            price="–" if r["product"]=="Spor Toto" else f"{math.prod(v['price'] for v in r['legs']):.2f}"
            self.listing.insert("","end",iid=r["code"],tags=("risk",) if r["risky"] else (),values=(local(r["created"]),r["title"],f"{r['hit']} / {len(r['legs'])}",price,r["status"]))
        for label,number in zip(self.stats,(len(self.rows),sum(r["status"]=="Bekliyor" for r in self.rows.values()),sum(r["status"]=="Tuttu" for r in self.rows.values()))):
            label.configure(text=str(number))
        self.notice.configure(text="Maç öncesi kayıtlar")
        message="Kesinleşen tam isabetli kuponlar burada listelenir." if self.winners else "Yeni bülten ve maç öncesi tahminler bekleniyor."
        if self.scope.get()=="Takibimdekiler":message="Bir kupon seçip Takibe al düğmesine basabilirsiniz."
        elif self.scope.get()=="Yüksek risk" and not self.winners:message="İki farklı maçta yeterli örnek ve 3,00 veya üzeri oran bekleniyor."
        if self.scope.get()=="Çok yüksek risk" and not self.winners:message="Aynı güne ait farklı maçlarda güncel oran ve yeterli geçmiş örnek bekleniyor."
        self.empty.configure(text=message if not self.rows else "")
        if self.rows:self.listing.selection_set(before[0] if before and before[0] in self.rows else next(iter(self.rows)))
        self.detail()

    def toggle_follow(self):
        selected=self.listing.selection()
        if selected and selected[0] in self.rows:
            row=self.rows[selected[0]]
            coupons.follow(row["code"],not row["followed"])
            self.render()

    def detail(self,*_):
        selected=self.listing.selection()
        r=self.rows.get(selected[0]) if selected else None
        self.legs.delete(*self.legs.get_children())
        self.caption.configure(text=r["title"] if r else "Kupon seçimleri")
        self.follow_button.configure(text="Takipten çıkar" if r and r["followed"] else "Takibe al",state="normal" if r else "disabled")
        self.risk_note.configure(text="Yüksek risk · Yüzdeler her seçimin benzer geçmiş maçlardaki sıklığıdır. Kuponun tutması için tüm seçimler isabet etmelidir (iade hariç)." if r and r["risky"] else "")
        if r and "/risk/ek/" in r["code"]:
            self.risk_note.configure(text="Çok yüksek risk · 4+/5+/6+ toplam gol eşikleridir. İY/MS’de 0 beraberliktir. Model % geçmiş sıklığı, 1/oran ise marj dahil başabaş yüzdesidir.")
        if r:
            for v in r["legs"]:
                self.legs.insert("","end",tags=(v["status"],),values=(local(v["kickoff"]),v["home"]+" – "+v["away"],v.get("market","Maç Sonucu"),v["pick"].replace("X","0") if "/risk/ek/" in r["code"] else v["pick"],
                    f"{v['probability']:.1%}",f"{v['price']:.2f}" if "price" in v else "–",(v["actual"] or "–").replace("X","0") if "/risk/ek/" in r["code"] else v["actual"] or "–",v["status"],f"{v['hits']}/{v['sample']} maç" if "sample" in v else v["model"],
                    f"{v['implied']:.1%}" if "implied" in v else "–",f"{v['opening']:.2f}" if v.get("opening") else "–"))

