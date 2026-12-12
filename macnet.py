"""Read the same football lists used by the public bulletin and score pages."""
import json
import math
import time
from datetime import datetime

import requests

import db
import forecasts
import research
import match_center

URL = "https://f20cdn.macsonuclari1.net/iddaa26.asp"
LIVE = {"1", "2", "3", "7", "8", "9", "10", "11"}
STATES = {"0": "Başlamadı", "1": "1. yarı", "2": "Devre arası", "3": "2. yarı",
          "4": "Bitti", "5": "Durdu", "6": "İptal", "7": "Uzatma", "8": "Uzatma",
          "9": "Uzatma", "10": "120 dk", "11": "Penaltılar", "12": "Bitti",
          "13": "Ertelendi", "14": "Yarıda kaldı", "15": "Gecikme", "17": "Hükmen"}


def day_of(ts):
    return datetime.fromtimestamp(ts, forecasts.TR).date().isoformat()


def numeric(value):
    try:
        n = float(value)
    except (ValueError, TypeError):
        return None
    return n if math.isfinite(n) and n > 1 else None


def parse(payload):
    if payload.get("error") or not isinstance(payload.get("m"), list):
        raise ValueError("Kaynak maç listesi döndürmedi")
    league = payload["l"]
    markets = {v["mId"]: v["mn"] for v in payload.get("markets", [])}
    outcomes = {(v["mId"], v["id"]): v["n"] for v in payload.get("outcomes", [])}
    rows = {}
    for item in payload["m"]:
        if item.get("p") != 78 or not all(item.get(k) for k in ("h","a","id","t")):
            continue
        odds = {}
        lines = item.get("o")
        if not isinstance(lines, list):
            lines = item.get("hl") or []
        for line in lines:
            market, side = line["mId"], line["moId"]
            current = numeric(line.get("o"))
            label = outcomes.get((market, side))
            if not label and market == 1:
                label = {1:"0", 2:"1", 3:"2"}.get(side)
            if not label or not current:
                continue
            title = markets.get(market, "Maç Sonucu" if market == 1 else None)
            if title:
                odds.setdefault(title, {})["X" if label == "0" and market in (1,5) else label] = [
                    numeric(line.get("io")), current]
        state = item.get("u") or {}
        rows[str(item["id"])] = dict(ts=item["t"], home=item["h"], away=item["a"],
            league_id=str(item.get("l","")), league=league.get(str(item.get("l")),{}).get("n","–"), code=item.get("kod") or "",
            state=str(state.get("s","")), hs=state.get("evs"), vs=state.get("deps"),
            half=state.get("iy") or "", odds=odds)
    return rows


def read_page(session, mode, day=None):
    params = {"sports": "78", "order": "tarih"}
    if day:
        params["tarih"] = day
    if mode == "board":
        params["page"] = "iddaa-bulteni"
    response = session.get(URL, params=params, timeout=(4, 15))
    response.raise_for_status()
    data = response.json()
    if day and day_of(data["rd"]) != day:
        raise ValueError("Kaynağın tarihi istenen günle uyuşmuyor")
    rows = parse(data)
    observed = data.get("uut") or time.time()
    for r in rows.values():
        r["observed"] = observed
    data["football_count"] = len({str(r["id"]) for r in data["m"] if r.get("p")==78 and r.get("id")})
    research.observe(rows, observed, mode=="board")
    return data, rows


def settle(rows):
    con = forecasts.connection()
    with con:
        for ident, row in rows.items():
            if row["state"] != "4":
                continue
            try:
                result = forecasts.outcome(int(row["hs"]), int(row["vs"]))
            except (TypeError, ValueError):
                continue
            if result:
                con.execute("""UPDATE daily_forecasts SET result=? WHERE product='İddaa'
                    AND event=? AND result IS NULL AND kickoff<?""",
                    (result, "mac:"+ident, time.time()))


def download(mode):
    today = datetime.now(forecasts.TR).date().isoformat()
    with requests.Session() as session:
        data, rows = read_page(session, mode, today)
        counts = {today:data['football_count']}
        failed = []
        if mode == "board":
            days = sorted({day_of(ts) for ts in data.get("d", []) if day_of(ts) > today})
            for day in days:
                try:
                    page, extra = read_page(session, mode, day)
                    counts[day] = page['football_count']
                    rows.update(extra)
                except (requests.RequestException, ValueError, KeyError):
                    failed.append(day)
            if failed:
                old = cached(mode)
                for k, r in old["rows"].items():
                    if day_of(r["ts"]) in failed:
                        rows.setdefault(k, r)
        else:
            settle(rows)
            match_center.record(rows)
    if mode=="board":
        old=cached(mode)
        watched=json.loads(db.get_meta("watched_matches","[]"))
        favs=match_center.favourites()
        for ident,prior in old["rows"].items():
            if ident not in watched and not match_center.matches(prior,favs):continue
            if ident not in rows and prior and day_of(prior["ts"])==today:
                rows[ident]={**prior,"retained":True}
    snapshot = {"rows":rows, "received":time.time(), "source_time":data.get("uut"), "partial":failed, "counts":counts}
    if mode == "board":
        import pilot
        pilot.observe(rows, snapshot["received"], today)
    db.set_meta("macnet_"+mode, json.dumps(snapshot, ensure_ascii=False))
    return snapshot


def cached(mode):
    return json.loads(db.get_meta("macnet_"+mode, '{"rows":{},"received":0}'))



def settle_pending():
    """Check outstanding match days even when the score view is closed."""
    con = forecasts.connection()
    days = [r[0] for r in con.execute(
        "SELECT DISTINCT date(kickoff,'unixepoch','+3 hours') AS day FROM daily_forecasts "
        "WHERE event LIKE 'mac:%' AND result IS NULL AND kickoff < ? ORDER BY day DESC",
        (time.time()-7200,))]
    notes = con.execute("SELECT 1 FROM sqlite_master WHERE name='odds_notes'").fetchone()
    if notes:
        import odds_journal
        odds_journal.connection()
        days = sorted(set(days) | {r[0] for r in research.connection().execute(
            """SELECT DISTINCT date(COALESCE(kickoff,saved),'unixepoch','+3 hours') FROM odds_notes n
            LEFT JOIN settled_games g ON g.event=n.event WHERE g.event IS NULL""")},reverse=True)
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='coupons'").fetchone():
        import coupons
        risk_days={day_of(leg["kickoff"]) for ticket in coupons.tickets() if ticket["risky"]
                   for leg in ticket["legs"] if leg["status"]=="Bekliyor" and leg["kickoff"]<time.time()-7200}
        days=sorted(set(days)|risk_days,reverse=True)
    import winners
    winners.connection()
    pending=set(days)
    for table in ("high_candidates","special_forecasts"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone():continue
        pending.update(day_of(r[0]) for r in con.execute(f"""
            SELECT DISTINCT p.kickoff FROM {table} p
            LEFT JOIN settled_games g ON g.event=p.event
            LEFT JOIN halftime_archive h ON h.event='mac:'||p.event
            WHERE p.kickoff<? AND (g.event IS NULL OR (g.state='4' AND h.h IS NULL))""",
            (time.time()-7200,)))
    days=sorted(pending,reverse=True)
    if not days:
        return
    with requests.Session() as session:
        data, rows = read_page(session, "scores")
        settle(rows)
        available = {day_of(t) for t in data.get("d", [])}
        for day in days:
            if day in available and day != day_of(data["rd"]):
                _, rows = read_page(session, "scores", day)
                settle(rows)
