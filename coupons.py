"""Freeze daily model selections before kickoff and score the original selections."""
import itertools
import json
import math
import time
from datetime import datetime

import forecasts
import macnet
import score_model
import research


def connection():
    con = forecasts.connection()
    con.execute("""CREATE TABLE IF NOT EXISTS coupons(
        code TEXT PRIMARY KEY, day TEXT NOT NULL, title TEXT NOT NULL, product TEXT NOT NULL,
        created REAL NOT NULL, legs TEXT NOT NULL)""")
    con.execute("CREATE TABLE IF NOT EXISTS coupon_follows(code TEXT PRIMARY KEY)")
    return con


RISK_TYPES = (
    ("skor", "Skor ikilisi", "Maç Skoru", "Maç Skoru"),
    ("iyms", "İY/MS ikilisi", "İlk Yarı/Maç Sonucu", "İlk Yarı/Maç Sonucu"),
    ("karma", "Skor + İY/MS", "Maç Skoru", "İlk Yarı/Maç Sonucu"),
)


EXTREME_TYPES=(
    ("goller","4+ / 5+ / 6+ gol",("4+","5+","6+")),
    ("donus","İY/MS ters sonuç",("1/2","2/1")),
    ("beraberlik","İY/MS beraberliğe dönüş",("1/X","2/X")),
    ("karma","Gol ve İY/MS dönüşü",("gol","dönüş")),
)


def extreme_options(row, distributions):
    scores=distributions.get("Maç Skoru",[])
    for minimum in (4,5,6):
        if not scores:continue
        hits=sum(n for side,_,_,n,_ in scores if sum(map(int,side.split(":")))>=minimum)
        sample=scores[0][4]
        market=f"Altı/Üstü {minimum-1},5"
        quotes=row["odds"].get(market,{}).get("Üst")
        if minimum == 6:
            band = row["odds"].get("Toplam Gol", {}).get("6+ gol")
            if band and (not quotes or band[1] > quotes[1]):
                quotes = band
        if quotes and sample:
            yield f"{minimum}+", "gol", "Toplam gol", hits/sample, quotes, hits, sample
    market="İlk Yarı/Maç Sonucu"
    for side,prob,_,hits,sample in distributions.get(market,[]):
        if side not in ("1/2","2/1","1/X","2/X"):continue
        prices=row["odds"].get(market,{})
        quotes=prices.get(side.replace("X","0")) or prices.get(side)
        if quotes:yield side,"dönüş",market,prob,quotes,hits,sample


def risk_proposals(board, day, now, existing):
    missing=[kind for kind in RISK_TYPES if day+"/risk/"+kind[0] not in existing]
    extra=[kind for kind in EXTREME_TYPES if day+"/risk/ek/"+kind[0] not in existing]
    if not missing and not extra:return []
    groups={key:[] for _,_,keys in extra for key in keys}
    pools={market:[] for _,_,a,b in missing for market in (a,b)}
    for event,row in board["rows"].items():
        observed=row.get("observed") or board.get("source_time") or board["received"]
        if row["state"]!="0" or row["ts"]<=now or macnet.day_of(row["ts"])!=day or not 0<=now-observed<=3600:
            continue
        if not extra and not any(m in row["odds"] for m in pools):continue
        distributions=score_model.predict(row,now)
        if extra:
            best={}
            for pick,family,market,prob,quotes,hits,sample in extreme_options(row,distributions):
                opening,price=quotes
                if not price or not math.isfinite(price) or price<=1 or hits<3 or sample<30:continue
                # Wilson lower bound discounts small observed counts before comparing prices.
                z=1.96
                lower=(prob+z*z/(2*sample)-z*math.sqrt(prob*(1-prob)/sample+z*z/(4*sample**2)))/(1+z*z/sample)
                rank=lower*price
                leg=dict(event="mac:"+event,market=market,pick=pick,probability=prob,price=price,
                    opening=opening,implied=1/price,hits=hits,sample=sample,home=row["home"],away=row["away"],
                    kickoff=row["ts"],observed=observed,model="Benzer maçlar")
                for key in (pick,family):
                    if key in groups and (key not in best or rank>best[key][0]):best[key]=(rank,leg)
            for key,item in best.items():groups[key].append(item)
        for market,options in distributions.items():
            if market not in pools:continue
            for pick,prob,price,hits,sample in options:
                if not price or not math.isfinite(price) or price<3 or prob<=0:continue
                pools[market].append(dict(event="mac:"+event,market=market,pick=pick,probability=prob,
                    price=price,hits=hits,sample=sample,home=row["home"],away=row["away"],kickoff=row["ts"],
                    observed=observed,model="Benzer maçlar"))
                break
    for pool in pools.values():
        pool.sort(key=lambda leg:(-leg["probability"],leg["kickoff"],leg["event"]))
    proposals=[]
    for key,title,a,b in missing:
        # With one candidate per match and market, two leaders on each side suffice.
        pairs=[(x,y) for x in pools[a][:2] for y in pools[b][:2] if x["event"]!=y["event"]]
        if pairs:
            legs=max(pairs,key=lambda pair:pair[0]["probability"]*pair[1]["probability"])
            proposals.append((day+"/risk/"+key,day,"Yüksek risk · "+title,"İddaa",legs))
    for key,title,keys in extra:
        # At most n-1 higher-ranked fixtures can be occupied by the other legs.
        leaders=[sorted(groups[k],key=lambda x:(-x[0],x[1]["event"]))[:len(keys)] for k in keys]
        pairs=(combo for combo in itertools.product(*leaders) if len({leg["event"] for _,leg in combo})==len(keys))
        chosen=max(pairs,key=lambda combo:math.prod(rank for rank,_ in combo),default=None)
        if chosen:
            proposals.append((day+"/risk/ek/"+key,day,"Çok yüksek risk · "+title.replace("/X","/0"),"İddaa",
                              [leg for _,leg in chosen]))
    return proposals


