"""Pobiera drogi (dla pieszych i pojazdów, filtrowane później) z Overpass API dla centrum Gdańska."""
import json, sys, time, urllib.request, urllib.parse

BBOX = (54.33, 18.52, 54.43, 18.72)  # południe, zachód, północ, wschód
QUERY = f"""[out:json][timeout:240];
(
  way["highway"]["highway"!~"^(motorway|motorway_link|proposed|construction|raceway|bus_guideway|escape|corridor)$"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
);
out body;
>;
out skel qt;"""
for server in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
    try:
        started = time.time()
        req = urllib.request.Request(server, data=urllib.parse.urlencode({"data": QUERY}).encode(), headers={"User-Agent": "gogdansk-walk-prototype/0.1"})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read()
        open("data/osm.json", "wb").write(data)
        print("OK", server, f"{len(data)/1e6:.1f} MB", f"{time.time()-started:.0f} s")
        break
    except Exception as e:  # noqa: BLE001
        print("błąd", server, type(e).__name__, str(e)[:120])
