"""Persistent match evidence for the football desk."""
import json
import re
ARCHIVE_MARKETS = {
    "Maç Sonucu":{"1":"1","X":"X","2":"2"},
    "Karşılıklı Gol":{"Var":"kgv","Yok":"kgy"},
    "Altı/Üstü 2,5":{"Alt":"u2.5","Üst":"o2.5"},
    "İlk Yarı Sonucu":{"1":"i1","X":"iX","2":"i2"},
}

import db
from odds_filters import search_key


def connection():
    con = db.get_conn()
    for query in (
        """CREATE TABLE IF NOT EXISTS archive_games(event TEXT PRIMARY KEY, ts REAL, league TEXT,
            home TEXT, away TEXT, hs INTEGER, vs INTEGER, odds TEXT)""",
        "CREATE TABLE IF NOT EXISTS halftime_archive(event TEXT PRIMARY KEY,h INTEGER,a INTEGER)",
        "CREATE INDEX IF NOT EXISTS archive_time ON archive_games(ts)",
        """CREATE TABLE IF NOT EXISTS price_moves(event TEXT, market TEXT, side TEXT, ts REAL, price REAL,
            PRIMARY KEY(event,market,side,ts)) WITHOUT ROWID""",
        "CREATE TABLE IF NOT EXISTS settled_games(event TEXT PRIMARY KEY, state TEXT, hs INTEGER, vs INTEGER)",
        """CREATE TABLE IF NOT EXISTS alerts(event TEXT,market TEXT,side TEXT,direction TEXT,threshold REAL,
            caption TEXT,armed REAL,fired REAL,price REAL,PRIMARY KEY(event,market,side,direction,threshold))""",
        "CREATE TABLE IF NOT EXISTS presets(name TEXT PRIMARY KEY, rules TEXT)",
    ):
        con.execute(query)
    return con


def observe(rows, stamp, board):
    con = connection()
    with con:
        for event, r in rows.items():
            if board:
                for alert in con.execute("SELECT * FROM alerts WHERE event=? AND fired IS NULL AND armed<=?",(event,stamp)).fetchall():
                    quote=r["odds"].get(alert["market"],{}).get(alert["side"],[None,None])[1]
                    if quote and ((alert["direction"]=="≥" and quote>=alert["threshold"]) or
                                  (alert["direction"]=="≤" and quote<=alert["threshold"])):
                        con.execute("UPDATE alerts SET fired=?,price=? WHERE event=? AND market=? AND side=? AND direction=? AND threshold=? AND fired IS NULL",
                            (stamp,quote,event,alert["market"],alert["side"],alert["direction"],alert["threshold"]))
                old = { (x[0],x[1]):x[2] for x in con.execute(
                    """SELECT market,side,price,MAX(ts) FROM price_moves WHERE event=? GROUP BY market,side""",(event,))}
                changes = [(event,m,s,stamp,q[1]) for m,opts in r["odds"].items() for s,q in opts.items()
                           if q[1] and old.get((m,s)) != q[1]]
                con.executemany("INSERT OR IGNORE INTO price_moves VALUES(?,?,?,?,?)", changes)
            if r["state"] not in ("4","6"):
                continue
            h,a = r["hs"],r["vs"]
            if r["state"] == "4":
                try:
                    h,a = int(h),int(a)
                except (ValueError,TypeError):
                    continue
                from score_model import half
                ht=half(r.get("half"))
                if ht and ht[0]<=h and ht[1]<=a:
                    con.execute("INSERT OR REPLACE INTO halftime_archive VALUES(?,?,?)",("mac:"+event,*ht))
                prices = {key:q[1] for m,sides in ARCHIVE_MARKETS.items() for side,key in sides.items()
                          if (q:=r["odds"].get(m,{}).get(side))}
                con.execute("""INSERT INTO archive_games VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(event) DO UPDATE SET hs=excluded.hs,vs=excluded.vs,
                    odds=CASE WHEN excluded.odds='{}' THEN archive_games.odds ELSE excluded.odds END""",
                    ("mac:"+event,r["ts"],r["league"],r["home"],r["away"],h,a,json.dumps(prices)))
            con.execute("INSERT OR REPLACE INTO settled_games VALUES(?,?,?,?)",(event,r["state"],h,a))