def follow(code, enabled):
    con=connection()
    with con:
        if enabled:
            con.execute("INSERT OR IGNORE INTO coupon_follows SELECT code FROM coupons WHERE code=?",(code,))
        else:
            con.execute("DELETE FROM coupon_follows WHERE code=?",(code,))


def build(now=None):
    clock = time.time if now is None else lambda: now
    now = clock()
    day = macnet.day_of(now)
    con = connection()
    board = macnet.cached("board")
    proposals = []
    candidates = []
    for row in con.execute("""SELECT * FROM daily_forecasts WHERE product='İddaa'
            AND event LIKE 'mac:%' AND kickoff>? AND saved<=? AND result IS NULL
            ORDER BY probability DESC,kickoff,event""", (now, now)):
        if macnet.day_of(row["kickoff"]) != day:
            continue
        game = board["rows"].get(row["event"][4:])
        if not game or game["state"] != "0" or game["ts"] != row["kickoff"]:
            continue
        observed = game.get("observed") or board.get("source_time") or board["received"]
        if not 0 <= now - observed <= 3600:
            continue
        quote = game["odds"].get("Maç Sonucu", {}).get(row["pick"], [None,None])[1]
        if quote and math.isfinite(quote) and quote > 1:
            candidates.append(dict(row, price=quote, observed=observed))
    existing={r["code"]:json.loads(r["legs"]) for r in con.execute("SELECT code,legs FROM coupons WHERE day=? AND product='İddaa'",(day,))}
    used={r["event"] for code,legs in existing.items() if "/risk/" not in code for r in legs}
    for size,title in ((2,"Günün ikilisi"),(3,"Günün üçlüsü")):
        if f"{day}/{size}" in existing:continue
        legs=[r for r in candidates if r["event"] not in used][:size]
        if len(legs)==size:
            used.update(r["event"] for r in legs)
            proposals.append((f"{day}/{size}",day,title,"İddaa",legs))
    proposals.extend(risk_proposals(board,day,now,existing))
    cycles = con.execute("""SELECT cycle FROM daily_forecasts WHERE product='Spor Toto'
        GROUP BY cycle HAVING COUNT(*)=15 AND MIN(kickoff)>? AND MAX(saved)<=? AND COUNT(result)=0""",(now,now)).fetchall()
    for cycle, in cycles:
        legs = [dict(r) for r in con.execute("SELECT * FROM daily_forecasts WHERE product='Spor Toto' AND cycle=? ORDER BY event",(cycle,))]
        proposals.append(("toto/"+cycle,day,cycle+". hafta · Spor Toto","Spor Toto",legs))
    with con:
        for code,day,title,product,legs in proposals:
            saved = clock()
            if any(r["kickoff"]<=saved for r in legs):
                continue
            con.execute("INSERT OR IGNORE INTO coupons VALUES(?,?,?,?,?,?)",
                (code,day,title,product,saved,json.dumps(legs,ensure_ascii=False)))


def tickets():
    con = connection()
    results = {(r["product"],r["event"]):r["result"] for r in con.execute(
        "SELECT product,event,result FROM daily_forecasts WHERE result IS NOT NULL")}
    voids = set()
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='settled_games'").fetchone():
        voids = {"mac:"+r[0] for r in con.execute("SELECT event FROM settled_games WHERE state='6'")}
    followed={r[0] for r in con.execute("SELECT code FROM coupon_follows")}
    research.connection()
    special_results={r[0]:(r[1],r[2],r[3],r[4]) for r in con.execute("""
        SELECT 'mac:'||s.event,s.hs,s.vs,h.h,h.a FROM settled_games s
        LEFT JOIN halftime_archive h ON h.event='mac:'||s.event WHERE s.state='4'""")}
    out=[]
    for ticket in con.execute("SELECT * FROM coupons ORDER BY created DESC,title"):
        legs=json.loads(ticket["legs"])
        for r in legs:
            actual=results.get((ticket["product"],r["event"]))
            goal_hit = None
            if "market" in r:
                h,a,hh,ha=special_results.get(r["event"],(None,)*4)
                actual=None
                if h is not None and a is not None:
                    if r["market"]=="Maç Skoru":
                        actual=f"{h}:{a}"
                    elif r["market"]=="Toplam gol":
                        actual = f"{h+a} gol"
                        goal_hit = h+a >= int(r["pick"][:-1])
                    elif hh is not None and ha is not None:
                        actual=forecasts.outcome(hh,ha)+"/"+forecasts.outcome(h,a)
            hit_pick = actual == r["pick"] if goal_hit is None else goal_hit
            r["actual"]=actual
            r["status"]=("İade" if ticket["product"]=="İddaa" and r["event"] in voids else
                         "Bekliyor" if actual is None else "İsabet" if hit_pick else "Kaçtı")
        counts=[r["status"] for r in legs]
        hit=counts.count("İsabet")
        pending=counts.count("Bekliyor")
        if ticket["product"]=="Spor Toto" and pending:
            status="Bekliyor"
        elif "Kaçtı" in counts:
            status="Tutmadı"
        elif pending:
            status="Bekliyor"
        else:
            status="Tuttu" if hit else "İade"
        out.append(dict(ticket,legs=legs,status=status,hit=hit,pending=pending,risky="/risk/" in ticket["code"],followed=ticket["code"] in followed))
    return out

