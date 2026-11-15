import time, urllib.parse, urllib.request
BBOX = (54.335, 18.53, 54.425, 18.71)
QUERY = f"""[out:json][timeout:240];
way["building"~"^(apartments|residential|dormitory|terrace|house|semidetached_house)$"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
out center tags;"""
started = time.time()
req = urllib.request.Request("https://overpass-api.de/api/interpreter", data=urllib.parse.urlencode({"data": QUERY}).encode(), headers={"User-Agent": "gogdansk-walk-prototype/0.1"})
data = urllib.request.urlopen(req, timeout=300).read()
open("data/buildings.json", "wb").write(data)
print(f"{len(data)/1e6:.1f} MB, {time.time()-started:.0f} s")
