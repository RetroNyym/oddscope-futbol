"""Browse the independent Club Football archive without blocking the bulletin."""
import queue
import threading
import tkinter as tk
from collections import Counter
from datetime import datetime, timedelta, timezone
from tkinter import filedialog, ttk

import club_archive as archive
from odds_filters import odds_range
from widgets import add_tree, league_label

DETAILS = {
    "Division": "Lig", "MatchDate": "Tarih", "MatchTime": "Kaynak saati (CET-1)",
    "HomeTeam": "Ev sahibi", "AwayTeam": "Deplasman", "HomeElo": "Ev Elo", "AwayElo": "Dep Elo",
    "Form3Home": "Ev son 3 maç puanı", "Form5Home": "Ev son 5 maç puanı",
    "Form3Away": "Dep son 3 maç puanı", "Form5Away": "Dep son 5 maç puanı",
    "FTHome": "MS ev golü", "FTAway": "MS dep golü", "FTResult": "MS sonucu (H/D/A)",
    "HTHome": "İY ev golü", "HTAway": "İY dep golü", "HTResult": "İY sonucu (H/D/A)",
    "HomeShots": "Ev şut", "AwayShots": "Dep şut", "HomeTarget": "Ev isabetli şut",
    "AwayTarget": "Dep isabetli şut", "HomeFouls": "Ev faul", "AwayFouls": "Dep faul",
    "HomeCorners": "Ev korner", "AwayCorners": "Dep korner", "HomeYellow": "Ev sarı kart",
    "AwayYellow": "Dep sarı kart", "HomeRed": "Ev kırmızı kart", "AwayRed": "Dep kırmızı kart",
    "OddHome": "Bet365 MS 1", "OddDraw": "Bet365 MS X", "OddAway": "Bet365 MS 2",
    "MaxHome": "En yüksek MS 1", "MaxDraw": "En yüksek MS X", "MaxAway": "En yüksek MS 2",
    "Over25": "Bet365 2,5 Üst", "Under25": "Bet365 2,5 Alt",
    "MaxOver25": "En yüksek 2,5 Üst", "MaxUnder25": "En yüksek 2,5 Alt",
    "HandiSize": "Asya handikap çizgisi", "HandiHome": "Bet365 AH ev", "HandiAway": "Bet365 AH dep",
    "C_LTH": "Küme: düşük tempo ev", "C_LTA": "Küme: düşük tempo dep",
    "C_VHD": "Küme: ev baskın", "C_VAD": "Küme: dep baskın",
    "C_HTB": "Küme: yüksek tempo dengeli", "C_PHB": "Küme: fiziksel dengeli",
}


def show(value):
    if value is None:
        return "–"
    return f"{value:.2f}" if isinstance(value, float) else str(value)


def score(h, a):
    return f"{h}:{a}" if h is not None and a is not None else "–"


def match_detail(parent, row):
    win = tk.Toplevel(parent)
    win.title(f"{row['HomeTeam']} – {row['AwayTeam']} · Arşiv detayı")
    win.geometry("620x570")
    ttk.Label(win, text=f"{row['MatchDate']}  ·  {league_label(row['Division'])}  ·  {score(row['FTHome'],row['FTAway'])}",
              padding=10).pack(anchor="w")
    frame, table = add_tree(win, [("field", "Alan", 300, "w"), ("value", "Değer", 200, "w")])
    frame.pack(fill="both", expand=True, padx=8, pady=8)
    for field in archive.MATCH_FIELDS:
        table.insert("", "end", values=(DETAILS.get(field, field), show(row[field])))
    ttk.Label(win, text="Kaynak tarihi/saati korunur; oranların açılış veya kapanış olduğu varsayılmaz.",
              wraplength=570, padding=8).pack(anchor="w")


