from pathlib import Path
import json, math, random, sqlite3, statistics, sys, time
sys.path.insert(0, ".")
import walkgraph as W

DB = str(Path(__file__).resolve().parents[3] / "backend" / "data" / "timetable.sqlite")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
LAT0, LAT1, LON0, LON1 = 54.335, 54.425, 18.53, 18.71
stops = {i: (n, la, lo) for i, n, la, lo in con.execute("select stop_id,name,lat,lon from stops where lat between ? and ? and lon between ? and ?", (LAT0, LAT1, LON0, LON1))}
pairs = [(a, b, m) for a, b, m in con.execute("select from_stop,to_stop,meters from footpaths") if a in stops and b in stops and a < b]
profile = sys.argv[1] if len(sys.argv) > 1 else "strict"
g = W.Graph("data/osm.json", profile)
print(f"profil={profile}: przystanków {len(stops)}, par z tabeli footpaths {len(pairs)}")

t0 = time.time()
snap = {i: g.snap(la, lo, 100) for i, (n, la, lo) in stops.items()}
print(f"przyklejone do ulic: {sum(s is not None for s in snap.values())}/{len(stops)} ({time.time()-t0:.1f} s)")
far = sorted((s[2], stops[i][0]) for i, s in snap.items() if s)[-5:]
print("najdalej od ulicy (m):", [(round(d), n) for d, n in far])

by_stop: dict[int, list] = {}
for a, b, m in pairs:
    by_stop.setdefault(a, []).append((b, m))
rows, unreachable, t1 = [], [], time.time()
reached_cache = {}
for a, lst in by_stop.items():
    if not snap[a]:
        continue
    dist = g.reach(snap[a], 900)
    reached_cache[a] = dist
    for b, m in lst:
        if not snap[b]:
            continue
        c = g.cost_to(dist, snap[a], snap[b])
        if c is None:
            unreachable.append((a, b, m))
        else:
            rows.append((a, b, m, c))
print(f"Dijkstra dla {len(by_stop)} przystanków: {time.time()-t1:.1f} s ({(time.time()-t1)/max(1,len(by_stop))*1000:.0f} ms na przystanek)")
ratios = [c / m for a, b, m, c in rows if m > 20]
print(f"pary z drogą po sieci: {len(rows)}, bez drogi do 900 m: {len(unreachable)}")
q = statistics.quantiles(ratios, n=20)
print(f"koszt sieci / linia prosta: mediana {statistics.median(ratios):.2f}, p5 {q[0]:.2f}, p25 {q[4]:.2f}, p75 {q[14]:.2f}, p95 {q[18]:.2f}, max {max(ratios):.1f}")
print(f"  < 1.00 (niemożliwe, podejrzane): {sum(r < 0.98 for r in ratios)}; > 2.0: {sum(r > 2 for r in ratios)}; > 3.0: {sum(r > 3 for r in ratios)}")
print(f"dzisiejszy model: ×1.25 → po sieci wolniej o >50% niż model: {sum(r > 1.25*1.5 for r in ratios)} par ({sum(r > 1.25*1.5 for r in ratios)/len(ratios):.0%}); szybciej o >20%: {sum(r < 1.25*0.8 for r in ratios)} ({sum(r < 1.25*0.8 for r in ratios)/len(ratios):.0%})")
json.dump({"rows": rows, "unreachable": unreachable}, open("data/pairs.json", "w"))
