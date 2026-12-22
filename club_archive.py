"""Independent, reproducible Club Football historical archive for Oddscope."""
import argparse
import csv
import hashlib
import math
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import db
from odds_filters import search_key

SOURCE = "https://github.com/edreinoso/Club-Football-Match-Data-2000-2025"
REVISION = "576752dc48b0d81c9beb59fec27f8cf281647d24"
RAW = "https://raw.githubusercontent.com/edreinoso/Club-Football-Match-Data-2000-2025/" + REVISION + "/data/"
FILES = {
    "Matches.csv": (43632197, "881bec288002bd62a426ed79947dd95824403efc"),
    "EloRatings.csv": (9878563, "2a9cda83b3c510570a5ae0e0adcb1fcaceed5c1a"),
}
# Actual published CSV names. Missing optional values are SQL NULL, never zero.
MATCH_FIELDS = (
    "Division", "MatchDate", "MatchTime", "HomeTeam", "AwayTeam", "HomeElo", "AwayElo",
    "Form3Home", "Form5Home", "Form3Away", "Form5Away", "FTHome", "FTAway", "FTResult",
    "HTHome", "HTAway", "HTResult", "HomeShots", "AwayShots", "HomeTarget", "AwayTarget",
    "HomeFouls", "AwayFouls", "HomeCorners", "AwayCorners", "HomeYellow", "AwayYellow",
    "HomeRed", "AwayRed", "OddHome", "OddDraw", "OddAway", "MaxHome", "MaxDraw", "MaxAway",
    "Over25", "Under25", "MaxOver25", "MaxUnder25", "HandiSize", "HandiHome", "HandiAway",
    "C_LTH", "C_LTA", "C_VHD", "C_VAD", "C_HTB", "C_PHB",
)
TEXT_FIELDS = {"Division", "MatchDate", "MatchTime", "HomeTeam", "AwayTeam", "FTResult", "HTResult"}
INTEGER_FIELDS = {f for f in MATCH_FIELDS if f.startswith("Form") or f in (
    "FTHome", "FTAway", "HTHome", "HTAway", "HomeShots", "AwayShots", "HomeTarget", "AwayTarget",
    "HomeFouls", "AwayFouls", "HomeCorners", "AwayCorners", "HomeYellow", "AwayYellow", "HomeRed", "AwayRed",
)}
ODDS_FIELDS = {"OddHome", "OddDraw", "OddAway", "MaxHome", "MaxDraw", "MaxAway", "Over25", "Under25",
               "MaxOver25", "MaxUnder25", "HandiHome", "HandiAway"}