def panel(parent, selected=None):
    """Build the complete archive inside the desktop workspace or a secondary window."""
    win = ttk.Frame(parent)
    win.pack(fill="both", expand=True)
    header = ttk.Frame(win, padding=10)
    header.pack(fill="x")
    ttk.Label(header, text="Club Football · Maç arşivi ve Elo", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
    status = ttk.Label(header, wraplength=1000)
    status.pack(anchor="w", pady=5)
    buttonbar = ttk.Frame(header)
    buttonbar.pack(fill="x")
    ttk.Label(header, text="Football-Data.co.uk / ClubElo · Tarihsel veri; canlı İddaa oranlarından ayrıdır. Eksik değerler – olarak gösterilir.",
              wraplength=1000).pack(anchor="w", pady=(4, 0))
    book = ttk.Notebook(win)
    book.pack(fill="both", expand=True, padx=10, pady=(0, 10))
    match_pane, elo_pane = ttk.Frame(book, padding=8), ttk.Frame(book, padding=8)
    book.add(match_pane, text="Geçmiş maçlar")
    book.add(elo_pane, text="Elo geçmişi")

    def entry(bar, title, width, default=""):
        ttk.Label(bar, text=title).pack(side="left")
        v = tk.StringVar(value=default)
        widget = ttk.Entry(bar, textvariable=v, width=width)
        widget.pack(side="left", padx=(3, 9))
        return v, widget

    def combo(bar, title, values, width):
        ttk.Label(bar, text=title).pack(side="left")
        widget = ttk.Combobox(bar, values=values, width=width, state="readonly")
        widget.pack(side="left", padx=(3, 9))
        widget.current(0)
        return widget

    bar = ttk.Frame(match_pane)
    bar.pack(fill="x", pady=3)
    league = combo(bar, "Lig", ["Tümü"], 14)
    team, team_entry = entry(bar, "Takım", 20, selected.get("home", "") if selected else "")
    opponent, opponent_entry = entry(bar, "Rakip", 20, selected.get("away", "") if selected else "")
    filters = ttk.Frame(match_pane)
    filters.pack(fill="x", pady=3)
    start, start_entry = entry(filters, "Başlangıç", 11)
    selected_end=(datetime.fromtimestamp(selected["ts"],timezone(timedelta(hours=3))).date()-timedelta(days=1)).isoformat() if selected and selected.get("ts") else ""
    end, end_entry = entry(filters, "Bitiş", 11, selected_end)
    outcome = combo(filters, "MS", ["Tümü", "1", "X", "2"], 5)
    side = combo(filters, "Bet365", ["1", "X", "2"], 4)
    low, low_entry = entry(filters, "Min", 6)
    high, high_entry = entry(filters, "Max", 6)
    summary = ttk.Label(match_pane, wraplength=1030)
    summary.pack(anchor="w", pady=5)
    frame, table = add_tree(match_pane, [
        ("day","Tarih",95,"w"),("league","Lig",65,"w"),("home","Ev sahibi",145,"w"),
        ("away","Deplasman",145,"w"),("ht","İY",52,"center"),("ft","MS",52,"center"),
        ("o1","B365 1",66,"e"),("ox","B365 X",66,"e"),("o2","B365 2",66,"e"),
        ("he","Ev Elo",75,"e"),("ae","Dep Elo",75,"e"),("formh","Ev form 5",80,"e"),
        ("forma","Dep form 5",80,"e")])
    frame.pack(fill="both", expand=True)
    foot = ttk.Frame(match_pane)
    foot.pack(fill="x", pady=5)
    match_page = 0
    current = []
    total = 0
    match_page_label = ttk.Label(foot)
    match_page_label.pack(side="left")
    def render_matches(reset=False):
        nonlocal match_page,total,current
        if reset:
            match_page = 0
        ln = league.get()
        division = "" if ln == "Tümü" else ln
        try:
            l, h = odds_range(low.get(), high.get())
            current, stats = archive.matches(page=match_page, division=division, team=team.get().strip(),
                opponent=opponent.get().strip(), start=start.get().strip(), end=end.get().strip(),
                outcome="" if outcome.get()=="Tümü" else outcome.get(), low=l, high=h, side=side.get())
        except (ValueError, OSError, archive.sqlite3.Error) as exc:
            summary.configure(text=f"Filtre hatası: {exc}")
            return
        table.delete(*table.get_children())
        total = stats.get("n", 0)
        for index, r in enumerate(current):
            table.insert("", "end", iid=str(index), values=(r["MatchDate"],r["Division"],r["HomeTeam"],r["AwayTeam"],
                score(r["HTHome"],r["HTAway"]),score(r["FTHome"],r["FTAway"]),
                *[show(r[k]) for k in ("OddHome","OddDraw","OddAway","HomeElo","AwayElo","Form5Home","Form5Away")]))
        if total:
            pct = lambda key: f"%{100*(stats[key] or 0)/total:.1f}"
            summary.configure(text=f"{total:,} maç | MS 1 {pct('wins')} · X {pct('draws')} · 2 {pct('losses')} | "
                f"KG Var {pct('btts')} · 2,5 Üst {pct('over25')} · Gol ort. {stats['avg_goals']:.2f} | "
                f"İY verisi {stats['halves']:,} · Tam MS oranı {stats['ms']:,}")
        else:
            summary.configure(text="Eşleşen maç yok. Arşivi yükleyin veya takım adını kaynak yazımına göre kısaltın.")
        match_page_label.configure(text=f"Sayfa {match_page+1}/{max(1,(total+archive.PAGE_SIZE-1)//archive.PAGE_SIZE)}")
        prev.state(["!disabled"] if match_page else ["disabled"])
        nxt.state(["!disabled"] if (match_page+1)*archive.PAGE_SIZE < total else ["disabled"])

    def move_match(step):
        nonlocal match_page
        new = match_page + step
        if 0 <= new < max(1,(total+archive.PAGE_SIZE-1)//archive.PAGE_SIZE):
            match_page = new
            render_matches()

    prev = ttk.Button(foot, text="Önceki", command=lambda:move_match(-1))
    nxt = ttk.Button(foot, text="Sonraki", command=lambda:move_match(1))
    prev.pack(side="left", padx=6)
    nxt.pack(side="left")
    def detail(*_):
        if table.selection():
            match_detail(win,current[int(table.selection()[0])])
    table.bind("<Double-1>", detail)
    ttk.Button(foot, text="Seçili maçın tüm verileri", command=detail).pack(side="right")
    ttk.Button(bar, text="Ara", command=lambda:render_matches(True)).pack(side="left")
    def clear():
        league.current(0)
        for variable in (team,opponent,start,end,low,high):
            variable.set("")
        outcome.current(0)
        side.current(0)
        render_matches(True)
    ttk.Button(bar,text="Temizle",command=clear).pack(side="left",padx=5)
    for widget in (team_entry,opponent_entry,start_entry,end_entry,low_entry,high_entry):
        widget.bind("<Return>", lambda _:render_matches(True))
    for widget in (league,outcome,side):
        widget.bind("<<ComboboxSelected>>",lambda _:render_matches(True))

    ebar = ttk.Frame(elo_pane)
    ebar.pack(fill="x", pady=4)
    e_team, e_team_entry = entry(ebar,"Kulüp",24,selected.get("home","") if selected else "")
    country, country_entry = entry(ebar,"Ülke kodu",9)
    estart, estart_entry = entry(ebar,"Başlangıç",11)
    eend, eend_entry = entry(ebar,"Bitiş",11,selected_end)
    elo_summary = ttk.Label(elo_pane)
    elo_summary.pack(anchor="w",pady=5)
    ef, et = add_tree(elo_pane,[("date","Tarih",130,"w"),("club","Kulüp",250,"w"),
        ("country","Ülke",90,"center"),("elo","Elo",110,"e")])
    ef.pack(fill="both",expand=True)
    efoot = ttk.Frame(elo_pane)
    efoot.pack(fill="x",pady=5)
    elo_page, elo_total = 0, 0
    elo_label = ttk.Label(efoot)
    elo_label.pack(side="left")
    def render_elo(reset=False):
        nonlocal elo_page, elo_total
        if reset:
            elo_page=0
        try:
            data, elo_total=archive.elo_history(team=e_team.get().strip(),country=country.get().strip(),
                start=estart.get().strip(),end=eend.get().strip(),page=elo_page)
        except (ValueError,OSError,archive.sqlite3.Error) as exc:
            elo_summary.configure(text=f"Filtre hatası: {exc}")
            return
        et.delete(*et.get_children())
        for r in data:
            et.insert("","end",values=(r["date"],r["club"],r["country"],show(r["elo"])))
        elo_summary.configure(text=f"{elo_total:,} Elo kaydı · Tarihsel anlık görüntüler; güncel güç puanı değildir.")
        elo_label.configure(text=f"Sayfa {elo_page+1}/{max(1,(elo_total+archive.PAGE_SIZE-1)//archive.PAGE_SIZE)}")
        eprev.state(["!disabled"] if elo_page else ["disabled"])
        enext.state(["!disabled"] if (elo_page+1)*archive.PAGE_SIZE < elo_total else ["disabled"])
    def move_elo(step):
        nonlocal elo_page
        new=elo_page+step
        if 0 <= new < max(1,(elo_total+archive.PAGE_SIZE-1)//archive.PAGE_SIZE):
            elo_page=new
            render_elo()
    eprev=ttk.Button(efoot,text="Önceki",command=lambda:move_elo(-1))
    enext=ttk.Button(efoot,text="Sonraki",command=lambda:move_elo(1))
    eprev.pack(side="left",padx=6)
    enext.pack(side="left")
    ttk.Button(ebar,text="Ara",command=lambda:render_elo(True)).pack(side="left")
    for widget in (e_team_entry,country_entry,estart_entry,eend_entry):
        widget.bind("<Return>",lambda _:render_elo(True))


    if selected and selected.get("ts"):
        similar = ttk.Frame(book,padding=8)
        book.add(similar,text="Benzer 1-X-2 oranları")
        note=ttk.Label(similar,wraplength=1000)
        note.pack(anchor="w",pady=(0,8))
        sf,st=add_tree(similar,[("date","Tarih",100,"w"),("league","Lig",65,"w"),
            ("home","Ev sahibi",150,"w"),("away","Deplasman",150,"w"),
            ("ht","İY",55,"center"),("ft","MS",55,"center"),
            ("o1","B365 1",65,"e"),("ox","B365 X",65,"e"),("o2","B365 2",65,"e")])
        sf.pack(fill="both",expand=True)
        comparison_rows=[]
        def similar_detail(*_):
            if st.selection():
                match_detail(win,comparison_rows[int(st.selection()[0])])
        st.bind("<Double-1>",similar_detail)
        def render_similar():
            st.delete(*st.get_children())
            odds={k:v[1] for k,v in selected.get("odds",{}).get("Maç Sonucu",{}).items()}
            day=datetime.fromtimestamp(selected["ts"],timezone(timedelta(hours=3))).date().isoformat()
            comparison_rows[:]=archive.comparable_matches(odds,day)
            n=len(comparison_rows)
            for i,r in enumerate(comparison_rows):
                st.insert("","end",iid=str(i),values=(r["MatchDate"],r["Division"],r["HomeTeam"],r["AwayTeam"],
                    score(r["HTHome"],r["HTAway"]),score(r["FTHome"],r["FTAway"]),
                    *[show(r[k]) for k in ("OddHome","OddDraw","OddAway")]))
            if n < 30:
                note.configure(text=f"{n} benzer tarihsel maç. Yüzde göstermek için en az 30 örnek gerekir; üç MS oranı ve yüklü arşiv gerekir.")
                return
            counts=Counter(r["FTResult"] for r in comparison_rows)
            top=Counter(score(r["FTHome"],r["FTAway"]) for r in comparison_rows).most_common(3)
            htf=Counter(r["HTResult"]+"/"+r["FTResult"] for r in comparison_rows if r["HTResult"])
            ht_n=sum(htf.values())
            ht_text=" · ".join(f"{x.replace('H','1').replace('D','X').replace('A','2')}: {c}/{ht_n}" for x,c in htf.most_common(3)) if ht_n>=30 else f"Yetersiz İY verisi ({ht_n})"
            note.configure(text=f"{n} geçmiş maç (Bet365 marjsız 1-X-2 vektörleri); MS 1/X/2: "
                f"{counts['H']}/{counts['D']}/{counts['A']} · En sık skorlar: "+
                " · ".join(f"{x}: {c}/{n}" for x,c in top)+f" | İY/MS: {ht_text}. Tarihsel sıklık, tahmin veya canlı İddaa fiyatı değildir.")
        ttk.Button(similar,text="Benzer maçları hesapla",command=render_similar).pack(anchor="e",pady=5)
    else:
        render_similar=None

    def refresh():
        data = archive.coverage()
        if data:
            status.configure(text=f"{data['match_count']:,} maç · {data['elo_count']:,} Elo kaydı · {data['leagues']} lig · "
                f"{data['first_match']} – {data['last_match']} | Atlanan: "
                f"{data['rejected_matches']+data['rejected_elo']:,} geçersiz, {data['duplicate_matches']+data['duplicate_elo']:,} tekrar")
        else:
            status.configure(text="Arşiv henüz yüklenmedi. GitHub'dan indir veya iki yerel CSV seç.")
        league.configure(values=["Tümü",*archive.divisions()])
        if league.get() not in league.cget("values"):
            league.current(0)
        render_matches(True)
        render_elo(True)

    mail = queue.Queue()
    busy = False
    def run(action):
        nonlocal busy
        if busy:
            return
        busy=True
        download.state(["disabled"]); local.state(["disabled"])
        status.configure(text="Arşiv hazırlanıyor…")
        def work():
            try:
                action(lambda message:mail.put(("progress",message)))
                mail.put(("done",None))
            except Exception as exc:
                mail.put(("error",str(exc)))
        def poll():
            nonlocal busy
            while not mail.empty():
                kind,payload=mail.get()
                if kind=="progress":
                    status.configure(text=payload)
                    continue
                busy=False
                download.state(["!disabled"]);local.state(["!disabled"])
                if kind=="error":
                    status.configure(text=f"İşlem başarısız; önceki arşiv korundu. {payload}")
                else:
                    refresh()
                return
            win.after(180,poll)
        threading.Thread(target=work,daemon=True).start()
        win.after(180,poll)

    def select_csv():
        m=filedialog.askopenfilename(parent=win,title="Matches.csv dosyasını seç",filetypes=[("CSV","*.csv")])
        if not m:
            return
        e=filedialog.askopenfilename(parent=win,title="EloRatings.csv dosyasını seç",filetypes=[("CSV","*.csv")])
        if e:
            run(lambda report:archive.import_files(m,e,report=report))

    download=ttk.Button(buttonbar,text="GitHub arşivini indir / yükle",
                        command=lambda:run(lambda report:archive.download_and_import(report=report)))
    download.pack(side="left")
    local=ttk.Button(buttonbar,text="Yerel CSV yükle",command=select_csv)
    local.pack(side="left",padx=8)
    refresh()
    return win


def window(parent, selected=None):
    win=tk.Toplevel(parent)
    win.title("Oddscope · Club Football Tarihsel Arşiv (2000–2025)")
    win.geometry("1120x700")
    win.minsize(780,510)
    panel(win,selected=selected)
    return win
