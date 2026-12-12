"""Read-only ESPN football match centre."""
import re
import time
from datetime import datetime

import requests
import forecasts
from league_table import LEAGUES

BASE="https://site.api.espn.com/apis/site/v2/sports/soccer/"
LABELS={"foulsCommitted":"Faul","yellowCards":"Sarı kart","redCards":"Kırmızı kart",
        "offsides":"Ofsayt","wonCorners":"Korner","saves":"Kurtarış","possessionPct":"Topa sahip olma",
        "totalShots":"Şut","shotsOnTarget":"İsabetli şut","expectedGoals":"xG"}
cache={}


def load(league,event=""):
    if league not in LEAGUES.values() or event and not re.fullmatch(r"[0-9]{1,14}",event):
        raise ValueError("Geçersiz lig veya maç")
    day=datetime.now(forecasts.TR).strftime("%Y%m%d")
    key=(league,day,event)
    if key in cache and time.time()-cache[key][0]<45:
        return cache[key][1]
    path="summary" if event else "scoreboard"
    response=requests.get(BASE+league+"/"+path,params={"event":event} if event else {"dates":day},timeout=(4,12))
    response.raise_for_status()
    data=response.json()
    if not event:
        items=[]
        for row in data.get("events",[]):
            teams={c["homeAway"]:c for c in row["competitions"][0]["competitors"]}
            h,a=teams["home"],teams["away"]
            items.append([row["id"],h["team"]["displayName"],a["team"]["displayName"],
                          row["status"]["type"]["detail"],h.get("score"),a.get("score")])
        result=items
    else:
        stats={}
        sides=[]
        for team in data.get("boxscore",{}).get("teams",[]):
            sides.append(team["team"]["displayName"])
            for stat in team.get("statistics",[]):
                label=LABELS.get(stat["name"],stat.get("label",stat["name"]))
                stats.setdefault(label,{})[sides[-1]]=stat.get("displayValue")
        squads=[[group["team"]["displayName"],"İlk 11" if p.get("starter") else "Yedek",
                 p.get("jersey"),p.get("athlete",{}).get("displayName")]
                for group in data.get("rosters",[]) for p in group.get("roster",[])]
        events=[[e.get("clock",{}).get("displayValue"),e.get("team",{}).get("displayName"),e.get("text")]
                for e in data.get("keyEvents",[])]
        result=dict(head=["İstatistik",*sides],stats=[[k,*[v.get(name) for name in sides]] for k,v in stats.items()],
                    squads=squads,events=events,venue=data.get("gameInfo",{}).get("venue",{}).get("fullName"))
    if len(cache)>150:cache.clear()
    cache[key]=(time.time(),result)
    return result