PAGE_SIZE = 250

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS club_matches (
    {', '.join(f'{field} ' + ('TEXT' if field in TEXT_FIELDS else 'INTEGER' if field in INTEGER_FIELDS else 'REAL') for field in MATCH_FIELDS)},
    home_key TEXT NOT NULL, away_key TEXT NOT NULL,
    PRIMARY KEY(Division,MatchDate,HomeTeam,AwayTeam)
);
CREATE INDEX IF NOT EXISTS club_match_date ON club_matches(MatchDate DESC);
CREATE INDEX IF NOT EXISTS club_match_league_date ON club_matches(Division,MatchDate DESC);
CREATE INDEX IF NOT EXISTS club_match_home ON club_matches(home_key,MatchDate DESC);
CREATE INDEX IF NOT EXISTS club_match_away ON club_matches(away_key,MatchDate DESC);
CREATE TABLE IF NOT EXISTS club_elo (
    date TEXT NOT NULL, club TEXT NOT NULL, country TEXT NOT NULL, elo REAL NOT NULL, club_key TEXT NOT NULL,
    PRIMARY KEY(date,club,country)
);
CREATE INDEX IF NOT EXISTS club_elo_name ON club_elo(club_key,date DESC);
CREATE INDEX IF NOT EXISTS club_elo_date ON club_elo(date DESC);
CREATE TABLE IF NOT EXISTS club_import (
    id INTEGER PRIMARY KEY CHECK(id=1), source TEXT NOT NULL, revision TEXT NOT NULL,
    imported_at TEXT NOT NULL, match_count INTEGER NOT NULL, elo_count INTEGER NOT NULL,
    rejected_matches INTEGER NOT NULL, rejected_elo INTEGER NOT NULL,
    duplicate_matches INTEGER NOT NULL, duplicate_elo INTEGER NOT NULL
);
"""


def archive_path():
    return Path(os.environ.get("ORAN_CLUB_DB", str(Path(db.DATA_DIR) / "club_football.db")))


def connect(path=None):
    path = Path(path or archive_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    return con


def read_connection(path):
    # Keep the already-imported archive readable during a subsequent import.
    con=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)
    con.row_factory=sqlite3.Row
    return con


def numeric(value, integer=False):
    try:
        number = float(value)
        if not math.isfinite(number) or (integer and (not number.is_integer() or number < 0)):
            return None
        return int(number) if integer else number
    except (TypeError, ValueError, OverflowError):
        return None


def result(home, away):
    return "H" if home > away else "A" if home < away else "D"


def iso_day(value):
    return date.fromisoformat(value).isoformat()


def normalized_row(row):
    cleaned = {}
    for field in MATCH_FIELDS:
        raw = row.get(field, "")
        if field in TEXT_FIELDS:
            cleaned[field] = (raw or "").strip() or None
        else:
            val = numeric(raw, field in INTEGER_FIELDS)
            if field in ODDS_FIELDS and val is not None and val <= 1:
                val = None
            cleaned[field] = val
    division, day, home, away = (cleaned[k] for k in ("Division", "MatchDate", "HomeTeam", "AwayTeam"))
    h, a = cleaned["FTHome"], cleaned["FTAway"]
    if not all((division, day, home, away)) or h is None or a is None:
        raise ValueError("Incomplete match")
    cleaned["MatchDate"] = iso_day(day)
    cleaned["FTResult"] = result(h, a)
    hh, ha = cleaned["HTHome"], cleaned["HTAway"]
    if hh is None or ha is None or hh > h or ha > a:
        cleaned["HTHome"] = cleaned["HTAway"] = cleaned["HTResult"] = None
    else:
        cleaned["HTResult"] = result(hh, ha)
    return tuple(cleaned[k] for k in MATCH_FIELDS) + (search_key(home), search_key(away))


def normalized_elo(row):
    day, club, country = ((row.get(k) or "").strip() for k in ("date", "club", "country"))
    elo = numeric(row.get("elo"))
    if not all((day, club, country)) or elo is None or elo <= 0:
        raise ValueError("Incomplete Elo")
    return iso_day(day), club, country, elo, search_key(club)


def _import_csv(con, filename, fields, normalizer, sql, report, label):
    accepted = rejected = duplicates = total = 0
    with open(filename, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not set(fields).issubset(reader.fieldnames):
            raise ValueError(f"{label}: CSV kolonları beklenen kaynakla uyuşmuyor.")
        batch = []
        def flush():
            nonlocal accepted, duplicates
            before = con.total_changes
            con.executemany(sql, batch)
            count = con.total_changes - before
            accepted += count
            duplicates += len(batch) - count
            batch.clear()
        for row in reader:
            total += 1
            try:
                batch.append(normalizer(row))
            except (ValueError, TypeError):
                rejected += 1
            if len(batch) >= 2000:
                flush()
            if total % 20000 == 0:
                report(f"{label}: {total:,} satır okundu…")
        if batch:
            flush()
    if not accepted:
        raise ValueError(f"{label}: geçerli kayıt bulunamadı.")
    return accepted, rejected, duplicates


def import_files(matches, elo, *, path=None, source="Yerel CSV", revision="", report=lambda _: None):
    """Atomically replace this archive only; keep previous data if either CSV fails."""
    with closing(connect(path)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM club_matches")
        con.execute("DELETE FROM club_elo")
        cols = MATCH_FIELDS + ("home_key", "away_key")
        m = _import_csv(con, matches, MATCH_FIELDS, normalized_row,
                        f"INSERT OR IGNORE INTO club_matches ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                        report, "Maçlar")
        e = _import_csv(con, elo, ("date", "club", "country", "elo"), normalized_elo,
                        "INSERT OR IGNORE INTO club_elo VALUES (?,?,?,?,?)", report, "Elo")
        con.execute("INSERT OR REPLACE INTO club_import VALUES (1,?,?,?,?,?,?,?,?,?)",
                    (source, revision, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     m[0], e[0], m[1], e[1], m[2], e[2]))
    return coverage(path)


def _download(filename, destination, report):
    expected_size, expected_hash = FILES[filename]
    digest = hashlib.sha1(f"blob {expected_size}\0".encode())
    size = 0
    request = Request(RAW + filename, headers={"User-Agent": "Oddscope-ClubArchive/1.0"})
    with urlopen(request, timeout=45) as response, open(destination, "wb") as output:
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > expected_size:
                raise ValueError(f"{filename}: beklenmeyen dosya boyutu.")
            output.write(chunk)
            digest.update(chunk)
            report(f"{filename}: %{size * 100 // expected_size} indirildi")
    if size != expected_size or digest.hexdigest() != expected_hash:
        raise ValueError(f"{filename}: indirme eksik veya dosya doğrulaması başarısız.")


def download_and_import(*, path=None, report=lambda _: None):
    with tempfile.TemporaryDirectory(prefix="oddscope-club-") as folder:
        matches, elo = (Path(folder) / name for name in FILES)
        for file in (matches, elo):
            _download(file.name, file, report)
        return import_files(matches, elo, path=path, source=SOURCE, revision=REVISION, report=report)


def import_info(path=None):
    """Quick metadata query; no expensive coverage scan on match selection."""
    path = Path(path or archive_path())
    if not path.is_file():
        return {}
    with closing(read_connection(path)) as con:
        row = con.execute("SELECT * FROM club_import WHERE id=1").fetchone()
        return dict(row) if row else {}


def team_context(home, away, before_day, *, path=None, limit=5):
    """Conservative exact normalized names; never silently guess a different club."""
    path = Path(path or archive_path())
    if not path.is_file():
        return {"home": [], "away": [], "meetings": [], "elo": {}, "ambiguous": []}
    before_day = iso_day(before_day)
    limit = max(1, min(10, int(limit)))
    keys = (search_key(home), search_key(away))
    result = {"home": [], "away": [], "meetings": [], "elo": {}, "ambiguous": []}
    with closing(read_connection(path)) as con:
        for side, key in zip(("home", "away"), keys):
            if not key:
                continue
            # Distinct country/competition identifiers for exact names are not necessarily interchangeable.
            # Keep exact names and identify country ambiguity using Elo snapshot identities.
            countries = con.execute("SELECT DISTINCT country FROM club_elo WHERE club_key=? AND date<?",
                                    (key, before_day)).fetchall()
            if len(countries)>1:
                result["ambiguous"].append(side)
                continue
            result[side] = con.execute("""SELECT * FROM club_matches WHERE MatchDate<?
                AND (home_key=? OR away_key=?) ORDER BY MatchDate DESC,Division,HomeTeam,AwayTeam LIMIT ?""",
                (before_day,key,key,limit)).fetchall()
            elo = con.execute("""SELECT date,club,country,elo FROM club_elo WHERE club_key=? AND date<?
                ORDER BY date DESC,country LIMIT 1""",(key,before_day)).fetchone()
            if elo:
                result["elo"][side] = dict(elo)
        if keys[0] and keys[1] and keys[0]!=keys[1] and not result["ambiguous"]:
            result["meetings"] = con.execute("""SELECT * FROM club_matches WHERE MatchDate<? AND
                ((home_key=? AND away_key=?) OR (home_key=? AND away_key=?))
                ORDER BY MatchDate DESC,Division LIMIT ?""",
                (before_day,*keys,*keys[::-1],limit)).fetchall()
    return result


def model_history(before_day, *, path=None):
    """Completed day-only records with all three valid Bet365 prices, for backtests."""
    path = Path(path or archive_path())
    if not path.is_file():
        return []
    before_day = iso_day(before_day)
    with closing(read_connection(path)) as con:
        return con.execute("""SELECT MatchDate,OddHome,OddDraw,OddAway,FTHome,FTAway,HTHome,HTAway
            FROM club_matches WHERE MatchDate<? AND OddHome>1 AND OddDraw>1 AND OddAway>1
            ORDER BY MatchDate,Division,HomeTeam,AwayTeam""", (before_day,)).fetchall()

def coverage(path=None):
    path = Path(path or archive_path())
    if not path.is_file():
        return {}
    with closing(read_connection(path)) as con:
        meta = con.execute("SELECT * FROM club_import WHERE id=1").fetchone()
        if meta is None:
            return {}
        out = dict(meta)
        out.update(dict(con.execute("""SELECT MIN(MatchDate) first_match,MAX(MatchDate) last_match,
            COUNT(DISTINCT Division) leagues,COUNT(OddHome) with_home_odds,
            COUNT(CASE WHEN OddHome>1 AND OddDraw>1 AND OddAway>1 THEN 1 END) with_ms,
            COUNT(HTHome) with_half FROM club_matches""").fetchone()))
        out.update(dict(con.execute("SELECT MIN(date) first_elo,MAX(date) last_elo FROM club_elo").fetchone()))
        return out


def divisions(path=None):
    path = Path(path or archive_path())
    if not path.is_file():
        return []
    with closing(read_connection(path)) as con:
        return [r[0] for r in con.execute("SELECT DISTINCT Division FROM club_matches ORDER BY Division")]


def _like(team):
    return "%" + search_key(team).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _where(division="", team="", opponent="", start="", end="", outcome="", low=None, high=None, side="1"):
    parts, args = [], []
    if division:
        parts.append("Division=?")
        args.append(division)
    if team:
        parts.append("(home_key LIKE ? ESCAPE '\\' OR away_key LIKE ? ESCAPE '\\')")
        args.extend([_like(team)] * 2)
    if opponent:
        parts.append("(home_key LIKE ? ESCAPE '\\' OR away_key LIKE ? ESCAPE '\\')")
        args.extend([_like(opponent)] * 2)
        if team:
            parts.append("((home_key LIKE ? ESCAPE '\\' AND away_key LIKE ? ESCAPE '\\') OR "
                         "(away_key LIKE ? ESCAPE '\\' AND home_key LIKE ? ESCAPE '\\'))")
            args.extend([_like(team), _like(opponent)] * 2)
    if start:
        parts.append("MatchDate>=?")
        args.append(iso_day(start))
    if end:
        parts.append("MatchDate<=?")
        args.append(iso_day(end))
    if start and end and start > end:
        raise ValueError("Başlangıç tarihi bitişten sonra olamaz.")
    if outcome:
        parts.append("FTResult=?")
        args.append({"1": "H", "X": "D", "2": "A"}[outcome])
    column = {"1": "OddHome", "X": "OddDraw", "2": "OddAway"}[side]
    if low is not None:
        parts.append(f"{column}>=?")
        args.append(low)
    if high is not None:
        parts.append(f"{column}<=?")
        args.append(high)
    return (" WHERE " + " AND ".join(parts) if parts else ""), args


def matches(*, path=None, page=0, **filters):
    path = Path(path or archive_path())
    if not path.is_file():
        return [], {}
    where, args = _where(**filters)
    with closing(read_connection(path)) as con:
        summary = dict(con.execute("""SELECT COUNT(*) n, SUM(FTResult='H') wins, SUM(FTResult='D') draws,
            SUM(FTResult='A') losses, SUM(FTHome>0 AND FTAway>0) btts,
            SUM(FTHome+FTAway>2) over25, AVG(FTHome+FTAway) avg_goals,
            COUNT(HTHome) halves, COUNT(CASE WHEN OddHome>1 AND OddDraw>1 AND OddAway>1 THEN 1 END) ms
            FROM club_matches""" + where, args).fetchone())
        rows = con.execute("SELECT * FROM club_matches" + where +
                           " ORDER BY MatchDate DESC,Division,HomeTeam,AwayTeam LIMIT ? OFFSET ?",
                           [*args, PAGE_SIZE, max(0, int(page)) * PAGE_SIZE]).fetchall()
        return rows, summary


def comparable_matches(odds, before_day, *, path=None, limit=120):
    """Nearest normalized 1/X/2 market vectors, separate from the Iddaa model.
    Exclude the whole selected fixture day conservatively, avoiding post-kickoff data.
    """
    path = Path(path or archive_path())
    vals = [numeric(odds.get(k)) for k in ("1", "X", "2")]
    if any(v is None or v <= 1 for v in vals) or not path.is_file():
        return []
    before_day = iso_day(before_day)
    inverse = [1/v for v in vals]
    vector = [v/sum(inverse) for v in inverse]
    limit = max(1, min(int(limit), 250))
    with closing(read_connection(path)) as con:
        return con.execute("""
            WITH valid AS (
                SELECT *, 1.0/OddHome + 1.0/OddDraw + 1.0/OddAway AS total
                FROM club_matches WHERE MatchDate<? AND OddHome>1 AND OddDraw>1 AND OddAway>1
            ), differences AS (
                SELECT *, (1.0/OddHome/total-?) dh,(1.0/OddDraw/total-?) dd,
                          (1.0/OddAway/total-?) da FROM valid
            )
            SELECT *, dh*dh+dd*dd+da*da AS distance FROM differences
            ORDER BY distance, MatchDate DESC,Division,HomeTeam,AwayTeam LIMIT ?
            """, (before_day,*vector,limit)).fetchall()


def elo_history(team="", start="", end="", country="", *, path=None, page=0):
    path = Path(path or archive_path())
    if not path.is_file():
        return [], 0
    clauses, args = [], []
    if team:
        clauses.append("club_key LIKE ? ESCAPE '\\'")
        args.append(_like(team))
    if country:
        clauses.append("country=?")
        args.append(country.strip().upper())
    if start:
        clauses.append("date>=?")
        args.append(iso_day(start))
    if end:
        clauses.append("date<=?")
        args.append(iso_day(end))
    if start and end and start > end:
        raise ValueError("Başlangıç tarihi bitişten sonra olamaz.")
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with closing(read_connection(path)) as con:
        count = con.execute("SELECT COUNT(*) FROM club_elo" + where, args).fetchone()[0]
        rows = con.execute("SELECT date,club,country,elo FROM club_elo" + where +
                           " ORDER BY date DESC,club,country LIMIT ? OFFSET ?",
                           [*args, PAGE_SIZE, max(0, int(page)) * PAGE_SIZE]).fetchall()
        return rows, count


def main():
    parser = argparse.ArgumentParser(description="Oddscope Club Football 2000–2025")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--download", action="store_true", help="Doğrulanmış GitHub arşivini indir ve içe aktar")
    group.add_argument("--csv", nargs=2, metavar=("MATCHES", "ELO"), help="Yerel CSV dosyalarını içe aktar")
    group.add_argument("--status", action="store_true", help="Yerel arşiv kapsamı")
    args = parser.parse_args()
    try:
        data = (download_and_import(report=print) if args.download else
                import_files(*args.csv, report=print) if args.csv else coverage())
        print(data or "Henüz arşiv yüklenmedi.")
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"Arşiv işlemi başarısız: {exc}\n")


if __name__ == "__main__":
    main()
