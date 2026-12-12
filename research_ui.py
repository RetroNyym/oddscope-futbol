"""Interactive archive, price history and reusable bulletin filters."""
import json
import tkinter as tk
from collections import Counter
from datetime import datetime
from tkinter import ttk, simpledialog

import research
from forecasts import TR
from widgets import add_tree, fmt


def stamp(ts):
    return datetime.fromtimestamp(ts,TR).strftime("%d.%m.%y %H:%M")


def archive_tabs(book, event, row):
    panel = ttk.Frame(book,padding=8)
    book.add(panel,text="Benzer maçlar ve form")
    bar = ttk.Frame(panel)
    bar.pack(fill="x")
    def field(label, values):
        ttk.Label(bar,text=label).pack(side="left")
        box = ttk.Combobox(bar,state="readonly",values=values,width=6)
        box.current(0)
        box.pack(side="left",padx=4)
        return box
    available=[m for m in research.ARCHIVE_MARKETS if m in row["odds"]] or ["Maç Sonucu"]
    market=field("Market",available)
    market.configure(width=17)
    side = field("Seçim",tuple(research.ARCHIVE_MARKETS[available[0]]))
    tol = field("Oran farkı",("0,05","0,00","0,10","0,20"))
    limit = field("Son maç",("5","10"))
    local = tk.BooleanVar()
    same = ttk.Checkbutton(bar,text="Aynı lig",variable=local)
    same.pack(side="left")
    stats = ttk.Label(panel,wraplength=820)
    stats.pack(anchor="w",pady=5)
    frame, table = add_tree(panel,[("kind","Grup",95,"w"),("time","TSİ",105,"w"),("league","Lig",108,"w"),
        ("match","Maç",190,"w"),("score","Skor",55,"center"),("price","Oran",65,"e")])
    frame.pack(fill="both",expand=True)
    def render(*_):
        options=tuple(research.ARCHIVE_MARKETS[market.get()])
        side.configure(values=options)
        if side.get() not in options:side.current(0)
        similar,home,away = research.evidence(row,side.get(),float(tol.get().replace(",",".")),int(limit.get()),local.get(),market.get())
        table.delete(*table.get_children())
        count=Counter("1" if r["hs"]>r["vs"] else "2" if r["vs"]>r["hs"] else "X" for r,_ in similar)
        rates=" · ".join(f"{s}: {count[s]}/{len(similar)} (%{count[s]*100/len(similar):.0f})" for s in ("1","X","2")) if similar else "Eşleşme yok"
        scores=Counter((r["hs"],r["vs"]) for r,_ in similar)
        common=", ".join(f"{h}-{a} ({n})" for (h,a),n in scores.most_common(3)) or "–"
        def form(items):
            kg=sum(min(r["hs"],r["vs"])>0 for r in items)
            over=sum(r["hs"]+r["vs"]>2 for r in items)
            return f"{len(items)} maç · KG Var {kg} · 2,5 Üst {over}"
        stats.configure(text=f"Benzer son oranlarda MS dağılımı · {rates} · Sık skorlar {common}\n"
                        f"Ev sahibinin iç saha formu: {form(home)}   |   Deplasman formu: {form(away)}")
        for group,items in (("İç saha",[(r,None) for r in home]),("Deplasman",[(r,None) for r in away]),("Benzer oran",similar)):
            for r,price in items:
                table.insert("","end",values=(group,stamp(r["ts"]),r["league"],r["home"]+" – "+r["away"],
                             f"{r['hs']} – {r['vs']}",fmt(price)))
    same.configure(command=render)
    for box in (market,side,tol,limit):
        box.bind("<<ComboboxSelected>>",render)
    render()
    past=ttk.Frame(book,padding=8);book.add(past,text="İkili rekabet")
    frame,meet=add_tree(past,[("date","Tarih · TSİ",100,"w"),("league","Lig",100,"w"),("home","Ev sahibi",130,"w"),
                             ("away","Deplasman",130,"w"),("score","Skor",60,"center")])
    frame.pack(fill="both",expand=True)
    pair=(row["home"],row["away"])
    seen=set()
    for g in research.connection().execute("SELECT * FROM archive_games WHERE ts<? AND ((home=? AND away=?) OR (home=? AND away=?)) ORDER BY ts DESC",
                                    (row["ts"],*pair,*pair[::-1])):
        key=g["ts"],g["home"],g["away"]
        if key not in seen:
            meet.insert("","end",values=(stamp(g["ts"]),g["league"],g["home"],g["away"],f"{g['hs']} – {g['vs']}"))
            seen.add(key)
    ttk.Label(past,text=f"Arşivde {len(seen)} karşılaşma").pack(anchor="w")
    moves=ttk.Frame(book,padding=8)
    book.add(moves,text="Oran hareketleri")
    records=research.connection().execute("SELECT market,side,ts,price FROM price_moves WHERE event=? ORDER BY market,side,ts",(event,)).fetchall()
    groups={}
    for m,s,t,p in records:
        groups.setdefault((m,s),[]).append((t,p))
    keys=list(groups)
    choice=ttk.Combobox(moves,state="readonly",width=48,values=[f"{m} · {s}" for m,s in keys])
    choice.pack(anchor="w")
    graph=tk.Canvas(moves,height=140,background="#172334",highlightthickness=0)
    graph.pack(fill="x",pady=6)
    f,hist=add_tree(moves,[("time","Gözlem · TSİ",140,"w"),("price","Oran",80,"e")],height=6)
    f.pack(fill="both",expand=True)
    def draw(*_):
        graph.delete("all")
        hist.delete(*hist.get_children())
        points=groups[keys[choice.current()]] if keys else []
        for t,p in reversed(points):
            hist.insert("","end",values=(stamp(t),fmt(p)))
        if len(points)<2:
            graph.create_text(14,28,anchor="w",fill="white",text="Grafik için iki farklı oran gözlemi gerekiyor.")
            return
        prices=[p for _,p in points]
        lo,hi=min(prices),max(prices)
        width=max(120,graph.winfo_width()-90)
        coords=[v for t,p in points for v in (50+width*(t-points[0][0])/(points[-1][0]-points[0][0]),110-80*(p-lo)/(hi-lo or 1))]
        graph.create_line(*coords,fill="#4cd9cb",width=2)
        for y,val in ((30,hi),(110,lo)):
            graph.create_text(25,y,text=fmt(val),fill="white")
    if keys:choice.current(0)
    choice.bind("<<ComboboxSelected>>",draw)
    graph.bind("<Configure>",draw)
    draw()


