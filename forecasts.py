"""Published fixture snapshots, pre-kickoff forecasts and settled daily reports."""
import heapq
import json
import math
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import requests

import db

PAGES = "https://batuhanlgn.github.io/iddaa-lab/"
ARCHIVE = "https://raw.githubusercontent.com/Okira59/gol/main/data/iddaa.json"
TOTO = "https://sportotov2.iddaa.com/SporToto"
OUTCOMES = ("1", "X", "2")
TR = timezone(timedelta(hours=3))
FLIGHT = re.compile(r'self\.__next_f\.push\((\[1,"(?:\\.|[^"\\])*"\])\)')
SCHEMA = """CREATE TABLE IF NOT EXISTS daily_forecasts (
    product TEXT NOT NULL, event TEXT NOT NULL, kickoff REAL NOT NULL, saved REAL NOT NULL,
    home TEXT NOT NULL, away TEXT NOT NULL, pick TEXT NOT NULL, probability REAL NOT NULL,
    model TEXT NOT NULL, explanation TEXT NOT NULL, result TEXT, cycle TEXT,
    PRIMARY KEY(product,event), CHECK(saved < kickoff)
)"""


def connection():
    con = db.get_conn()
    con.execute(SCHEMA)
    return con


def stamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def published(page, marker):
    response = requests.get(PAGES + page, timeout=(5, 20))
    response.raise_for_status()
    chunks = "".join(json.loads(item)[1] for item in FLIGHT.findall(response.text))
    return json.JSONDecoder().raw_decode(chunks[chunks.index(marker):])[0]


def expanded_board():
    payload = published("", '{"items":')
    rows, models = {}, {}
    for item in payload["items"]:
        m = item["match"]
        if m["state"] != "pre":
            continue
        book = item.get("iddaa") or {}
        event = str(book["event_id"]) if book.get("event_id") else "fx:" + str(m["id"])
        odds = book.get("ms_odds") or {}
        rows[event] = [stamp(m["date_utc"]), m["league_name"], m["home"]["name"],
                       m["away"]["name"], prices(odds)]
        if book and item.get("ms") and item.get("created_at"):
            models[event] = [item["ms"], item.get("model_version", "İddaa Lab"), item["created_at"]]
    for m in payload["market_only"]:
        event = str(m["event_id"])
        rows.setdefault(event, [stamp(m["kickoff_utc"]), m["competition"], m["home"],
                                m["away"], prices(m.get("ms_odds") or {})])
    return rows, models, payload["generated_at"]


def prices(mapping):
    result = {}
    for k in OUTCOMES:
        try:
            v = float(mapping["0" if k == "X" else k])
        except (TypeError, ValueError, KeyError):
            continue
        if math.isfinite(v) and v > 1:
            result[k] = v
    return result


def vector(odds):
    if not all(k in odds and odds[k] > 1 for k in OUTCOMES):
        return None
    raw = [1 / odds[k] for k in OUTCOMES]
    total = sum(raw)
    return tuple(p / total for p in raw)


def outcome(home, away):
    if type(home) is not int or type(away) is not int or min(home, away) < 0:
        return None
    return "1" if home > away else "2" if away > home else "X"


def nearest(features, examples):
    if len(examples) < 60:
        return None
    neighbors = heapq.nsmallest(60, examples, key=lambda pair:
        sum((a - b) ** 2 for a, b in zip(pair[0], features)))
    counts = Counter(result for _, result, *_ in neighbors)
    probs = [(counts[k] + 1) / 63 for k in OUTCOMES]
    idx = max(range(3), key=lambda i: (probs[i], features[i]))
    return (OUTCOMES[idx], probs[idx], "k-NN 60 v1",
        f"En yakın 60 geçmiş maçta 1 / X / 2 dağılımı "
        f"{counts['1']} / {counts['X']} / {counts['2']}.", [pair[2] for pair in neighbors if len(pair)>2])


def model_pick(values, version, description):
    try:
        probs = [float(values[k]) for k in ("1", "0", "2")]
    except (TypeError, KeyError, ValueError):
        return None
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in probs) or abs(sum(probs)-1) > .02:
        return None
    i = probs.index(max(probs))
    return OUTCOMES[i], probs[i], version, description


