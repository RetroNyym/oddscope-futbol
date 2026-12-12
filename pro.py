"""Local Oddscope Pro dashboard. Only serves in-process football data."""
import json
import logging
import os
import secrets
import sqlite3
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import coupons
import db
import forecasts
import high_odds
import macnet
import odds_radar
import pilot
import pro_models
import pro_live
import research

ROOT=Path(__file__).parent
TOKEN=secrets.token_urlsafe(32)
server=None
lock=threading.Lock()
cache={}
status={}
last_seen=time.monotonic()


def stamp(ts):
    return datetime.fromtimestamp(ts,forecasts.TR).strftime("%d.%m %H:%M") if ts else "—"


def snapshot():
    board=macnet.cached("board")
    scores=macnet.cached("scores")
    events=dict(board["rows"])
    for key,row in scores["rows"].items():
        if row["state"]=="0" and key in events:
            continue
        if key not in events or row.get("observed",0)>=events[key].get("observed",0):
            events[key]=row
    rows=[]
    for key,row in events.items():
        if row.get("retained"):continue
        ms=row["odds"].get("Maç Sonucu",{})
        rows.append(dict(id=key,home=row["home"],away=row["away"],league=row["league"],day=macnet.day_of(row["ts"]),
            time=stamp(row["ts"]),ts=row["ts"],live=row["state"] in macnet.LIVE,state=macnet.STATES.get(row["state"],"—"),
            score=" – ".join(str(row.get(k)) if row.get(k) is not None else "–" for k in ("hs","vs")),
            half=row.get("half"),prices=[ms.get(k,[None,None]) for k in forecasts.OUTCOMES]))
    return dict(rows=sorted(rows,key=lambda r:r["ts"]),today=macnet.day_of(time.time()),
                board=stamp(board["received"]),scores=stamp(scores["received"]),status=status.copy())


def detail(key):
    board=macnet.cached("board")["rows"].get(key)
    score=macnet.cached("scores")["rows"].get(key)
    game=board or score
    if score and score["state"]!="0" and score.get("observed",0)>=game.get("observed",0):
        game=score
    if not game:raise ValueError("Maç artık bültende yok.")
    con=research.connection()
    moves=[list(r) for r in con.execute("SELECT market,side,ts,price FROM price_moves WHERE event=? ORDER BY ts",(key,))]
    timeline=[[stamp(r[0]),r[1],r[2]] for r in con.execute("SELECT observed,title,detail FROM match_changes WHERE event=? ORDER BY observed DESC",(key,))] if con.execute("SELECT 1 FROM sqlite_master WHERE name='match_changes'").fetchone() else []
    prior=[list(r) for r in con.execute("""SELECT datetime(ts,'unixepoch','+3 hours'),home,away,hs,vs
        FROM archive_games WHERE (home=? OR away=? OR home=? OR away=?) AND ts<? ORDER BY ts DESC LIMIT 20""",
        (game["home"],game["home"],game["away"],game["away"],min(game["ts"],time.time())-21600))]
    return dict(odds=game["odds"],moves=moves,events=timeline,prior=prior,analysis=pro_models.explain(game),
                observed=stamp(game.get("observed")),kickoff=game["ts"])


def reports():
    con=forecasts.connection()
    records=con.execute("""SELECT f.kickoff,f.product,f.model,f.home,f.away,f.pick,f.probability,f.result,g.league
        FROM daily_forecasts f LEFT JOIN archive_games g ON g.event=f.event ORDER BY f.kickoff DESC""")
    return dict(records=[[macnet.day_of(r[0]),*r[1:]] for r in records],coupons=list(pilot.performance(coupons.tickets())),
                coverage=pilot.coverage())