def filter_tools(desk):
    win=tk.Toplevel(desk)
    win.title("Filtrelerim ve bülten taraması")
    frame=ttk.Frame(win,padding=12)
    frame.pack(fill="both",expand=True)
    rules=list(desk.rules)
    line=ttk.Label(frame,text="Bültendeki market, seçim ve oran aralığını koşul olarak ekleyin.")
    line.pack(anchor="w")
    listing=tk.Listbox(frame,width=66,height=5)
    listing.pack(fill="x",pady=5)
    def refresh():
        listing.delete(0,"end")
        for m,s,l,h in rules:
            listing.insert("end",f"{m} · {s}   {l or '–'} ile {h or '–'}")
    def add():
        from odds_filters import odds_range
        try:l,h=odds_range(desk.low.get(),desk.high.get())
        except ValueError:
            line.configure(text="Geçerli bir oran aralığı girin.")
            return
        rule=[desk.market.get(),desk.outcome.get(),l,h]
        if rule not in rules:rules.append(rule)
        refresh()
    def remove():
        if listing.curselection():rules.pop(listing.curselection()[0])
        refresh()
    bar=ttk.Frame(frame);bar.pack(fill="x")
    for label,fn in (("Bültendeki koşulu ekle",add),("Seçileni kaldır",remove)):
        ttk.Button(bar,text=label,command=fn).pack(side="left")
    con=research.connection()
    names=ttk.Combobox(frame,state="readonly",values=[r[0] for r in con.execute("SELECT name FROM presets ORDER BY name")])
    names.pack(fill="x",pady=6)
    def load(*_):
        rules[:]=json.loads(con.execute("SELECT rules FROM presets WHERE name=?",(names.get(),)).fetchone()[0])
        refresh()
    names.bind("<<ComboboxSelected>>",load)
    def save():
        name=simpledialog.askstring("Filtreyi kaydet","Filtre adı",parent=win)
        if name and name.strip() and rules:
            with con:con.execute("INSERT OR REPLACE INTO presets VALUES(?,?)",(name.strip(),json.dumps(rules)))
            names.configure(values=[r[0] for r in con.execute("SELECT name FROM presets ORDER BY name")])
            names.set(name.strip())
    def apply():
        desk.rules=rules.copy()
        desk.low.set("");desk.high.set("")
        desk.render();win.destroy()
    def scan():
        result=tk.Toplevel(win);result.title("Bugünkü eşleşmelerim")
        f,tab=add_tree(result,[("filter","Filtre",120,"w"),("match","Maç",200,"w"),("quotes","Eşleşen oranlar",300,"w"),("time","Gözlem · TSİ",115,"w")])
        f.pack(fill="both",expand=True)
        import macnet
        today=datetime.now(TR).date().isoformat()
        for name,data in con.execute("SELECT name,rules FROM presets ORDER BY name"):
            saved=json.loads(data)
            for r in desk.snap["board"]["rows"].values():
                if macnet.day_of(r["ts"])==today and r["state"]=="0" and r["ts"]>datetime.now(TR).timestamp() and research.matches_rules(r,saved):
                    values=", ".join(f"{m} {s} {fmt(r['odds'][m][s][1])}" for m,s,_,_ in saved)
                    observed=r.get("observed") or desk.snap["board"]["received"]
                    tab.insert("","end",values=(name,r["home"]+" – "+r["away"],values,stamp(observed)))
        ttk.Label(result,text=f"{len(tab.get_children())} eşleşme").pack(anchor="w")
    def backtest():
        panel=tk.Toplevel(win);panel.title("Filtreyi geçmişte test et")
        top=ttk.Frame(panel);top.pack(fill="x")
        targets=[(m,s) for m in ("Maç Sonucu","Karşılıklı Gol","Altı/Üstü 2,5") for s in research.ARCHIVE_MARKETS[m]]
        target=ttk.Combobox(top,state="readonly",values=[f"{m} · {s}" for m,s in targets])
        target.current(0);target.pack(side="left")
        period=ttk.Combobox(top,state="readonly",width=12,values=("Son 7 gün","Son 30 gün","Tüm arşiv"))
        period.current(1);period.pack(side="left")
        msg=ttk.Label(panel,wraplength=720);msg.pack(anchor="w")
        frame,table=add_tree(panel,[("date","Tarih",100,"w"),("league","Lig",130,"w"),("match","Maç",210,"w"),
            ("score","Skor",65,"center"),("status","Seçim sonucu",110,"w")])
        frame.pack(fill="both",expand=True)
        def calculate(*_):
            end=datetime.now(TR).timestamp()
            start=(end-86400*(7,30,0)[period.current()]) if period.current()<2 else 0
            table.delete(*table.get_children())
            try:rows=research.replay(rules,targets[target.current()],start,end)
            except ValueError as exc:msg.configure(text=str(exc));return
            hits=sum(state=="İsabetli" for _,state in rows)
            rate=f"%{100*hits/len(rows):.1f}" if rows else "–"
            msg.configure(text=f"Arşivdeki son oranlarla geçmiş test · {hits}/{len(rows)} isabet · {rate}")
            for r,state in rows:
                table.insert("","end",values=(stamp(r["ts"]),r["league"],r["home"]+" – "+r["away"],f"{r['hs']} – {r['vs']}",state))
        for box in (period,target):box.bind("<<ComboboxSelected>>",calculate)
        calculate()
    for label,fn in (("İsimle kaydet",save),("Koşulları bültene uygula",apply),("Bugünkü eşleşmelerim",scan),("Filtreyi geçmişte test et",backtest)):
        ttk.Button(frame,text=label,command=fn).pack(fill="x",pady=2)
    refresh()