def save_pick(con, product, event, row, forecast, cycle=None):
    now = time.time()
    if forecast is None or row[0] <= now:
        return
    pick, prob, model, explanation = forecast[:4]
    inserted = con.execute("""INSERT OR IGNORE INTO daily_forecasts
        (product,event,kickoff,saved,home,away,pick,probability,model,explanation,cycle)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (product, event, row[0], now, row[2], row[3], pick, prob, model, explanation, cycle))
    if inserted.rowcount and len(forecast)>4 and forecast[4]:
        con.execute("CREATE TABLE IF NOT EXISTS model_examples(product TEXT,event TEXT,examples TEXT,PRIMARY KEY(product,event))")
        con.execute("INSERT INTO model_examples VALUES(?,?,?)",(product,event,json.dumps(forecast[4],ensure_ascii=False)))



def update():
    con = connection()
    issues = []
    now = time.time()
    examples, results = [], {}
    board = json.loads(db.get_meta("football_bulletin_v1", "{}")).get("rows", {})
    for ident, r in json.loads(db.get_meta("macnet_board", "{}")).get("rows", {}).items():
        if r["state"] == "0" and r["ts"] > now:
            ms = {k: quote[1] for k, quote in r["odds"].get("Maç Sonucu", {}).items()}
            board["mac:" + ident] = [r["ts"], r["league"], r["home"], r["away"], ms]
    models = {}
    try:
        more, models, generated = expanded_board()
        db.set_meta("expanded_board_v1", json.dumps([generated, more]))
        for k, row in more.items():
            board.setdefault(k, row)
    except (requests.RequestException, KeyError, TypeError, ValueError):
        issues.append("Geniş fikstür alınamadı")
    try:
        response = requests.get(ARCHIVE, timeout=(5, 25))
        response.raise_for_status()
        import research
        records = response.json()
        research.import_archive(records, now)
        for k, g in records.items():
            ts = g.get("ts", 0)
            result = outcome(g.get("fh"), g.get("fa"))
            if result and ts < now:
                results[k] = result
            try:
                odds = {side: float(g["odds"][side][-1]) for side in OUTCOMES}
            except (IndexError, KeyError, TypeError, ValueError):
                continue
            features = vector(odds)
            if features and result and ts + 4 * 3600 < now:
                examples.append((features, result, [ts,g.get("lg",""),g["h"],g["a"],odds,g["fh"],g["fa"]]))
            elif features and not result and ts > now:
                board.setdefault(k, [ts, g["lg"], g["h"], g["a"], odds])
    except (requests.RequestException, KeyError, TypeError, ValueError):
        issues.append("Sonuç arşivi alınamadı")

    with con:
        for event, result in results.items():
            con.execute("UPDATE daily_forecasts SET result=? WHERE product='İddaa' AND event=? AND result IS NULL",
                        (result, event))
        known = {r[0] for r in con.execute("SELECT event FROM daily_forecasts WHERE product='İddaa'")}
        for event, row in board.items():
            if event in known or event.startswith("fx:") or row[0] <= time.time():
                continue
            item = models.get(event)
            forecast = None
            if item and stamp(item[2]) < min(time.time(), row[0]):
                forecast = model_pick(item[0], item[1], "İddaa Lab maç sonucu model dağılımı.")
            if not forecast:
                features = vector(row[4])
                if features:
                    forecast = nearest(features, examples)
            save_pick(con, "İddaa", event, row, forecast)
    try:
        slots = published("spor-toto/", '{"slots":')
        coupon = slots["slots"][0]["coupon"]
        cycle = str(coupon["cycle_no"])
        events = coupon["events"]
        if len(events) != 15 or {e["event_no"] for e in events} != set(range(1, 16)):
            raise ValueError("Eksik program")
        with con:
            for e in events:
                event = f"{cycle}/{e['event_no']:02d}"
                row = [stamp(e["kickoff_utc"]), e["competition"], e["home"], e["away"], {}]
                forecast = model_pick(e.get("model"), "İddaa Lab · Spor Toto",
                                      f"{cycle}. program · {e['event_no']}. maç · maç sonucu modeli.")
                if not forecast:
                    features = vector(prices(e.get("odds") or {}))
                    if features:
                        forecast = nearest(features, examples)
                save_pick(con, "Spor Toto", event, row, forecast, cycle)
                settle_toto(con, event, e.get("winner"))
    except (requests.RequestException, ValueError, TypeError, KeyError, IndexError):
        issues.append("Spor Toto programı alınamadı")
    cycles = list(con.execute("""SELECT DISTINCT cycle FROM daily_forecasts WHERE
        product='Spor Toto' AND result IS NULL AND kickoff < ?""", (now-7200,)))
    for r in cycles:
        try:
            response = requests.get(TOTO + "/result", params={"gameCycleNo": r[0]}, timeout=(4, 10))
            response.raise_for_status()
            data = response.json().get("data") or {}
            if str(data.get("gameCycleNo")) != r[0]:
                continue
            with con:
                for e in data.get("events", []):
                    settle_toto(con, f"{r[0]}/{int(e['eventNo']):02d}", e.get("winner"))
        except (requests.RequestException, TypeError, ValueError, KeyError):
            issues.append("Spor Toto kesin sonuçları bekleniyor")
            break
    return " · ".join(issues)


def settle_toto(con, event, winner):
    result = {"0": "X", "1": "1", "2": "2"}.get(str(winner))
    if result:
        con.execute("""UPDATE daily_forecasts SET result=? WHERE product='Spor Toto'
            AND event=? AND kickoff<? AND result IS NULL""", (result, event, time.time()))


def report(day):
    start = datetime.fromisoformat(day).replace(tzinfo=TR)
    return connection().execute("""SELECT * FROM daily_forecasts WHERE kickoff>=?
        AND kickoff<? ORDER BY kickoff,product,event""",
        (start.timestamp(), (start+timedelta(days=1)).timestamp())).fetchall()


def run_publication():
    from html import escape
    from pathlib import Path
    from tempfile import NamedTemporaryFile
    import os

    notice = update()
    import macnet
    try:
        macnet.settle_pending()
    except (requests.RequestException, KeyError, TypeError, ValueError):
        notice = " · ".join(filter(None, (notice, "MacSonuclari1 sonuçları bekleniyor")))
    import coupons
    coupons.build()
    slips=coupons.tickets()
    folder = Path(db.DATA_DIR) / "raporlar"
    folder.mkdir(exist_ok=True)
    days = {r[0] for r in connection().execute(
        "SELECT DISTINCT date(kickoff,'unixepoch','+3 hours') FROM daily_forecasts")}
    days.add(datetime.now(TR).date().isoformat())
    for day in sorted(days):
        rows = report(day)
        settled = [r for r in rows if r["result"]]
        hits = sum(r["result"] == r["pick"] for r in settled)
        rate = f"%{hits * 100 / len(settled):.1f}" if settled else "Sonuç bekleniyor"
        parts = [f'<!doctype html><html lang="tr"><meta charset="utf-8"><title>Oddscope · {day}</title>',
                 '<style>body{font:16px system-ui;margin:4vw;background:#10141c;color:#eef3fa}'
                 'table{border-collapse:collapse}th,td{text-align:left;border-bottom:1px solid #465267;padding:.5rem}</style>',
                 f'<h1>Maç analizleri · {day}</h1><p>Maç günü TSİ · {len(rows)} tahmin · '
                 f'{len(settled)} kesin sonuç · {hits} isabet · {rate}</p>',
                 '<table><tr><th>Program</th><th>Maç</th><th>Tahmin</th><th>Olasılık</th><th>Sonuç</th><th>Model</th><th>Gerekçe</th></tr>']
        for r in rows:
            values = (r["product"], r["home"]+" – "+r["away"], r["pick"],
                      f'{r["probability"]:.1%}',r["result"] or "Bekliyor",r["model"],r["explanation"])
            parts.append("<tr>" + "".join("<td>"+escape(str(v))+"</td>" for v in values) + "</tr>")
        parts.append("</table><h2>Model ve program sonuçları</h2><table><tr><th>Program / Model</th><th>İsabet / Sonuçlanan</th><th>Bekleyen</th></tr>")
        for product, model in sorted({(r["product"],r["model"]) for r in rows}):
            subset=[r for r in rows if (r["product"],r["model"])==(product,model)]
            done=[r for r in subset if r["result"]]
            correct=sum(r["result"]==r["pick"] for r in done)
            parts.append(f"<tr><td>{escape(product)} · {escape(model)}</td><td>{correct}/{len(done)}</td><td>{len(subset)-len(done)}</td></tr>")
        for cycle in sorted({r["cycle"] for r in rows if r["product"]=="Spor Toto" and r["cycle"]}):
            totals=connection().execute("""SELECT COUNT(*),COUNT(result),SUM(CASE WHEN pick=result THEN 1 ELSE 0 END)
                FROM daily_forecasts WHERE product='Spor Toto' AND cycle=?""",(cycle,)).fetchone()
            parts.append(f"<tr><td>{escape(cycle)}. hafta · Spor Toto</td><td>{totals[2]}/{totals[1]}</td><td>{totals[0]-totals[1]}</td></tr>")
        parts.append("</table><h2>Günün kuponları</h2><table><tr><th>Kupon</th><th>Sonuç</th><th>Seçimler</th></tr>")
        for slip in slips:
            if slip["day"]==day:
                selections=" · ".join(f"{r['home']} – {r['away']} ({r['pick']}, {r['status']})" for r in slip["legs"])
                parts.append(f"<tr><td>{escape(slip['title'])}</td><td>{escape(slip['status'])}</td><td>{escape(selections)}</td></tr>")
        with NamedTemporaryFile(dir=folder, mode="w", encoding="utf-8", delete=False) as out:
            out.write("".join(parts) + "</table></html>")
        os.replace(out.name, folder / (day + ".html"))
    return notice


if __name__ == "__main__":
    db.init_db()
    print(run_publication() or "Raporlar güncellendi.")

