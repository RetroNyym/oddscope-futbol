"""Odds neighbours, goal distributions and chronological evaluation."""
import math
import time
from collections import Counter
from datetime import date, datetime, timezone

import forecasts
import score_model
import club_archive

CURRENT_SOURCE = "Mevcut arşiv"
CLUB_SOURCE = "Club Football 2000–2025"
SOURCES = (CURRENT_SOURCE, CLUB_SOURCE)


def nearest(history, target, cutoff):
    # Leave a full day for completion and for archives with day-only timestamps.
    pool = (g for g in history if g[0] + 86400 < cutoff)
    def distance(g):
        return sum((x-y)**2 for x,y in zip(g[1], target))
    import heapq
    return heapq.nsmallest(120, pool, key=distance)


def distribution(sample):
    size = len(sample)
    if size < 30:
        return {}
    scores = Counter((g[2],g[3]) for g in sample)
    home = sum(g[2] for g in sample)/size
    away = sum(g[3] for g in sample)/size
    def poisson(rate):
        return [math.exp(-rate)*rate**k/math.factorial(k) for k in range(16)]
    grid = {(i,j):p*q for i,p in enumerate(poisson(home)) for j,q in enumerate(poisson(away))}
    # Fit rho by maximising the low-score likelihood with positive factors.
    def corrections(rho):
        return {(0,0):1-home*away*rho,(0,1):1+home*rho,(1,0):1+away*rho,(1,1):1-rho}
    def likelihood(rho):
        factors = corrections(rho)
        if min(factors.values()) <= 0:
            return -math.inf
        return sum(scores[pair]*math.log(v) for pair,v in factors.items()) - 5*rho*rho
    rho = max((i/100 for i in range(-30,31)), key=likelihood)
    adjusted = grid.copy()
    for key,factor in corrections(rho).items():
        adjusted[key] *= factor
    def outcomes(weights):
        totals = Counter()
        for (h,a), value in weights.items():
            totals[forecasts.outcome(h,a)] += value
        return [totals[k]/sum(weights.values()) for k in forecasts.OUTCOMES]
    return {"k-NN":outcomes(scores), "Poisson":outcomes(grid), "Dixon-Coles":outcomes(adjusted)}


def interval(k,n):
    if not n:
        return "—"
    p = k/n
    z = 1.96
    error = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))
    center = p+z*z/(2*n)
    return " – ".join(f"{(center+x)/(1+z*z/n):.1%}" for x in (-error,error))


def club_sample(row, cutoff):
    """Use Club Football in its own model; do not blend its prices with Iddaa rows."""
    day=datetime.fromtimestamp(cutoff,forecasts.TR).date().isoformat()
    odds={k:v[1] for k,v in row["odds"].get("Maç Sonucu",{}).items()}
    return [history_row(g) for g in club_archive.comparable_matches(odds,day)]


def history_row(g):
    # Day-only timestamps; never infer kickoff from an incomplete time column.
    ts=datetime.combine(date.fromisoformat(g["MatchDate"]),datetime.min.time(),tzinfo=timezone.utc).timestamp()
    vec=forecasts.vector(dict(zip(forecasts.OUTCOMES,(g["OddHome"],g["OddDraw"],g["OddAway"]))))
    ht=(g["HTHome"],g["HTAway"]) if g["HTHome"] is not None and g["HTAway"] is not None else None
    return ts,vec,g["FTHome"],g["FTAway"],ht


def explain(row, source=CURRENT_SOURCE):
    now = time.time()
    target = forecasts.vector({k:v[1] for k,v in row["odds"].get("Maç Sonucu",{}).items()})
    if not target or row["state"]!="0" or row["ts"]<=now:
        return {}
    if source not in SOURCES:
        raise ValueError("Bilinmeyen model arşivi.")
    sample = club_sample(row,min(now,row["ts"])) if source==CLUB_SOURCE else nearest(score_model.examples(),target,now)
    models = distribution(sample)
    if not models:
        return {"n":len(sample),"source":source}
    metrics = Counter()
    halves = 0
    for _,_,h,a,ht in sample:
        metrics[f"{h}-{a}"] += 1
        for minimum in (4,5,6,7):
            metrics[f"{minimum}+"] += h+a>=minimum
        if ht:
            halves+=1
            side = forecasts.outcome(*ht)+"/"+forecasts.outcome(h,a)
            metrics[side.replace("X","0")]+=1
            metrics["İlk yarı gol"]+=sum(ht)>0
            metrics["İkinci yarı gol"]+=h+a>sum(ht)
    labels=["4+","5+","6+","7+","1/2","2/1","1/0","2/0","3-3","4-2","2-4","İlk yarı gol","İkinci yarı gol"]
    stats=[]
    for label in labels:
        n=halves if "/" in label or "yarı" in label else len(sample)
        k=metrics[label]
        stats.append([label,k,n,f"{k/n:.1%}" if n else "—",interval(k,n)])
    binary = {
        "Ev kazanır":[h>a for _,_,h,a,_ in sample],
        "KG var":[h>0 and a>0 for _,_,h,a,_ in sample],
        "2,5 üst":[h+a>=3 for _,_,h,a,_ in sample],
        "6+ gol":[h+a>=6 for _,_,h,a,_ in sample],
    }
    pairs=[]
    from itertools import combinations
    for first,second in combinations(binary,2):
        xs,ys = binary[first],binary[second]
        both=sum(x and y for x,y in zip(xs,ys))
        n=len(xs)
        denom=math.sqrt(sum(xs)*(n-sum(xs))*sum(ys)*(n-sum(ys)))
        pairs.append([first,second,both,n,round((both*n-sum(xs)*sum(ys))/denom,3) if denom else None])
    return dict(pairs=pairs,n=len(sample),models={"Piyasa":target,**models},stats=stats,source=source)


def backtest(cutoff, source=CURRENT_SOURCE):
    if source not in SOURCES:
        raise ValueError("Bilinmeyen model arşivi.")
    if source==CLUB_SOURCE:
        day=datetime.fromtimestamp(cutoff,forecasts.TR).date().isoformat()
        history=[history_row(g) for g in club_archive.model_history(day)]
        history=[g for g in history if g[0]+86400<cutoff]
    else:
        history = sorted((g for g in score_model.examples() if g[0]+86400<cutoff),key=lambda g:g[0])
    totals = {}
    for ts,target,h,a,_ in history[-100:]:
        models=distribution(nearest(history,target,ts))
        if not models:
            continue
        actual=forecasts.OUTCOMES.index(forecasts.outcome(h,a))
        for name,probs in {"Piyasa":target,**models}.items():
            row=totals.setdefault(name,[0,0,0])
            row[0]+=1
            row[1]+=max(range(3),key=probs.__getitem__)==actual
            row[2]+=sum((p-(i==actual))**2 for i,p in enumerate(probs))
    return [[name,n,hits,f"{hits/n:.1%}",round(error/n,4)] for name,(n,hits,error) in totals.items()]