def import_archive(records, now):
    games = []
    halves = []
    for event,g in records.items():
        if not all(g.get(k) for k in ("h","a","ts")) or g["ts"] >= now:
            continue
        if any(type(g.get(k)) != int or g[k]<0 for k in ("fh","fa")):
            continue
        odds = {}
        for side in (key for sides in ARCHIVE_MARKETS.values() for key in sides.values()):
            try:
                value = float(g["odds"][side][-1])
                if value>1:
                    odds[side] = value
            except (KeyError,ValueError,IndexError,TypeError):
                pass
        hh,ha=g.get("hh"),g.get("ha")
        if type(hh) is int and type(ha) is int and 0<=hh<=g["fh"] and 0<=ha<=g["fa"]:
            halves.append(("archive:"+event,hh,ha))
        games.append(("archive:"+event,g["ts"],g.get("lg",""),g["h"],g["a"],g["fh"],g["fa"],json.dumps(odds)))
    con = connection()
    with con:
        con.executemany("INSERT OR REPLACE INTO halftime_archive VALUES(?,?,?)",halves)
        con.executemany("INSERT OR REPLACE INTO archive_games VALUES(?,?,?,?,?,?,?,?)",games)


def evidence(row, side, tolerance, limit, same_league=False,market="Maç Sonucu"):
    similar,home,away = [],[],[]
    target = row["odds"].get(market,{}).get(side,[None,None])[1]
    code=ARCHIVE_MARKETS.get(market,{}).get(side)
    seen = set()
    for r in connection().execute("SELECT * FROM archive_games WHERE ts<? ORDER BY ts DESC,event",(row["ts"],)):
        key = (r["ts"],search_key(r["home"]),search_key(r["away"]))
        if key in seen or same_league and search_key(r["league"]) != search_key(row["league"]):
            continue
        seen.add(key)
        price = json.loads(r["odds"]).get(code)
        if len(home)<limit and key[1]==search_key(row["home"]):
            home.append(r)
        if len(away)<limit and key[2]==search_key(row["away"]):
            away.append(r)
        if price and target and abs(price-target)<=tolerance+1e-8:
            similar.append((r,price))
    return similar,home,away


def status(market,side,state,h,a):
    if state=="6":
        return "İade"
    if state!="4":
        return "Bekliyor"
    result = "1" if h>a else "2" if a>h else "X"
    if market=="Maç Sonucu":
        winner = result
    elif market=="Karşılıklı Gol":
        winner = "Var" if min(h,a)>0 else "Yok"
    elif re.fullmatch(r"Altı/Üstü \d+[,\.]5",market):
        line = float(market.split()[-1].replace(",","."))
        winner = "Üst" if h+a>line else "Alt"
    else:
        return "Değerlendirme dışı"
    return "İsabetli" if search_key(winner)==search_key(side) else "İsabetsiz"


def matches_rules(row, rules):
    for market,side,low,high in rules:
        price = row["odds"].get(market,{}).get(side,[None,None])[1]
        if price is None or low is not None and price<low or high is not None and price>high:
            return False
    return True


def replay(rules, target, start, end):
    """Evaluate stored last pre-match archive quotes within a kickoff window."""
    if not rules or any(s not in ARCHIVE_MARKETS.get(m,{}) for m,s,_,_ in rules):
        raise ValueError("Geçmiş test MS, KG, 2,5 Alt/Üst ve ilk yarı MS oran koşullarını destekler.")
    rows=[]
    seen=set()
    for r in connection().execute("SELECT * FROM archive_games WHERE event LIKE 'archive:%' AND ts>=? AND ts<? ORDER BY ts DESC",(start,end)):
        key=r["ts"],r["home"],r["away"]
        if key in seen:continue
        prices=json.loads(r["odds"])
        quotes={m:{s:[None,prices[k]] for s,k in opts.items() if k in prices} for m,opts in ARCHIVE_MARKETS.items()}
        if matches_rules({"odds":quotes},rules):
            seen.add(key)
            rows.append((r,status(target[0],target[1],"4",r["hs"],r["vs"])))
    return rows
