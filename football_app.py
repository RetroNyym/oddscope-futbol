"""Futbol odaklı masaüstü çalışma alanı."""
import queue
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

import research
import stadium_ui
import native_pro
import club_archive_ui
import match_center
import pilot
import football_data
import league_table
import research_ui
import book_archive
import odds_radar
import high_odds
import coupon_ui
import coupons
import score_model
import db
import forecast_ui
import forecasts
import macnet
import theme
import odds_journal
from odds_filters import odds_range, search_key
from widgets import add_tree, fmt


class Desk(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(15, 8))
        self.mode = "board"
        self.rules = []
        self.sort_col = "start"
        self.desc = False
        self.exact_league = ""
        import json
        self.watch = set(json.loads(db.get_meta("watched_matches","[]")))
        self.favs=match_center.favourites()
        self.last_notice=match_center.connection().execute("SELECT COALESCE(MAX(id),0) FROM match_changes").fetchone()[0]
        self.watch_only = tk.BooleanVar(value=False)
        self.snap = {mode: macnet.cached(mode) for mode in ("board", "scores")}
        self.due = dict.fromkeys(self.snap, 0)
        self.busy = set()
        self.failed = set()
        self.messages = queue.Queue()
        self.shown = {}
        header=ttk.Frame(self)
        header.pack(fill="x",pady=(3,8))
        self.heading=ttk.Label(header,font=("Segoe UI",18,"bold"))
        self.heading.pack(side="left")
        ttk.Button(header,text="Yenile",command=self.refresh,style="Quick.TButton").pack(side="right")
        self.updated=ttk.Label(header,style="Muted.TLabel")
        self.updated.pack(side="right",padx=14)
        self.metrics=native_pro.Metrics(self,self)
        self.metrics.pack(fill="x",pady=(0,6))
        filters = ttk.Frame(self,style="Panel.TFrame",padding=(12,9))
        filters.pack(fill="x")
        self.search, self.low, self.high = (tk.StringVar() for _ in range(3))
        self.day = ttk.Combobox(filters, state="readonly", width=12)
        self.market = ttk.Combobox(filters, state="readonly", width=18)
        self.outcome = ttk.Combobox(filters, state="readonly", width=8)
        self.entry = ttk.Entry(filters, textvariable=self.search, width=18)
        fields = [("Takım, lig veya kod", self.entry), ("Tarih", self.day),
                  ("Market", self.market), ("Seçim", self.outcome),
                  ("En az", ttk.Entry(filters, textvariable=self.low, width=6)),
                  ("En çok", ttk.Entry(filters, textvariable=self.high, width=6))]
        for col, (label, widget) in enumerate(fields):
            ttk.Label(filters, text=label, style="PanelMuted.TLabel").grid(row=0,column=col,sticky="w")
            widget.grid(row=1,column=col,sticky="ew",padx=(0,8))
        filters.columnconfigure(0, weight=1)
        ttk.Button(filters, text="Temizle", command=self.reset).grid(row=1,column=6)
        row2=ttk.Frame(filters,style="Panel.TFrame")
        row2.grid(row=2,column=0,columnspan=7,sticky="ew",pady=(5,0))
        ttk.Label(row2,text="Lig",style="PanelMuted.TLabel").pack(side="left")
        self.league_box=ttk.Combobox(row2,state="readonly",width=21)
        self.league_box.pack(side="left",padx=5)
        ttk.Label(row2,text="Durum",style="PanelMuted.TLabel").pack(side="left")
        self.state_box=ttk.Combobox(row2,state="readonly",values=("Tümü","Başlamadı","Canlı","Bitti"),width=10)
        self.state_box.pack(side="left",padx=5)
        ttk.Button(row2,text="Filtreyi uygula",style="Cyan.TButton",command=self.render).pack(side="left",padx=3)
        ttk.Button(row2,text="Koşul ekle",command=self.add_rule).pack(side="left",padx=3)
        ttk.Button(row2,text="Kayıtlı filtreler",command=lambda:research_ui.filter_tools(self)).pack(side="left")
        self.league_box.bind("<<ComboboxSelected>>",self.set_league)
        self.state_box.bind("<<ComboboxSelected>>",self.render)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(4,2))
        self.info = ttk.Label(self, style="Muted.TLabel")
        self.info.pack(side="bottom",anchor="w",pady=(3,0))
        self.reload = ttk.Button(bar, text="Kompakt", command=self.density)
        self.reload.pack(side="right")
        ttk.Button(bar, text="Oran kayıtlarım", command=lambda: odds_journal.history(self)).pack(side="right", padx=4)
        self.analyze = ttk.Button(bar, text="Oran analizi", style="Cyan.TButton", command=self.analyze_match)
        self.analyze.pack(side="right")
        self.special=ttk.Button(bar,text="Skor ve İY/MS",command=lambda:self.analyze_match(True))
        self.special.pack(side="right",padx=4)
        quick=self.quick_tools=ttk.Frame(bar)
        quick.pack(side="left",fill="x",expand=True)
        ttk.Button(quick,text="Tüm günler",command=lambda:self.quick("Tümü")).pack(side="left",padx=(0,6))

        ttk.Checkbutton(quick,text="İzlediklerim",variable=self.watch_only,command=self.render).pack(side="left")
        ttk.Button(quick,text="İzle / bırak",command=self.toggle_watch).pack(side="left")
        self.alert_button=ttk.Button(quick,text="Oran uyarıları",command=lambda:research_ui.alerts_window(self))
        self.alert_button.pack(side="left")
        self.filter_note=ttk.Label(row2,style="PanelMuted.TLabel")
        self.filter_note.pack(side="left",padx=5)
        self.live = tk.BooleanVar(value=False)
        self.live_toggle = ttk.Checkbutton(bar,text="Yalnızca oynananlar",variable=self.live,command=self.render)
        split = self.split = ttk.Panedwindow(self, orient="horizontal")
        split.pack(fill="both", expand=True)
        left = ttk.Frame(split)
        right = ttk.Frame(split,style="Panel.TFrame",padding=10)
        split.add(left,weight=3)
        split.add(right,weight=2)
        titlebar=ttk.Frame(left,style="Panel.TFrame",padding=(9,4))
        titlebar.pack(fill="x")
        ttk.Label(titlebar,text="Karşılaşmalar",style="CardHead.TLabel").pack(side="left")
        self.matches_count=ttk.Label(titlebar,style="PanelMuted.TLabel")
        self.matches_count.pack(side="right")
        body,self.table = add_tree(left,[
            ("start","Başlama · TSİ",99,"center"),("league","Lig",118,"w"),
            ("home","Ev sahibi",132,"w"),("score","Skor",52,"center"),("away","Deplasman",132,"w"),
            ("state","Durum",85,"w"),("1","1",48,"e"),("X","X",48,"e"),("2","2",48,"e")])
        body.pack(fill="both",expand=True)
        self.table.tag_configure("alternate",background="#172436")
        self.table.tag_configure("live",background=theme.C["cyan_dark"],foreground=theme.C["cyan"])
        self.table.bind("<<TreeviewSelect>>",self.details)
        for col in self.table["columns"]:
            self.table.heading(col,command=lambda c=col:self.sort_by(c))
        self.table.bind("<Double-1>",self.cell_filter)
        self.table.bind("<Configure>",self.fit_columns)
        self.stadium=stadium_ui.Stadium(right)
        self.stadium.pack(fill="x",pady=(0,6))
        tabs=self.tabs=ttk.Notebook(right)
        tabs.pack(fill="both",expand=True)
        self.terminal=stadium_ui.Terminal(tabs)
        prices=ttk.Frame(tabs,style="Panel.TFrame")
        info=ttk.Frame(tabs,style="Panel.TFrame",padding=8)
        tabs.add(self.terminal,text="Analiz")
        self.models=native_pro.Analysis(tabs)
        tabs.add(self.models,text="Modeller")
        tabs.add(prices,text="Oranlar")
        tabs.add(info,text="Bilgi")
        self.center=match_center.MatchCenter(tabs,self)
        tabs.insert(2,self.center,text="Takip")
        self.club_context=native_pro.ArchiveContext(tabs)
        tabs.add(self.club_context,text="Arşiv")
        tabs.bind("<<NotebookTabChanged>>",self.show_models)
        self.match = ttk.Label(info,style="Panel.TLabel",font=(theme.FONT,14,"bold"),wraplength=355)
        self.match.pack(anchor="w")
        self.meta = ttk.Label(info,style="PanelMuted.TLabel",wraplength=355)
        self.meta.pack(anchor="w",pady=(3,8))
        self.estimate = ttk.Label(info,style="Panel.TLabel",wraplength=355)
        self.estimate.pack(anchor="w",pady=(0,8))
        body,self.prices = add_tree(prices,[("m","Market",120,"w"),("o","Seçim",65,"w"),
                                           ("open","Açılış",55,"e"),("now","Oran",55,"e")])
        body.pack(fill="both",expand=True)
        for cb in (self.day,self.market,self.outcome):
            cb.bind("<<ComboboxSelected>>",self.render)
        for var in (self.search,self.low,self.high):
            var.trace_add("write",self.render)
        self.switch("board")
        self.after_idle(self.tick)

    def show_models(self,*_):
        row=self.shown.get(next(iter(self.table.selection()),None))
        if self.tabs.select()==str(self.models):
            self.models.show(row)
        elif self.tabs.select()==str(self.club_context):
            self.club_context.show(row)

    def density(self):
        compact=self.reload["text"]=="Kompakt"
        ttk.Style(self).configure("Treeview",rowheight=26 if compact else 36)
        self.reload.configure(text="Rahat" if compact else "Kompakt")

    def fit_columns(self,event):
        widths=(92,100,126,44,126,72,42,42,42)
        scale=max(490,event.width-4)/sum(widths)
        for col,width in zip(self.table["columns"],widths):
            self.table.column(col,width=int(width*scale),minwidth=24,stretch=False)

    def set_league(self,*_):
        self.exact_league=self.league_box.get()
        if self.exact_league=="Tüm ligler":self.exact_league=""
        self.render()

    def add_rule(self):
        try:low,high=odds_range(self.low.get(),self.high.get())
        except ValueError:
            self.info.configure(text="Geçerli bir oran aralığı girin.");return
        rule=[self.market.get(),self.outcome.get(),low,high]
        if rule not in self.rules:self.rules.append(rule)
        self.low.set("");self.high.set("")
        self.render()

    def cell_filter(self,event):
        iid=self.table.identify_row(event.y)
        col=self.table.identify_column(event.x)
        if iid not in self.shown:
            return
        row=self.shown[iid]
        if col=="#2":
            self.exact_league=row["league"]
        elif col in ("#3","#5"):
            self.search.set(row["home" if col=="#3" else "away"])
        elif col in ("#7","#8","#9"):
            side=forecasts.OUTCOMES[int(col[1:])-7]
            quote=row["odds"].get("Maç Sonucu",{}).get(side)
            if quote:
                self.market.set("Maç Sonucu"); self.outcome.set(side)
                self.low.set(str(quote[1])); self.high.set(str(quote[1]))
        else:
            self.analyze_match()
        self.render()

    def toggle_watch(self):
        import json
        selection=self.table.selection()
        if selection:
            self.watch.symmetric_difference_update([selection[0]])
            db.set_meta("watched_matches",json.dumps(sorted(self.watch)))
            self.render()

    def quick(self,value):
        if value=="Canlı":
            self.winfo_toplevel().open("scores")
            self.live.set(True)
        else:
            if self.mode!="board": self.winfo_toplevel().open("board")
            self.day.set(value)
        self.render()

    def sort_by(self,col):
        self.desc=not self.desc if self.sort_col==col else False
        self.sort_col=col
        self.render()

    def switch(self, mode):
        self.mode = mode
        self.heading.configure(text="Futbol bülteni" if mode=="board" else "Canlı skor")
        if mode == "scores":
            self.live_toggle.pack(side="right",padx=8)
        else:
            self.live_toggle.pack_forget()
        self.reset()

    def reset(self):
        self.state_box.set("Tümü")
        self.rules.clear()
        self.exact_league=""
        self.watch_only.set(False)
        self.live.set(False)
        self.day.set("Bugün")
        self.market.set("Maç Sonucu")
        self.outcome.set("1")
        for var in (self.low,self.high,self.search):
            var.set("")
        self.render()

    def refresh(self, mode=None):
        mode = mode or self.mode
        if mode in self.busy:
            return
        self.busy.add(mode)
        self.render()
        def work():
            try:
                snapshot = macnet.download(mode)
            except Exception:
                snapshot = None
            self.messages.put((mode,snapshot))
        threading.Thread(target=work,daemon=True).start()

    def tick(self):
        changed = False
        while not self.messages.empty():
            mode,snap = self.messages.get_nowait()
            self.busy.discard(mode)
            if snap is None:
                self.failed.add(mode)
            else:
                self.snap[mode] = snap
                self.failed.discard(mode)
            self.due[mode] = time.monotonic() + (300 if mode=="board" and snap else 60)
            changed = True
        tracking=self.watch or any(self.favs.values())
        if (tracking or self.winfo_toplevel().current=="won" or self.winfo_ismapped() and self.mode=="board") and "scores" not in self.busy and time.monotonic()>=self.due["scores"]:
            self.refresh("scores")
        if self.winfo_ismapped() and self.mode not in self.busy and time.monotonic()>=self.due[self.mode]:
            self.refresh()
        elif changed or (self.mode=="board" and time.time()>=self.next_start):
            self.render()
        app=self.winfo_toplevel()
        if changed:
            recent=match_center.connection().execute("SELECT * FROM match_changes WHERE followed=1 AND id>? ORDER BY id DESC LIMIT 1",(self.last_notice,)).fetchone()
            if recent:
                self.last_notice=recent["id"]
                app.show_notice(recent["title"]+" · "+recent["detail"])
            coupons.build()
            if app.coupon_desk.winfo_ismapped():app.coupon_desk.render()
        if app.current=="moves":
            if changed:app.workspace.refresh_prices()
            if time.monotonic()>=self.due["board"]:self.refresh("board")
        if app.high_picks.winfo_ismapped() and (changed or app.high_picks.version!=(self.snap["board"].get("received"),macnet.day_of(time.time())) and not app.high_picks.busy):
            app.high_picks.refresh(self.snap["board"])
        if (app.high_picks.winfo_ismapped() or app.coupon_desk.winfo_ismapped()) and time.monotonic()>=self.due["board"] and "board" not in self.busy:
            self.refresh("board")
        self.after(1000,self.tick)

    @staticmethod
    def choices(cb, values, default):
        cb.configure(values=values)
        if cb.get() not in values:
            cb.set(default if default in values else values[0])

    def render(self,*_):
        snap = self.snap[self.mode]
        board = self.mode == "board"

        now = time.time()
        rows = dict(snap["rows"])
        if board:
            for ident,score in self.snap["scores"]["rows"].items():
                if ident in rows:
                    older=rows[ident]
                    if score["state"]!="0" or (score.get("observed") or self.snap["scores"]["received"]) >= (older.get("observed") or snap["received"]):
                        rows[ident]={**older,"bulletin_price":True,**{k:score[k] for k in ("hs","vs","state","half")},
                                     "score_time":score.get("observed") or self.snap["scores"]["received"]}
                elif ident in self.watch or match_center.matches(score,self.favs):
                    rows[ident]={**score,"retained":True}
        self.next_start=float("inf")
        today=datetime.now(forecasts.TR).date()
        selected_day={"Bugün":today.isoformat(),"Yarın":(today+timedelta(days=1)).isoformat()}.get(self.day.get(),self.day.get())
        self.choices(self.day,["Bugün","Yarın","Tümü",*sorted({macnet.day_of(r["ts"]) for r in rows.values()})],"Bugün")
        self.league_box.configure(values=["Tüm ligler",*sorted({r["league"] for r in rows.values()})])
        self.league_box.set(self.exact_league or "Tüm ligler")
        markets = sorted({m for r in rows.values() for m in r["odds"]})
        self.choices(self.market,markets or ["Maç Sonucu"],"Maç Sonucu")
        options = sorted({s for r in rows.values() for s in r["odds"].get(self.market.get(),{})})
        self.choices(self.outcome,options or ["1"],"1")
        try:
            low,high = odds_range(self.low.get(),self.high.get())
        except ValueError:
            self.shown.clear()
            self.table.delete(*self.table.get_children())
            self.details()
            self.info.configure(text="Oran aralığını kontrol edin. Alt sınır üst sınırı aşamaz.")
            return
        selection = self.table.selection()
        pos = self.table.yview()
        self.table.delete(*self.table.get_children())
        self.shown.clear()
        query = search_key(self.search.get().strip())
        def order(pair):
            r=pair[1]
            if self.sort_col in forecasts.OUTCOMES:
                val=r["odds"].get("Maç Sonucu",{}).get(self.sort_col,[None,None])[1]
                return val if val is not None else (float("-inf") if self.desc else float("inf"))
            if self.sort_col=="score":
                return int(r["hs"] or 0)+int(r["vs"] or 0) if all(str(x).isdigit() for x in (r["hs"],r["vs"])) else -1
            return r.get(self.sort_col,r["ts"])
        for ident,r in sorted(rows.items(),key=order,reverse=self.desc):
            live = r["state"] in macnet.LIVE
            state=self.state_box.get()
            if state=="Başlamadı" and r["state"]!="0" or state=="Canlı" and not live or state=="Bitti" and r["state"] not in ("4","12","17"):
                continue
            if not board and self.live.get() and not live:
                continue
            if selected_day not in ("Tümü",macnet.day_of(r["ts"])):
                continue
            if self.watch_only.get() and ident not in self.watch and not match_center.matches(r,self.favs) or self.exact_league and r["league"]!=self.exact_league:
                continue
            if not research.matches_rules(r,self.rules):
                continue
            if query not in search_key(f"{r['home']} {r['away']} {r['league']} {r['code']}"):
                continue
            quote = r["odds"].get(self.market.get(),{}).get(self.outcome.get(),[None,None])[1]
            if low is not None and (quote is None or quote<low):
                continue
            if high is not None and (quote is None or quote>high):
                continue
            self.shown[ident] = r
            score = "–" if r["state"]=="0" or None in (r["hs"],r["vs"]) else f"{r['hs']} – {r['vs']}"
            ms = r["odds"].get("Maç Sonucu",{})
            self.table.insert("","end",iid=ident,tags=("live",) if live else ("alternate",) if len(self.shown)%2==0 else (),values=(
                datetime.fromtimestamp(r["ts"],forecasts.TR).strftime("%d.%m %H:%M"),
                r["league"],r["home"],score,r["away"],macnet.STATES.get(r["state"],"–"),
                *(fmt(ms.get(k,[None,None])[1]) or "–" for k in forecasts.OUTCOMES)))
        if selection and selection[0] in self.shown:
            self.table.selection_set(selection[0])
            if pos:self.table.yview_moveto(pos[0])
        elif self.shown:
            first=next((k for k,r in self.shown.items() if r["state"]=="0" and r["ts"]>now),next(iter(self.shown))) if board else next(iter(self.shown))
            self.table.selection_set(first)
            self.table.see(first)
        self.matches_count.configure(text=f"{len(self.shown)} maç")
        self.details()
        ts=snap.get("source_time") or snap["received"]
        stamp=datetime.fromtimestamp(ts,forecasts.TR).strftime("%d.%m %H:%M TSİ") if ts else ""
        note="Yenileniyor…" if self.mode in self.busy else "Bağlantı yok · son kayıt" if self.mode in self.failed else ""
        if snap.get("partial"): note += "  Eksik gün: "+", ".join(snap["partial"])
        retained=sum(bool(r.get("retained")) for r in rows.values() if selected_day in ("Tümü",macnet.day_of(r["ts"])))
        if retained:note+="  İzleme listesinden "+str(retained)+" ek maç"
        counts=snap.get("counts",{})
        source_count=sum(counts.values()) if selected_day=="Tümü" and counts and not snap.get("partial") else counts.get(selected_day,"–")
        fired=research.connection().execute("SELECT COUNT(*) FROM alerts WHERE fired IS NOT NULL").fetchone()[0]
        self.alert_button.configure(text=f"Oran uyarıları ({fired})" if fired else "Oran uyarıları")
        self.filter_note.configure(text=" · ".join(f"{m} {s} [{l or '–'} / {h or '–'}]" for m,s,l,h in self.rules),wraplength=240)
        self.info.configure(text="  ·  ".join(filter(None,[f"{len(self.shown)} gösterilen · {sum(1 for r in rows.values() if selected_day in ('Tümü',macnet.day_of(r['ts'])))} yüklenen · {source_count} kaynak","MacSonuclari1",stamp,note])))
        self.updated.configure(text="Yenileniyor…" if self.mode in self.busy else ("Son güncelleme  "+stamp if stamp else "Bülten bekleniyor"))
        self.metrics.update_counts()

    def analyze_match(self,special=False):
        selected = self.table.selection()
        if selected and selected[0] in self.shown:
            snap = self.snap[self.mode]
            odds_journal.analyze(self, selected[0], self.shown[selected[0]],
                                 self.shown[selected[0]].get("observed") or snap.get("source_time") or snap["received"], self.prices.item(self.prices.focus(), "values"),special=special)

    def details(self,*_):
        selection=self.table.selection()
        r=self.shown.get(selection[0]) if selection else None
        for btn in (self.analyze,self.special):btn.configure(state="normal" if r else "disabled")
        self.prices.delete(*self.prices.get_children())
        self.center.show(selection[0] if selection else None,r)
        self.show_models()
        self.stadium.show("Futbol bülteni" if self.mode=="board" else "Canlı skor",r)
        if not r:
            self.terminal.show(None,None,{})
            self.match.configure(text="Eşleşen maç yok")
            self.meta.configure(text="")
            self.estimate.configure(text="")
            return
        self.match.configure(text=r["home"]+" – "+r["away"])
        observed=r.get("observed") or self.snap[self.mode]["received"]
        label="Maç öncesi bülten oranı" if self.mode=="board" and (r["state"]=="0" or r.get("bulletin_price")) else "Son kaynak oranı"
        score_time=r.get("score_time") or (observed if self.mode=="scores" else None)
        self.meta.configure(text=("★ İzleniyor · " if selection[0] in self.watch else "")+
                            f"{label} {odds_journal.stamp(observed)} · Skor {odds_journal.stamp(score_time)}\n"+
                            f"{r['league']}  ·  Kod {r['code'] or '–'}" +
                            (f"  ·  İlk yarı {r['half']}" if r["half"] else ""))
        for market,options in r["odds"].items():
            for side,(opening,current) in options.items():
                self.prices.insert("","end",values=(market,side,fmt(opening) or "–",fmt(current)))
        vector=forecasts.vector({k:v[1] for k,v in r["odds"].get("Maç Sonucu",{}).items()})
        lines=[]
        advanced=score_model.for_event(selection[0],r)
        self.terminal.show(selection[0],r,advanced)
        for market,choices in advanced.items():
            best,prob,price,_,n=choices[0]
            lines.append(f"{market}  {best}  ·  %{prob*100:.1f}  ·  {n} geçmiş maç")
        if vector:
            lines.append("Piyasa olasılığı  ·  "+"   ".join(f"{k} %{v*100:.1f}" for k,v in zip(forecasts.OUTCOMES,vector)))
        pred=forecasts.connection().execute("SELECT pick,probability,explanation FROM daily_forecasts WHERE product='İddaa' AND event=?",("mac:"+selection[0],)).fetchone()
        if pred:
            lines.append(f"AI tahmini {pred[0]}  ·  %{pred[1]*100:.1f}\n{pred[2]}")
        self.estimate.configure(text="\n".join(lines) or "Bu maçta henüz yeterli oran yok.")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        db.init_db()
        theme.apply(self,hide_tabs=False)
        self.title("Oddscope Pro  |  Futbol")
        self.geometry(f"{min(1550,self.winfo_screenwidth()-40)}x{min(940,self.winfo_screenheight()-90)}")
        self.minsize(900,580)
        self.rail=ttk.Frame(self,style="Sidebar.TFrame",padding=10)
        self.rail.pack(side="left",fill="y")
        self.brand=tk.Canvas(self.rail,width=180,height=48,highlightthickness=0,bg=theme.C["sidebar"])
        self.brand.create_oval(4,10,30,36,outline=theme.C["cyan"],width=2)
        self.brand.create_arc(9,15,25,31,start=35,extent=285,style="arc",outline=theme.C["cyan"],width=2)
        self.brand.create_line(17,23,29,7,fill=theme.C["cyan"],width=3)
        self.brand.create_text(38,23,text="ODDSCOPE",anchor="w",fill="#f2f7ed",font=("Bahnschrift",15,"bold"))
        self.brand.create_text(146,23,text="PRO",anchor="w",fill=theme.C["cyan"],font=("Bahnschrift",10,"bold"))
        self.nav={}
        self.links=(("board","Futbol bülteni"),("scores","Canlı skor"),("espn","Kadro ve olaylar"),
                    ("moves","Oran hareketleri"),("high","Yüksek oranlar"),("test","Geçmiş test"),
                    ("coupons","Günün kuponları"),("won","Tutanlar"),("toto","Spor Toto"),
                    ("report","AI raporları"),("data","Veri merkezi"),("club","Club Football arşivi"))
        self.groups={key:ttk.Label(self.rail,text=text,style="SideStat.TLabel") for key,text in
                     (("board","MAÇ MERKEZİ"),("moves","ANALİZ"),("coupons","KUPONLAR"),("report","RAPORLAR"))}
        icons=dict(zip(dict(self.links),"▤ ● ♟ ↗ ◆ ◷ ▥ ★ ◉ ▦ ⚙ ▣".split()))
        self.current="board"
        for key,label in self.links:
            btn=ttk.Button(self.rail,text=icons[key]+"    "+label,command=lambda k=key:self.open(k))
            btn.pack(fill="x",pady=2)
            self.nav[key]=btn
        self.tools_button=ttk.Menubutton(self.rail,text="Arşiv ve veriler")
        tools=tk.Menu(self.tools_button,tearoff=False)
        tools.add_command(label="Oran radarı · Canlı ve bürolar",command=lambda:odds_radar.window(self))
        tools.add_command(label="Bülten kapsamı ve performans karnesi",command=lambda:pilot.window(self))
        tools.add_command(label="Statof fikstürü ve metrik rehberi",command=lambda:football_data.window(self))
        tools.add_command(label="Lig puan durumu",command=lambda:league_table.window(self))
        tools.add_command(label="Takip bildirimleri",command=lambda:match_center.notifications(self.tab_bulletin))
        tools.add_command(label="Büro arşivi",command=lambda:book_archive.window(self))
        tools.add_command(label="Club Football · Tarihsel arşiv",command=lambda:self.open("club"))
        tools.add_command(label="Seçili maçın Club Football geçmişi",command=self.historical_match)
        tools.add_command(label="Veri kapsamı",command=lambda:research_ui.coverage(self.tab_bulletin))
        self.tools_button.configure(menu=tools)
        self.tools_button.pack(side="bottom",fill="x")
        self.radar_button=ttk.Button(self.rail,text="Oran radarı",command=lambda:odds_radar.window(self))
        self.radar_button.pack(fill="x",pady=5)
        self.pages_button=ttk.Menubutton(self.rail)
        pages=tk.Menu(self.pages_button,tearoff=False)
        for key,label in self.links:pages.add_command(label=label,command=lambda k=key:self.open(k))
        self.pages_button.configure(menu=pages)
        self.compact=None
        self.workspace=native_pro.Workspace(self)
        self.high_picks=high_odds.Picks(self)
        self.coupon_desk=coupon_ui.CouponDesk(self)
        self.tab_bulletin=Desk(self)
        self.reports=forecast_ui.ReportsTab(self,self)
        self.open("board")
        self.bind("<Configure>",self.resize)
        self.bind("<F11>",lambda _:self.attributes("-fullscreen",not self.attributes("-fullscreen")))
        self.bind("<Escape>",lambda _:self.attributes("-fullscreen",False))
        self.bind("<Control-f>",lambda _:self.tab_bulletin.entry.focus_set() if self.tab_bulletin.winfo_ismapped() else None)

    def historical_match(self):
        row=self.tab_bulletin.shown.get(next(iter(self.tab_bulletin.table.selection()),None))
        club_archive_ui.window(self,selected=row)

    def show_notice(self,message):
        previous=getattr(self,"notice_button",None)
        if previous is not None and previous.winfo_exists():previous.destroy()
        banner=ttk.Button(self,text=message,style="Cyan.TButton",command=lambda:match_center.notifications(self.tab_bulletin))
        self.notice_button=banner
        banner.place(relx=1,x=-12,y=12,anchor="ne")
        banner.after(9000,banner.destroy)

    def destroy(self):
        for job in self.tk.splitlist(self.tk.call("after","info")):
            self.tk.call("after","cancel",job)
        super().destroy()

    def resize(self,event):
        if event.widget is not self:return
        compact=event.width<1220 or event.height<690
        self.tab_bulletin.stadium.configure(height=64 if event.height<800 else 104)
        self.tab_bulletin.metrics.configure(height=1 if event.height<680 else 86)
        if compact==self.compact:return
        quick=self.tab_bulletin.quick_tools
        quick.pack_forget()
        if compact:quick.pack(side="bottom",fill="x",before=self.tab_bulletin.reload)
        else:quick.pack(side="left",fill="x",expand=True)
        self.compact=compact
        visible=next((w for w in (self.tab_bulletin,self.reports,self.coupon_desk,self.high_picks,self.workspace) if w.winfo_manager()=="pack"),None)
        self.rail.pack_forget()
        self.rail.pack(side="top" if compact else "left",fill="x" if compact else "y",before=visible)
        for widget in self.rail.winfo_children():
            widget.pack_forget()
        if compact:
            self.brand.pack(side="left",padx=(0,14))

            self.pages_button.pack(side="left")
            self.radar_button.pack(side="left",padx=4)
            self.tools_button.pack(side="right")
        else:
            self.brand.pack(anchor="w",pady=(2,5))
            for key,btn in self.nav.items():
                if key in self.groups:self.groups[key].pack(anchor="w",padx=10,pady=(12,5))
                btn.pack(fill="x",pady=1)
            self.radar_button.pack(fill="x",pady=5)
            self.tools_button.pack(side="bottom",fill="x")
        self.tab_bulletin.split.after_idle(self.adjust_split)

    def adjust_split(self):
        split=self.tab_bulletin.split
        if split.winfo_width()>100:split.sashpos(0,int(split.winfo_width()*.60))

    def open(self,key):
        self.current=key
        self.pages_button.configure(text=dict(self.links)[key]+"  ▾")
        self.workspace.pack_forget()
        self.tab_bulletin.pack_forget()
        self.reports.pack_forget()
        self.high_picks.pack_forget()
        self.coupon_desk.pack_forget()
        for k,btn in self.nav.items():
            btn.configure(style="ActiveNav.TButton" if k==key else "Nav.TButton")
        if key in ("board","scores"):
            self.tab_bulletin.pack(fill="both",expand=True)
            self.tab_bulletin.switch(key)
            self.after_idle(self.adjust_split)
        elif key in ("test","espn","moves","data","club"):
            self.workspace.pack(fill="both",expand=True)
            self.workspace.show(key)
        elif key=="high":
            self.high_picks.pack(fill="both",expand=True)
            self.high_picks.refresh(self.tab_bulletin.snap["board"])
            if time.monotonic()>=self.tab_bulletin.due["board"]:self.tab_bulletin.refresh("board")
        elif key in ("coupons","won"):
            coupons.build()
            self.coupon_desk.pack(fill="both",expand=True)
            self.coupon_desk.show(key=="won")
            if time.monotonic()>=self.tab_bulletin.due["board"]:self.tab_bulletin.refresh("board")
        else:
            self.reports.pack(fill="both",expand=True,padx=8,pady=6)
            self.reports.product.set("Spor Toto" if key=="toto" else "Tümü")
            if key=="toto":
                self.reports.day.set("Son program")
            self.reports.render()
