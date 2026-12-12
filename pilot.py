"""Daily bulletin coverage and settlement-based performance summaries."""
import math
from collections import defaultdict
from datetime import datetime
import tkinter as tk
from tkinter import ttk

import db
import forecasts
from widgets import add_tree

LEAGUES = {"108": "Türkiye Süper Lig", "9462": "Türkiye 1. Lig", "136": "İngiltere Premier League"}
PICKS = ("4+", "5+", "6+", "1/2", "2/1", "1/0", "2/0")


def connection():
    con = db.get_conn()
    con.execute("""CREATE TABLE IF NOT EXISTS pilot_events(day TEXT, league TEXT, event TEXT,
        mask INTEGER NOT NULL, PRIMARY KEY(day,league,event))""")
    con.execute("CREATE TABLE IF NOT EXISTS pilot_days(day TEXT PRIMARY KEY, observed REAL)")
    return con


def market_mask(odds):
    def priced(market, side):
        pair = odds.get(market, {}).get(side)
        return bool(pair and isinstance(pair[1], (int,float)) and math.isfinite(pair[1]) and pair[1] > 1)
    enabled = [priced(f"Altı/Üstü {n},5","Üst") for n in (3,4,5)]
    enabled[2] |= priced("Toplam Gol","6+ gol")
    enabled.extend(priced("İlk Yarı/Maç Sonucu", p) for p in PICKS[3:])
    return sum(1 << i for i, value in enumerate(enabled) if value)


def observe(rows, received, day):
    con = connection()
    with con:
        con.execute("INSERT INTO pilot_days VALUES(?,?) ON CONFLICT(day) DO UPDATE SET observed=max(observed,excluded.observed)",(day,received))
        for event,row in rows.items():
            league = str(row.get("league_id"))
            if league not in LEAGUES or row.get("retained") or datetime.fromtimestamp(row["ts"],forecasts.TR).date().isoformat()!=day:
                continue
            source = row.get("observed")
            fresh = source and 0 <= received-source <= 3600
            mask = market_mask(row["odds"]) if fresh and row["state"]=="0" and received<row["ts"] else 0
            con.execute("""INSERT INTO pilot_events VALUES(?,?,?,?) ON CONFLICT(day,league,event)
                DO UPDATE SET mask=mask | excluded.mask""",(day,league,event,mask))


def coverage():
    con = connection()
    rows = []
    for day, in con.execute("SELECT day FROM pilot_days ORDER BY day DESC LIMIT 7"):
        for league, name in LEAGUES.items():
            masks = [r[0] for r in con.execute("SELECT mask FROM pilot_events WHERE day=? AND league=?",(day,league))]
            rows.append((day,name,len(masks),*(sum(bool(m & (1<<i)) for m in masks) for i in range(7))))
    return rows


def performance(tickets):
    groups = defaultdict(list)
    seen = set()
    for t in sorted(tickets,key=lambda item:item["created"]):
        if t["product"]!="İddaa": continue
        legs = t["legs"]
        payout = math.prod(v["price"] for v in legs if v["status"]!="İade") if t["status"]=="Tuttu" else 0
        groups["Kombine",t["title"],"—"].append((t["status"],payout,None))
        for v in legs:
            market = v.get("market","Maç Sonucu")
            key = (v["event"],market,v["pick"])
            if key in seen: continue
            seen.add(key)
            prob = v["probability"]
            low = min(95,int(round(prob*100,8)//5)*5)
            groups["Tek seçim",market+" · "+v["pick"].replace("X","0"),f"%{low}–{low+5}"].append((v["status"],v["price"],prob))
    for key,items in sorted(groups.items()):
        done = [r for r in items if r[0] in ("İsabet","Kaçtı","Tuttu","Tutmadı")]
        wins = [r for r in done if r[0] in ("İsabet","Tuttu")]
        n = len(done)
        model = sum(r[2] for r in done)/n if n and key[0]=="Tek seçim" else None
        yield (*key,len(items),n,len(wins),sum(s=="Bekliyor" for s,_,_ in items),sum(s=="İade" for s,_,_ in items),
               f"{model:.1%}" if model is not None else "—", f"{len(wins)/n:.1%}" if n else "—",
               f"{sum(r[1] for r in wins)/n-1:+.1%}" if n else "—")


def daily_performance():
    groups = defaultdict(list)
    for r in forecasts.connection().execute("SELECT product,model,probability,pick,result FROM daily_forecasts"):
        groups[r["product"],r["model"]].append(r)
    for key,rows in sorted(groups.items()):
        done = [r for r in rows if r["result"] in forecasts.OUTCOMES]
        correct = sum(r["pick"]==r["result"] for r in done)
        n = len(done)
        yield (*key,len(rows),n,correct,len(rows)-n,
               f"{sum(r['probability'] for r in done)/n:.1%}" if n else "—",
               f"{correct/n:.1%}" if n else "—")


def window(parent):
    import coupons
    w = tk.Toplevel(parent)
    w.title("Bülten kapsamı ve performans karnesi")
    w.geometry("1090x510")
    tabs = ttk.Notebook(w)
    tabs.pack(fill="both",expand=True)
    def page(name, note, headings, widths, rows):
        pane = ttk.Frame(tabs,padding=10)
        tabs.add(pane,text=name)
        ttk.Label(pane,text=note,wraplength=930).pack(anchor="w",pady=6)
        frame,table = add_tree(pane,[(str(i),h,width,"w") for i,(h,width) in enumerate(zip(headings,widths))])
        frame.pack(fill="both",expand=True)
        for row in rows: table.insert("","end",values=row)
    page("Lig ve market kapsamı","MacSonuclari1 · Son 7 ölçüm günü. Maç sütunu o gün görülen karşılaşmaları, her seçim sütunu güncel maç öncesi fiyatı en az bir kez görülen maçları sayar.",
         ("Tarih","Lig","Maç",*PICKS),(95,175,55,55,55,55,55,55,55,55),coverage())
    page("Model performansı","Maç öncesinde kaydedilen tüm tek maç tahminleri. Her model için ortalama tahmin yüzdesi ve gerçekleşen isabet aynı sonuçlanmış örneklerde hesaplanır.",
         ("Program","Model","Kayıt","Sonuçlanan","Doğru","Açık sonuç","Ort. model","İsabet"),
         (100,210,70,85,70,85,95,80),daily_performance())
    page("Kupon performansı","Tüm kayıtlı İddaa kuponları. Tek seçimler ilk yayımlanan fiyatla bir kez sayılır. İsabet ve birim başına net getiri sonuçlanan, iade dışı kayıtlar üzerinden hesaplanır.",
         ("Tür","Seçim / Kupon","Model aralığı","Kayıt","Sonuç","İsabet","Bekliyor","İade","Ort. model","İsabet %","Getiri"),
         (80,235,90,50,50,50,65,45,80,65,70),performance(coupons.tickets()))


if __name__=="__main__":
    import macnet
    db.init_db()
    macnet.download("board")
    for row in coverage(): print(*row,sep=" | ")
