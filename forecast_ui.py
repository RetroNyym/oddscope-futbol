"""Daily publication of frozen predictions and independently settled results."""
import queue
import threading
from datetime import datetime
from tkinter import StringVar, Toplevel, ttk

import forecasts
from widgets import add_tree


class ReportsTab(ttk.Frame):
    TAB_TEXT = "Günlük AI raporu"

    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        self.app = app
        self.messages = queue.Queue()
        self.running = False
        self.notice = ""
        self.day = StringVar(value=datetime.now(forecasts.TR).date().isoformat())
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Günlük AI raporu", style="Title.TLabel").pack(side="left")
        ttk.Label(toolbar, text="Maç günü (TSİ)").pack(side="left", padx=(18, 4))
        self.dates = ttk.Combobox(toolbar, textvariable=self.day, state="readonly", width=12)
        self.dates.pack(side="left")
        self.dates.bind("<<ComboboxSelected>>", self.render)
        self.product = ttk.Combobox(toolbar, values=("Tümü", "İddaa", "Spor Toto"), state="readonly", width=12)
        self.product.current(0)
        self.product.pack(side="left", padx=6)
        self.product.bind("<<ComboboxSelected>>", self.render)
        self.model=ttk.Combobox(toolbar,state="readonly",width=18)
        self.model.set("Tüm modeller")
        self.model.pack(side="left")
        self.model.bind("<<ComboboxSelected>>",self.render)
        self.btn = ttk.Button(toolbar, text="Raporu güncelle", command=self.update_report)
        self.btn.pack(side="right")
        self.summary = ttk.Label(self, style="Panel.TLabel", padding=9)
        self.summary.pack(fill="x", pady=8)
        self.info = ttk.Label(self, style="Muted.TLabel")
        self.info.pack(anchor="w", pady=(0, 6))
        body, self.table = add_tree(self, [
            ("time", "Başlama", 104, "center"), ("kind", "Program", 78, "w"),
            ("match", "Maç", 245, "w"), ("pick", "Tahmin", 60, "center"),
            ("prob", "Model %", 75, "e"), ("result", "Sonuç", 58, "center"),
            ("status", "Durum", 90, "w"), ("model", "Model", 165, "w")])
        self.detail = ttk.Label(self, style="Muted.TLabel", wraplength=820)
        self.detail.pack(side="bottom", anchor="w", pady=8)
        body.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.describe)
        ttk.Button(self,text="Modelin kullandığı geçmiş maçlar",command=self.examples).pack(anchor="w")
        self.render()
        self.after(1800, self.update_report)

    def render(self, *_):
        days = [r[0] for r in forecasts.connection().execute(
            "SELECT DISTINCT date(kickoff,'unixepoch','+3 hours') AS day FROM daily_forecasts ORDER BY day DESC")]
        today = datetime.now(forecasts.TR).date().isoformat()
        self.dates.configure(values=["Son 30 gün",*sorted(set([today, *days]), reverse=True)])
        if self.product.get() == "Spor Toto":
            self.dates.configure(values=["Son program", *self.dates.cget("values")])
        elif self.day.get() == "Son program":
            self.day.set(today)
        if self.day.get() == "Son program":
            rows = list(forecasts.connection().execute(
                "SELECT * FROM daily_forecasts WHERE product='Spor Toto' AND cycle=("
                "SELECT cycle FROM daily_forecasts WHERE product='Spor Toto' ORDER BY kickoff DESC LIMIT 1) "
                "ORDER BY event"))
        elif self.day.get()=="Son 30 gün":
            from datetime import timedelta
            end=datetime.now(forecasts.TR).replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
            rows=list(forecasts.connection().execute("SELECT * FROM daily_forecasts WHERE kickoff>=? AND kickoff<? ORDER BY kickoff",
                    ((end-timedelta(days=30)).timestamp(),end.timestamp())))
            rows=[r for r in rows if self.product.get() in ("Tümü",r["product"])]
        else:
            rows = [r for r in forecasts.report(self.day.get())
                if self.product.get() in ("Tümü", r["product"])]
        models=["Tüm modeller",*sorted({r["model"] for r in rows})]
        self.model.configure(values=models)
        if self.model.get() not in models:self.model.current(0)
        if self.model.current()>0:rows=[r for r in rows if r["model"]==self.model.get()]
        settled = [r for r in rows if r["result"]]
        correct = sum(r["pick"] == r["result"] for r in settled)
        rate = f"%{100 * correct / len(settled):.1f}" if settled else "Sonuç bekleniyor"
        self.summary.configure(text=f"{len(rows)} tahmin     ·     {len(rows)-len(settled)} bekleyen"
                                    f"     ·     {correct}/{len(settled)} isabet     ·     {rate}")
        if self.day.get()=="Son program" and rows:
            self.summary.configure(text=f"{rows[0]['cycle']}. hafta · {correct} doğru · {len(settled)} sonuçlandı · {len(rows)} kayıtlı tahmin / 15 maç")
        self.info.configure(text=self.notice or "Başarı oranı yalnızca kesinleşen maçlardan hesaplanır.")
        self.table.delete(*self.table.get_children())
        self.rows = {}
        self.detail.configure(text="")
        for row in rows:
            result = row["result"]
            kickoff = datetime.fromtimestamp(row["kickoff"], forecasts.TR)
            ident = self.table.insert("", "end", values=(kickoff.strftime("%d.%m %H:%M"), row["product"],
                f"{row['home']} – {row['away']}", row["pick"], f"{row['probability']:.1%}",
                result or "–", "Bekliyor" if not result else "İsabet" if result == row["pick"] else "Kaçtı",
                row["model"]))
            self.rows[ident] = row

    def describe(self, *_):
        selection = self.table.selection()
        if selection and selection[0] in self.rows:
            r = self.rows[selection[0]]
            saved = datetime.fromtimestamp(r["saved"], forecasts.TR)
            self.detail.configure(text=f"{r['explanation']}  ·  Tahmin kaydı {saved:%d.%m.%Y %H:%M} TSİ")

    def examples(self):
        import json
        selection=self.table.selection()
        if not selection:return
        row=self.rows[selection[0]]
        con=forecasts.connection()
        exists=con.execute("SELECT 1 FROM sqlite_master WHERE name='model_examples'").fetchone()
        data=con.execute("SELECT examples FROM model_examples WHERE product=? AND event=?",(row["product"],row["event"])).fetchone() if exists else None
        win=Toplevel(self);win.title("Model örnekleri · "+row["home"]+" – "+row["away"])
        if not data:
            ttk.Label(win,text="Bu tahminle birlikte geçmiş maç listesi kaydedilmemiş.",padding=18).pack()
            return
        frame,table=add_tree(win,[("date","Tarih",100,"w"),("league","Lig",110,"w"),("match","Maç",210,"w"),
            ("odds","1 / X / 2",140,"w"),("score","Skor",60,"center")])
        frame.pack(fill="both",expand=True)
        for ts,league,h,a,odds,hs,vs in json.loads(data[0]):
            table.insert("","end",values=(datetime.fromtimestamp(ts,forecasts.TR).strftime("%d.%m.%Y"),league,h+" – "+a,
                " / ".join(str(odds[s]) for s in forecasts.OUTCOMES),f"{hs} – {vs}"))

    def update_report(self):
        if self.running:
            return
        if getattr(self, "next_run", None):
            self.after_cancel(self.next_run)
            self.next_run = None
        self.running = True
        self.btn.state(["disabled"])
        self.info.configure(text="Tahminler ve kesinleşen sonuçlar güncelleniyor…")

        def work():
            try:
                notice = forecasts.run_publication()
            except Exception as exc:
                notice = f"Rapor güncellenemedi ({type(exc).__name__})."
            self.messages.put(notice)
        threading.Thread(target=work, daemon=True).start()
        self.after(300, self.poll)

    def poll(self):
        if self.messages.empty():
            self.after(300, self.poll)
            return
        self.notice = self.messages.get() or "Güncellendi · " + datetime.now().strftime("%H:%M")
        self.running = False
        self.btn.state(["!disabled"])
        self.render()
        self.app.tab_bulletin.render()
        if self.app.coupon_desk.winfo_ismapped():self.app.coupon_desk.render()
        self.next_run = self.after(3600000, self.update_report)

