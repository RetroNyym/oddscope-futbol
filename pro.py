"""Native desktop entry point, bulletin export and local database backups."""
import logging
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import db
import forecasts
import macnet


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
                board=stamp(board["received"]),scores=stamp(scores["received"]),status={})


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


def launch():
    from main import main
    main()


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