def coverage(desk):
    import macnet
    win=tk.Toplevel(desk);win.title("Veri kapsamı")
    frame,table=add_tree(win,[("source","Akış",70,"w"),("day","Tarih",95,"w"),("league","Lig",180,"w"),
        ("count","Maç",55,"e"),("missing","MS eksik",75,"e"),("stamp","Son veri · TSİ",120,"w")])
    frame.pack(fill="both",expand=True)
    for mode,snap in desk.snap.items():
        groups={}
        for row in snap["rows"].values():
            key=macnet.day_of(row["ts"]),row["league"]
            total,missing,ts=groups.get(key,(0,0,0))
            quotes=row["odds"].get("Maç Sonucu",{})
            groups[key]=(total+1,missing+int(any(not quotes.get(s) for s in ("1","X","2"))),
                         max(ts,row.get("observed") or snap["received"]))
        for (day,league),(total,missing,ts) in sorted(groups.items()):
            table.insert("","end",values=("Bülten" if mode=="board" else "Skor",day,league,total,missing,stamp(ts)))
    archive=research.connection().execute("SELECT count(*),min(ts),max(ts) FROM archive_games WHERE event LIKE 'archive:%'").fetchone()
    span=f"{stamp(archive[1])} – {stamp(archive[2])}" if archive[0] else "Henüz veri yok"
    ttk.Label(win,text=f"Harici sonuç arşivi · {archive[0]} maç · {span}").pack(anchor="w")

def alerts_window(parent):
    win=tk.Toplevel(parent);win.title("Oran uyarılarım")
    frame,table=add_tree(win,[("match","Maç",180,"w"),("selection","Market ve seçim",140,"w"),
        ("limit","Eşik",70,"e"),("status","Durum",75,"w"),("time","Gözlem · TSİ",120,"w"),("price","Oran",60,"e")])
    frame.pack(fill="both",expand=True)
    con=research.connection()
    def render():
        table.delete(*table.get_children())
        for r in con.execute("SELECT rowid,* FROM alerts ORDER BY COALESCE(fired,armed) DESC"):
            table.insert("","end",iid=str(r["rowid"]),values=(r["caption"],r["market"]+" "+r["side"],
                r["direction"]+" "+fmt(r["threshold"]),"Gerçekleşti" if r["fired"] else "İzleniyor",
                stamp(r["fired"]) if r["fired"] else "–",fmt(r["price"])))
    def remove():
        selected=table.selection()
        if selected:
            with con:con.execute("DELETE FROM alerts WHERE rowid=?",(selected[0],))
            render()
    ttk.Button(win,text="Seçili uyarıyı kaldır",command=remove).pack(side="left")
    ttk.Button(win,text="Yenile",command=render).pack(side="left")
    render()
