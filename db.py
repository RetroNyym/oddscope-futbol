# -*- coding: utf-8 -*-
"""SQLite şema, bağlantı ve kayıt yardımcıları."""
import os
import sqlite3
import threading
from datetime import datetime

import sys
BASE_DIR = os.path.dirname(sys.executable if getattr(sys,"frozen",False) else os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.environ.get("ORAN_DB", os.path.join(DATA_DIR, "oranlar.db"))

_local = threading.local()

# ---------------------------------------------------------------------------
# football-data.co.uk aynası -> DB kolon eşlemesi
# ---------------------------------------------------------------------------
CSV_TO_COL = {
    # kimlik (league/date/time/home/away ingest içinde ayrıca işlenir)
    "Div": "league", "Date": "date", "Time": "time",
    "HomeTeam": "home", "AwayTeam": "away",
    # sonuç
    "FTHG": "fthg", "FTAG": "ftag", "FTR": "ftr",
    "HTHG": "hthg", "HTAG": "htag", "HTR": "htr",
    # istatistik
    "HS": "hs", "AS": "as_", "HST": "hst", "AST": "ast",
    "HF": "hf", "AF": "af", "HC": "hc", "AC": "ac",
    "HY": "hy", "AY": "ay", "HR": "hr", "AR": "ar",
    "HxG": "hxg", "AxG": "axg",
    # --- açılış 1X2 ---
    "B365H": "b365_h", "B365D": "b365_d", "B365A": "b365_a",
    "PSH": "ps_h", "PSD": "ps_d", "PSA": "ps_a",
    "MaxH": "max_h", "MaxD": "max_d", "MaxA": "max_a",
    "AvgH": "avg_h", "AvgD": "avg_d", "AvgA": "avg_a",
    "BFEH": "bfe_h", "BFED": "bfe_d", "BFEA": "bfe_a",
    "BFDH": "bfd_h", "BFDD": "bfd_d", "BFDA": "bfd_a",
    "BVH": "bv_h", "BVD": "bv_d", "BVA": "bv_a",
    "BWH": "bw_h", "BWD": "bw_d", "BWA": "bw_a",
    "PPH": "pp_h", "PPD": "pp_d", "PPA": "pp_a",
    "SKBH": "skb_h", "SKBD": "skb_d", "SKBA": "skb_a",
    # --- açılış 2.5 üst/alt ---
    "B365>2.5": "ou_b365_over", "B365<2.5": "ou_b365_under",
    "P>2.5": "ou_p_over", "P<2.5": "ou_p_under",
    "Max>2.5": "ou_max_over", "Max<2.5": "ou_max_under",
    "Avg>2.5": "ou_avg_over", "Avg<2.5": "ou_avg_under",
    "BFE>2.5": "ou_bfe_over", "BFE<2.5": "ou_bfe_under",
    # --- açılış handikap ---
    "AHh": "ah_line",
    "B365AHH": "ah_b365_h", "B365AHA": "ah_b365_a",
    "MaxAHH": "ah_max_h", "MaxAHA": "ah_max_a",
    "AvgAHH": "ah_avg_h", "AvgAHA": "ah_avg_a",
    "BFEAHH": "ah_bfe_h", "BFEAHA": "ah_bfe_a",
    # --- kapanış 1X2 ---
    "B365CH": "c_b365_h", "B365CD": "c_b365_d", "B365CA": "c_b365_a",
    "PSCH": "c_ps_h", "PSCD": "c_ps_d", "PSCA": "c_ps_a",
    "MaxCH": "c_max_h", "MaxCD": "c_max_d", "MaxCA": "c_max_a",
    "AvgCH": "c_avg_h", "AvgCD": "c_avg_d", "AvgCA": "c_avg_a",
    "BFECH": "c_bfe_h", "BFECD": "c_bfe_d", "BFECA": "c_bfe_a",
    "BFDCH": "c_bfd_h", "BFDCD": "c_bfd_d", "BFDCA": "c_bfd_a",
    "BVCH": "c_bv_h", "BVCD": "c_bv_d", "BVCA": "c_bv_a",
    "BWCH": "c_bw_h", "BWCD": "c_bw_d", "BWCA": "c_bw_a",
    "PPCH": "c_pp_h", "PPCD": "c_pp_d", "PPCA": "c_pp_a",
    "SKBCH": "c_skb_h", "SKBCD": "c_skb_d", "SKBCA": "c_skb_a",
    # --- kapanış 2.5 üst/alt ---
    "B365C>2.5": "c_ou_b365_over", "B365C<2.5": "c_ou_b365_under",
    "PC>2.5": "c_ou_p_over", "PC<2.5": "c_ou_p_under",
    "MaxC>2.5": "c_ou_max_over", "MaxC<2.5": "c_ou_max_under",
    "BFEC>2.5": "c_ou_bfe_over",
    "BFEC<2.5": "c_ou_bfe_under",
    # --- kapanış handikap ---
    "AHCh": "c_ah_line",
    "B365CAHH": "c_ah_b365_h", "B365CAHA": "c_ah_b365_a",
    "MaxCAHH": "c_ah_max_h", "MaxCAHA": "c_ah_max_a",
    "AvgCAHH": "c_ah_avg_h", "AvgCAHA": "c_ah_avg_a",
    "BFECAHH": "c_ah_bfe_h", "BFECAHA": "c_ah_bfe_a",
}

# DB kolonları (CSV_TO_COL hedefleri bu listede bulunmalı)
MATCH_COLUMNS = [
    ("season", "TEXT"), ("league", "TEXT"), ("date", "TEXT"), ("time", "TEXT"),
    ("home", "TEXT"), ("away", "TEXT"),
    ("fthg", "INTEGER"), ("ftag", "INTEGER"), ("ftr", "TEXT"),
    ("hthg", "INTEGER"), ("htag", "INTEGER"), ("htr", "TEXT"),
    ("hs", "INTEGER"), ("as_", "INTEGER"), ("hst", "INTEGER"), ("ast", "INTEGER"),
    ("hf", "INTEGER"), ("af", "INTEGER"), ("hc", "INTEGER"), ("ac", "INTEGER"),
    ("hy", "INTEGER"), ("ay", "INTEGER"), ("hr", "INTEGER"), ("ar", "INTEGER"),
    ("hxg", "REAL"), ("axg", "REAL"),
    ("b365_h", "REAL"), ("b365_d", "REAL"), ("b365_a", "REAL"),
    ("ps_h", "REAL"), ("ps_d", "REAL"), ("ps_a", "REAL"),
    ("max_h", "REAL"), ("max_d", "REAL"), ("max_a", "REAL"),
    ("avg_h", "REAL"), ("avg_d", "REAL"), ("avg_a", "REAL"),
    ("bfe_h", "REAL"), ("bfe_d", "REAL"), ("bfe_a", "REAL"),
    ("bfd_h", "REAL"), ("bfd_d", "REAL"), ("bfd_a", "REAL"),
    ("bv_h", "REAL"), ("bv_d", "REAL"), ("bv_a", "REAL"),
    ("bw_h", "REAL"), ("bw_d", "REAL"), ("bw_a", "REAL"),
    ("pp_h", "REAL"), ("pp_d", "REAL"), ("pp_a", "REAL"),
    ("skb_h", "REAL"), ("skb_d", "REAL"), ("skb_a", "REAL"),
    ("ou_b365_over", "REAL"), ("ou_b365_under", "REAL"),
    ("ou_p_over", "REAL"), ("ou_p_under", "REAL"),
    ("ou_max_over", "REAL"), ("ou_max_under", "REAL"),
    ("ou_avg_over", "REAL"), ("ou_avg_under", "REAL"),
    ("ou_bfe_over", "REAL"), ("ou_bfe_under", "REAL"),
    ("ah_line", "REAL"),
    ("ah_b365_h", "REAL"), ("ah_b365_a", "REAL"),
    ("ah_max_h", "REAL"), ("ah_max_a", "REAL"),
    ("ah_avg_h", "REAL"), ("ah_avg_a", "REAL"),
    ("ah_bfe_h", "REAL"), ("ah_bfe_a", "REAL"),
    ("c_b365_h", "REAL"), ("c_b365_d", "REAL"), ("c_b365_a", "REAL"),
    ("c_ps_h", "REAL"), ("c_ps_d", "REAL"), ("c_ps_a", "REAL"),
    ("c_max_h", "REAL"), ("c_max_d", "REAL"), ("c_max_a", "REAL"),
    ("c_avg_h", "REAL"), ("c_avg_d", "REAL"), ("c_avg_a", "REAL"),
    ("c_bfe_h", "REAL"), ("c_bfe_d", "REAL"), ("c_bfe_a", "REAL"),
    ("c_bfd_h", "REAL"), ("c_bfd_d", "REAL"), ("c_bfd_a", "REAL"),
    ("c_bv_h", "REAL"), ("c_bv_d", "REAL"), ("c_bv_a", "REAL"),
    ("c_bw_h", "REAL"), ("c_bw_d", "REAL"), ("c_bw_a", "REAL"),
    ("c_pp_h", "REAL"), ("c_pp_d", "REAL"), ("c_pp_a", "REAL"),
    ("c_skb_h", "REAL"), ("c_skb_d", "REAL"), ("c_skb_a", "REAL"),
    ("c_ou_b365_over", "REAL"), ("c_ou_b365_under", "REAL"),
    ("c_ou_p_over", "REAL"), ("c_ou_p_under", "REAL"),
    ("c_ou_max_over", "REAL"), ("c_ou_max_under", "REAL"),
    ("c_ou_bfe_over", "REAL"), ("c_ou_bfe_under", "REAL"),
    ("c_ah_line", "REAL"),
    ("c_ah_b365_h", "REAL"), ("c_ah_b365_a", "REAL"),
    ("c_ah_max_h", "REAL"), ("c_ah_max_a", "REAL"),
    ("c_ah_avg_h", "REAL"), ("c_ah_avg_a", "REAL"),
    ("c_ah_bfe_h", "REAL"), ("c_ah_bfe_a", "REAL"),
    ("source", "TEXT"), ("updated", "TEXT"),
]

# Büro adı -> (açılış 1X2 öneki, kapanış 1X2 öneki)
BOOK_1X2 = {
    "B365": ("b365", "c_b365"),
    "Pinnacle": ("ps", "c_ps"),
    "Max": ("max", "c_max"),
    "Avg": ("avg", "c_avg"),
    "Betfair": ("bfe", "c_bfe"),
    "Betfred": ("bfd", "c_bfd"),
    "BetVictor": ("bv", "c_bv"),
    "Bwin": ("bw", "c_bw"),
    "Paddy Power": ("pp", "c_pp"),
    "Sky Bet": ("skb", "c_skb"),
}
# Büro adı -> (açılış Üst/Alt öneki, kapanış Üst/Alt öneki)
BOOK_OU = {
    "B365": ("ou_b365", "c_ou_b365"),
    "Pinnacle": ("ou_p", "c_ou_p"),
    "Max": ("ou_max", "c_ou_max"),
    "Avg": ("ou_avg", "c_ou_avg"),
    "Betfair": ("ou_bfe", "c_ou_bfe"),
}

DDL = f"""
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    {', '.join(f'{c} {t}' for c, t in MATCH_COLUMNS)},
    UNIQUE(season, league, date, home, away)
);
CREATE INDEX IF NOT EXISTS idx_matches_league ON matches(league, season);
CREATE INDEX IF NOT EXISTS idx_matches_date ON matches(date);
CREATE INDEX IF NOT EXISTS idx_matches_home ON matches(home);
CREATE INDEX IF NOT EXISTS idx_matches_away ON matches(away);

CREATE TABLE IF NOT EXISTS fixtures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    league TEXT, season TEXT, gw TEXT, date TEXT, time TEXT,
    home TEXT, away TEXT, source TEXT, updated TEXT,
    UNIQUE(league, season, date, home, away)
);
CREATE INDEX IF NOT EXISTS idx_fixtures_date ON fixtures(date);

CREATE TABLE IF NOT EXISTS espn_odds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    league TEXT, event_id TEXT, date TEXT, home TEXT, away TEXT,
    status TEXT, provider TEXT,
    h_open REAL, d_open REAL, a_open REAL,
    h_close REAL, d_close REAL, a_close REAL,
    h_now REAL, d_now REAL, a_now REAL,
    ou_line REAL, ou_over_open REAL, ou_under_open REAL,
    ou_over_close REAL, ou_under_close REAL,
    score_home INTEGER, score_away INTEGER, clock TEXT, period TEXT,
    fetched TEXT,
    UNIQUE(event_id, provider)
);

CREATE TABLE IF NOT EXISTS theodds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sport TEXT, league_name TEXT, commence TEXT, home TEXT, away TEXT,
    bookmaker REAL, home_odds REAL, draw_odds REAL, away_odds REAL, fetched TEXT,
    UNIQUE(sport, commence, home, away, bookmaker)
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS import_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT, source TEXT, message TEXT
);
"""


def get_conn():
    """İş parçacığı başına tek bağlantı (WAL modu)."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        _local.conn = conn
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(DDL)
    _migrate(conn)
    conn.commit()
    return conn


def _migrate(conn):
    """Var olan tabloya eksik kolonları ekle (yeni bürolar vb.)."""
    have = {r["name"] for r in conn.execute("PRAGMA table_info(matches)")}
    for col, ctype in MATCH_COLUMNS:
        if col not in have:
            conn.execute(f"ALTER TABLE matches ADD COLUMN {col} {ctype}")
    # espn_odds: canlı kolonları
    have_e = {r["name"] for r in conn.execute("PRAGMA table_info(espn_odds)")}
    for col, ctype in (("score_home", "INTEGER"), ("score_away", "INTEGER"),
                       ("clock", "TEXT"), ("period", "TEXT")):
        if col not in have_e:
            conn.execute(f"ALTER TABLE espn_odds ADD COLUMN {col} {ctype}")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def set_meta(key, value):
    conn = get_conn()
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
    conn.commit()


def get_meta(key, default=None):
    conn = get_conn()
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def log_import(source, message):
    conn = get_conn()
    conn.execute(
        "INSERT INTO import_log(ts, source, message) VALUES(?,?,?)",
        (now(), source, message),
    )
    conn.commit()


def upsert_match(row):
    """Tam kayıt (ayna CSV): varsa güncelle, yoksa ekle."""
    conn = get_conn()
    if not row.get("updated"):
        row = dict(row, updated=now())
    cols = [c for c, _ in MATCH_COLUMNS]
    values = [row.get(c) for c in cols]
    placeholders = ", ".join("?" * len(cols))
    updates = ", ".join(
        f"{c}=excluded.{c}" for c in cols
        if c not in ("season", "league", "date", "home", "away")
    )
    sql = (
        f"INSERT INTO matches ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(season, league, date, home, away) DO UPDATE SET {updates}"
    )
    conn.execute(sql, values)


def insert_match_if_absent(row):
    """Eksik ligleri tamamlamak için: çakışma varsa dokunma (oranları koru)."""
    conn = get_conn()
    if not row.get("updated"):
        row = dict(row, updated=now())
    cols = [c for c, _ in MATCH_COLUMNS]
    values = [row.get(c) for c in cols]
    placeholders = ", ".join("?" * len(cols))
    conn.execute(
        f"INSERT OR IGNORE INTO matches ({', '.join(cols)}) VALUES ({placeholders})",
        values,
    )


def upsert_fixture(row):
    conn = get_conn()
    conn.execute(
        "INSERT INTO fixtures(league, season, gw, date, time, home, away, source, updated) "
        "VALUES(?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(league, season, date, home, away) DO UPDATE SET "
        "gw=excluded.gw, time=excluded.time, source=excluded.source, updated=excluded.updated",
        (
            row.get("league"), row.get("season"), row.get("gw"), row.get("date"),
            row.get("time"), row.get("home"), row.get("away"),
            row.get("source"), now(),
        ),
    )


def upsert_espn_odds(row):
    conn = get_conn()
    row = dict(row)
    row.setdefault("fetched", now())
    cols = [
        "league", "event_id", "date", "home", "away", "status", "provider",
        "h_open", "d_open", "a_open", "h_close", "d_close", "a_close",
        "h_now", "d_now", "a_now", "ou_line", "ou_over_open", "ou_under_open",
        "ou_over_close", "ou_under_close",
        "score_home", "score_away", "clock", "period", "fetched",
    ]
    ph = ", ".join("?" * len(cols))
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c not in ("event_id", "provider"))
    conn.execute(
        f"INSERT INTO espn_odds ({', '.join(cols)}) VALUES ({ph}) "
        f"ON CONFLICT(event_id, provider) DO UPDATE SET {updates}",
        [row.get(c) for c in cols],
    )


def upsert_theodds(row):
    conn = get_conn()
    row = dict(row)
    row.setdefault("fetched", now())
    cols = [
        "sport", "league_name", "commence", "home", "away",
        "bookmaker", "home_odds", "draw_odds", "away_odds", "fetched",
    ]
    ph = ", ".join("?" * len(cols))
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c not in
                        ("sport", "commence", "home", "away", "bookmaker"))
    conn.execute(
        f"INSERT INTO theodds ({', '.join(cols)}) VALUES ({ph}) "
        f"ON CONFLICT(sport, commence, home, away, bookmaker) DO UPDATE SET {updates}",
        [row.get(c) for c in cols],
    )


def db_stats():
    conn = get_conn()
    out = {}
    out["matches"] = conn.execute("SELECT COUNT(*) c FROM matches").fetchone()["c"]
    out["with_odds"] = conn.execute(
        "SELECT COUNT(*) c FROM matches WHERE b365_h IS NOT NULL OR ps_h IS NOT NULL"
    ).fetchone()["c"]
    out["leagues"] = conn.execute(
        "SELECT COUNT(DISTINCT league) c FROM matches"
    ).fetchone()["c"]
    row = conn.execute(
        "SELECT MIN(date) a, MAX(date) b FROM matches WHERE date IS NOT NULL"
    ).fetchone()
    out["range"] = f"{row['a'] or '-'} → {row['b'] or '-'}"
    out["fixtures"] = conn.execute("SELECT COUNT(*) c FROM fixtures").fetchone()["c"]
    out["espn"] = conn.execute("SELECT COUNT(*) c FROM espn_odds").fetchone()["c"]
    out["theodds"] = conn.execute("SELECT COUNT(*) c FROM theodds").fetchone()["c"]
    return out


def list_league_codes():
    conn = get_conn()
    return [r["league"] for r in conn.execute(
        "SELECT DISTINCT league FROM matches ORDER BY league"
    )]


def list_seasons(league=None):
    conn = get_conn()
    if league:
        rows = conn.execute(
            "SELECT DISTINCT season FROM matches WHERE league=? ORDER BY season DESC",
            (league,),
        )
    else:
        rows = conn.execute(
            "SELECT DISTINCT season FROM matches ORDER BY season DESC"
        )
    return [r["season"] for r in rows]