def backup():
    folder=Path(db.DATA_DIR)/"yedekler"
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/("oddscope-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".db")
    dest=sqlite3.connect(target)
    try:
        db.get_conn().backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise ValueError("Yedek doğrulanamadı.")
    finally:
        dest.close()
    return target


def restore(name):
    path=Path(name).resolve()
    if path.parent!=(Path(db.DATA_DIR)/"yedekler").resolve() or not path.is_file() or path.suffix!=".db":
        raise ValueError("Oddscope yedeği seçin.")
    source=sqlite3.connect(path)
    try:
        if source.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise ValueError("Yedek bozuk.")
        source.execute("SELECT key,value FROM meta LIMIT 1")
        backup()
        source.backup(db.get_conn())
    finally:
        source.close()


def query(route,args):
    if route=="espn":return pro_live.load(args["league"][0],args.get("event",[""])[0])
    if route=="board":
        if __name__!="__main__":
            start_refresh(False)
        return snapshot()
    if route=="game":return detail(args["id"][0])
    if route=="reports":return reports()
    if route=="tickets":return coupons.tickets()
    if route=="test":
        end=datetime.strptime(args["day"][0],"%Y-%m-%d").replace(tzinfo=forecasts.TR)+timedelta(days=1)
        return pro_models.backtest(min(end.timestamp(),time.time()))
    if route=="high":
        board=macnet.cached("board")
        version=(board["received"],int(time.time()/60))
        if cache.get("version")!=version:
            rows=high_odds.candidates(board,time.time())
            cache.update(version=version,rows=rows)
        return cache["rows"]
    if route=="books":
        data=json.loads(db.get_meta("radar_"+odds_radar.LIVE,'{"rows":[]}'))
        return dict(rows=data["rows"],observed=stamp(data.get("received")))
    if route=="backup":
        with lock:
            if time.time()<due.get("backup",0):raise ValueError("Son yedek çok yeni.")
            due["backup"]=time.time()+60
            return {"file":str(backup())}
    if route=="refresh":
        start_refresh()
        return {"ok":True}
    raise ValueError("Geçersiz istek")


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def do_GET(self):
        global last_seen
        if self.headers.get("Host")!=self.server.server_address[0]+":"+str(self.server.server_port):
            return self.send_error(403)
        url=urlsplit(self.path)
        if url.path=="/":
            content=(ROOT/"pro.html").read_bytes()
            mime="text/html"
        elif url.path=="/stadium.png":
            content=(ROOT/"stadium.png").read_bytes()
            mime="image/png"
        elif secrets.compare_digest(self.headers.get("X-Oddscope",""),TOKEN):
            last_seen=time.monotonic()
            try:
                result=query(url.path.lstrip("/"),parse_qs(url.query))
                content=json.dumps(result,ensure_ascii=False,allow_nan=False).encode()
            except Exception:
                logging.exception("Pro sorgusu %s",url.path)
                return self.send_error(503)
            mime="application/json"
        else:return self.send_error(403)
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Length",str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def refresh(mode):
    db.get_conn().execute("PRAGMA busy_timeout=45000")
    try:
        if mode=="books":odds_radar.fetch(odds_radar.LIVE)
        elif mode=="reports":
            status[mode]=forecasts.run_publication() or "Güncel"
            return
        else:macnet.download(mode)
        status[mode]="Güncel"
    except sqlite3.OperationalError:
        logging.exception("Veritabanı meşgul %s",mode)
        due[mode]=time.time()+15
        status[mode]="Yeniden denenecek"
    except Exception:
        logging.exception("Kaynak %s",mode)
        status[mode]="Erişilemedi · son kayıt"


due={}
def start_refresh(force=True):
    with lock:
        for mode,delay in (("board",300),("scores",60),("books",60),("reports",3600)):
            if __name__!="__main__" and mode=="reports":continue
            if status.get(mode)=="Yükleniyor" or (not force and time.time()<due.get(mode,0)):continue
            due[mode]=time.time()+delay
            status[mode]="Yükleniyor"
            if mode=="reports" and status.get("board")=="Yükleniyor":
                status[mode]="Bülten bekleniyor"
                due[mode]=time.time()+10
                continue
            threading.Thread(target=refresh,args=(mode,),daemon=True).start()


def launch():
    global server
    if server is None:
        db.init_db()
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}/#{TOKEN}"
    if not webbrowser.open(url):
        import tkinter.messagebox
        tkinter.messagebox.showinfo("Oddscope Pro","Tarayıcıda bu adresi açın\n"+url)
    return url


if __name__=="__main__":
    if getattr(sys,"frozen",False):
        db.DATA_DIR=str(Path(sys.executable).parent/"data")
        db.DB_PATH=os.environ.get("ORAN_DB",str(Path(db.DATA_DIR)/"oranlar.db"))
    db.init_db()
    logging.basicConfig(filename=str(Path(db.DATA_DIR)/"pro.log"),level=logging.WARNING)
    if len(sys.argv)==3 and sys.argv[1]=="--restore":
        restore(sys.argv[2])
    else:
        launch()
        while time.monotonic()-last_seen<600:
            start_refresh(False)
            time.sleep(10)

