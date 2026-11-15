from pathlib import Path
import json, sqlite3, statistics, sys, time, collections
sys.path.insert(0, ".")
import walkgraph as W

DB = str(Path(__file__).resolve().parents[3] / "backend" / "data" / "timetable.sqlite")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
stops = {i: (n, la, lo) for i, n, la, lo in con.execute("select stop_id,name,lat,lon from stops where lat between 54.335 and 54.425 and lon between 18.53 and 18.71")}
pairs = [(a, b, m) for a, b, m in con.execute("select from_stop,to_stop,meters from footpaths") if a in stops and b in stops and a < b and m > 20]
g = W.Graph("data/osm.json", "strict")
g.mark_inner(30.0)
adj = g.without_inner()
snap = {i: g.snap(la, lo, 100) for i, (n, la, lo) in stops.items()}
cases = []
t0 = time.time()
for a, b, m in pairs:
    full = g.route(snap[a], snap[b], 900)
    safe = adj.route(snap[a], snap[b], 900)
    cases.append((a, b, m, full, safe))
print(f"{len(cases)} par, {time.time()-t0:.0f} s")

def inner_share(parts):
    total = sum(p[1] for p in parts) or 1
    return sum(p[1] for p in parts if p[2]) / total

reach_full = [c for c in cases if c[3]]
reach_safe = [c for c in cases if c[4]]
print(f"dojście istnieje: pełny graf {len(reach_full)}, bez wnętrz kwartałów {len(reach_safe)} (z {len(cases)})")
shares = [inner_share(c[3][2]) for c in reach_full]
print(f"udział ścieżek 'wewnątrz kwartału' w trasie (pełny graf): mediana {statistics.median(shares):.0%}; trasy z ≥20%: {sum(s>=0.2 for s in shares)} ({sum(s>=0.2 for s in shares)/len(shares):.0%}); z ≥50%: {sum(s>=0.5 for s in shares)}")
comp = collections.Counter()
for c in reach_full:
    for cls, meters, inner in c[3][2]:
        comp[cls + ("*" if inner else "")] += meters
tot = sum(comp.values())
print("skład tras (pełny graf, * = wewnątrz kwartału):", ", ".join(f"{k} {v/tot:.0%}" for k, v in comp.most_common(8)))
both = [c for c in cases if c[3] and c[4]]
inc = [c[4][0] / c[3][0] for c in both]
print(f"koszt bez wnętrz / pełny: mediana {statistics.median(inc):.2f}, p90 {statistics.quantiles(inc, n=10)[8]:.2f}; dłuższe o >20%: {sum(x>1.2 for x in inc)} ({sum(x>1.2 for x in inc)/len(inc):.0%})")
lost = [c for c in cases if c[3] and not c[4]]
print(f"pary, które bez wnętrz kwartałów tracą dojście (do 900 m): {len(lost)}")
ratio_full = statistics.median([c[3][0] / c[2] for c in reach_full])
ratio_safe = statistics.median([c[4][0] / c[2] for c in reach_safe])
print(f"mediana koszt/linia prosta: pełny {ratio_full:.2f}, bez wnętrz {ratio_safe:.2f} (dzisiejszy model 1.25)")

def pick(cases_, key, n, reverse=True):
    return sorted(cases_, key=key, reverse=reverse)[:n]
barrier = pick([c for c in both if c[2] > 80], key=lambda c: c[3][0] / c[2], n=4)
courtyard = pick([c for c in both if c[3][0] > 120], key=lambda c: inner_share(c[3][2]), n=5)
typical = [c for c in both if 1.2 < c[3][0] / c[2] < 1.4 and 150 < c[2] < 300][:2]
chosen = [("przeszkoda (rzeka, tory, ruchliwa ulica)", c) for c in barrier] + [("ścieżka wewnątrz kwartału", c) for c in courtyard] + [("typowa", c) for c in typical]
out = []
for label, (a, b, m, full, safe) in chosen:
    out.append({
        "label": label, "from": stops[a][0], "to": stops[b][0], "straight": m, "fromPos": stops[a][1:], "toPos": stops[b][1:],
        "full": {"cost": full[0], "pts": full[1], "parts": full[2]},
        "safe": {"cost": safe[0], "pts": safe[1], "parts": safe[2]},
        "model_s": round(m * 1.25 / W.SPEED_MS), "full_s": round(full[0] / W.SPEED_MS), "safe_s": round(safe[0] / W.SPEED_MS),
    })
json.dump(out, open("data/cases.json", "w"))
for o in out:
    print(f"- {o['label']}: {o['from']} → {o['to']}: linia {o['straight']} m, model {o['model_s']} s, sieć {o['full_s']} s, ostrożny {o['safe_s']} s")
