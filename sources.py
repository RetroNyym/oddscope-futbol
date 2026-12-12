# -*- coding: utf-8 -*-
"""Veri kaynakları: ayna CSV'ler, open-matchday, ESPN, The Odds API."""
import re
import time

import requests

UA = {"User-Agent": "Mozilla/5.0 (oran-analiz/1.0; kisisel analiz araci)"}

# football-data.co.uk aynası (GitHub) — site Türkiye'den erişilemediği için ayna kullanılır
MIRROR_BASE = "https://raw.githubusercontent.com/Char2mant/futbol-veri-aynasi/main/data/fd"

SEASONS = ["1920", "2021", "2122", "2223", "2324", "2425", "2526", "2627"]

SEASON_LABELS = {
    "1920": "2019/20", "2021": "2020/21", "2122": "2021/22", "2223": "2022/23",
    "2324": "2023/24", "2425": "2024/25", "2526": "2025/26", "2627": "2026/27",
}

# Ayna ligleri (football-data.co.uk kodları)
MIRROR_LEAGUES = {
    "E0": ("Premier League", "İngiltere"),
    "E1": ("Championship", "İngiltere"),
    "D1": ("Bundesliga", "Almanya"),
    "I1": ("Serie A", "İtalya"),
    "SP1": ("La Liga", "İspanya"),
    "F1": ("Ligue 1", "Fransa"),
    "T1": ("Süper Lig", "Türkiye"),
    "N1": ("Eredivisie", "Hollanda"),
    "P1": ("Primeira Liga", "Portekiz"),
    "B1": ("Pro League", "Belçika"),
    "G1": ("Super League", "Yunanistan"),
    "SC0": ("Premiership", "İskoçya"),
}

# open-matchday klasör -> ayna lig kodu (aynı ligse tekilleşir)
FOLDER_TO_CODE = {
    "ENG_1_premier-league": "E0",
    "ENG_2_championship": "E1",
    "ESP_1_la-liga": "SP1",
    "GER_1_bundesliga": "D1",
    "ITA_1_serie-a": "I1",
    "FRA_1_ligue-1": "F1",
    "TUR_1_super-lig": "T1",
    "NED_1_eredivisie": "N1",
    "POR_1_primeira-liga": "P1",
    "BEL_1_pro-league": "B1",
    "GRE_1_super-league": "G1",
    "SCO_1_premiership": "SC0",
}

# Lig kodu -> ESPN lig slug
ESPN_SLUGS = {
    "E0": "eng.1", "E1": "eng.2", "T1": "tur.1", "SP1": "esp.1", "D1": "ger.1",
    "I1": "ita.1", "F1": "fra.1", "N1": "ned.1", "P1": "por.1", "B1": "bel.1",
    "G1": "gre.1", "SC0": "sco.1",
}
ESPN_EXTRA_SLUGS = {
    "BRA_1_serie-a": "bra.1", "USA_1_mls": "usa.1", "MEX_1_liga-de-ascenso": "mex.1",
    "UEFA_1_champions-league": "uefa.champions",
    "UEFA_1_europa-league": "uefa.europa",
    "UEFA_1_conference-league": "uefa.conf",
    "ARG_1_liga-profesional": "arg.1", "JPN_1_j1-league": "jpn.1",
    "CHN_1_super-league": "chn.1", "AUS_1_a-league": "aus.1",
}

OPENMATCHDAY_BASE = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master"
OPENMATCHDAY_INDEX = OPENMATCHDAY_BASE + "/LEAGUE_INDEX.md"
OPENMATCHDAY_SEASON = "2627"

ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
ESPN_ODDS = ("https://sports.core.api.espn.com/v2/sports/soccer/leagues/{slug}"
             "/events/{eid}/competitions/{eid}/odds")

THE_ODDS_API = "https://api.the-odds-api.com/v4/sports/{sport}/odds"
THE_ODDS_SPORTS = [
    "soccer_epl", "soccer_spain_la_liga", "soccer_germany_bundesliga",
    "soccer_italy_serie_a", "soccer_france_ligue_one", "soccer_turkey_super_lig",
    "soccer_uefa_champs_league", "soccer_netherlands_eredivisie",
    "soccer_portugal_primeira_liga", "soccer_brazil_campeonato",
]


def get(url, timeout=30, retries=3, session=None):
    """GET isteği: UA, kısa tekrar deneme."""
    last = None
    for attempt in range(retries):
        try:
            s = session or requests
            r = s.get(url, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(1.0 + attempt)
    raise last if last else RuntimeError("indirme başarısız: " + url)


def decode(resp):
    raw = resp.content
    for enc in ("utf-8-sig", "cp1254", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def mirror_csv(season, code):
    return get(f"{MIRROR_BASE}/{season}/{code}.csv")


# ---------------------------------------------------------------------------
# open-matchday (güncel fikstür + sonuç, 75 lig, günlük güncelleme)
# ---------------------------------------------------------------------------
def openmatchday_leagues():
    """LEAGUE_INDEX.md -> [(folder, league_name, country), ...]"""
    text = decode(get(OPENMATCHDAY_INDEX))
    out = []
    for line in text.splitlines():
        m = re.match(r"^\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
        if m and not m.group(1).startswith("---"):
            out.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    return out


def openmatchday_file(folder, kind):
    """kind: 'results' | 'fixtures'"""
    return get(f"{OPENMATCHDAY_BASE}/data/{folder}/{kind}_{OPENMATCHDAY_SEASON}.csv")


# ---------------------------------------------------------------------------
# ESPN (anahtarsız canlı/güncel skor + açılış-kapanış oranlar)
# ---------------------------------------------------------------------------
def espn_scoreboard(slug, dates=None):
    url = ESPN_SCOREBOARD.format(slug=slug)
    if dates:
        url += f"?dates={dates}"
    return get(url).json()


def espn_event_odds(slug, event_id):
    url = ESPN_ODDS.format(slug=slug, eid=event_id)
    try:
        return get(url, retries=1).json()
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# The Odds API (opsiyonel anahtar)
# ---------------------------------------------------------------------------
def theodds_api(key, sport, regions="eu", markets="h2h"):
    url = THE_ODDS_API.format(sport=sport)
    r = get(url + f"?apiKey={key}&regions={regions}&markets={markets}", retries=2)
    # kalan kredi başlığını yakala (The Odds API her yanıtta gönderir)
    try:
        import config as _cfg
        rem = r.headers.get("x-requests-remaining")
        if rem is not None:
            _cfg.set("odds_remaining", int(rem))
    except Exception:  # noqa: BLE001
        pass
    return r.json()
