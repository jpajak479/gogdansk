"""Pobiera z Overpass wszystkie budynki w obszarze makiety (16 kafelków z ponawianiem). Użycie: python3 -I osm_fetch_buildings.py <katalog>/tiles"""
import json, sys, time, urllib.parse, urllib.request
out = sys.argv[1]
la0, la1, lo0, lo1 = 54.342, 54.432, 18.552, 18.675
N = 4
servers = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
for i in range(N):
    for j in range(N):
        fn = f"{out}/t_{i}_{j}.json"
        try:
            json.load(open(fn)); continue
        except Exception:
            pass
        a, b = la0 + (la1 - la0) * i / N, la0 + (la1 - la0) * (i + 1) / N
        c, d = lo0 + (lo1 - lo0) * j / N, lo0 + (lo1 - lo0) * (j + 1) / N
        q = f'[out:json][timeout:120];way["building"]({a:.5f},{c:.5f},{b:.5f},{d:.5f});out tags geom;'
        wait = 5
        for attempt in range(8):
            srv = servers[attempt % len(servers)]
            try:
                req = urllib.request.Request(srv, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": "gogdansk-video-landmarks/1.0"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    body = r.read()
                data = json.loads(body)
                json.dump(data, open(fn, "w"))
                print(i, j, len(data["elements"]), srv.split("/")[2], flush=True)
                break
            except Exception as exc:
                print(i, j, "retry", attempt, srv.split("/")[2], str(exc)[:60], flush=True)
                time.sleep(wait); wait = min(60, wait * 2)
        time.sleep(2)
