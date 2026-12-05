#!/usr/bin/env python3
"""Fetch the newest IMS radar frames, keep a rolling 7-day cache, and write the data files of the site."""
import os, io, sys, json, math, base64, time, datetime as dt, urllib.request, urllib.error
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
import ims

TZ = ZoneInfo("Asia/Jerusalem")
X0, X1, Y0, Y1 = 234, 698, 148, 940
w, h = (X1 - X0) // 4, (Y1 - Y0) // 4
LO, Q = 0.01, 1.045
NS = 2100                      # slots of 5 minutes kept (a bit more than 7 days)
STEP = dt.timedelta(minutes=5)
GAIN = np.load(os.path.join(os.path.dirname(__file__) or ".", "gain.npy"))
URL = "https://ims.gov.il/sites/default/files/ims_data/map_images/IMSRadar4GIS/IMSRadar4GIS_%s_0.png"
CACHE, SITE = "cache", "site"
os.makedirs(CACHE, exist_ok=True); os.makedirs(SITE, exist_ok=True)
key = lambda t: t.strftime("%Y%m%d%H%M")
epoch = lambda t: int(t.replace(tzinfo=TZ).timestamp())
lut = np.concatenate([[0], LO * Q ** (np.arange(1, 256) - 1.0)]).astype(np.float32)

def quant(R):
    return np.where(R < LO, 0, np.clip(1 + np.round(np.log(np.maximum(R, LO) / LO) / math.log(Q)), 1, 255)).astype(np.uint8)

# ---- rolling state: slot i is time T_END - (NS-1-i)*5min; state 0 unknown, 1 ok, 2 missing
now = dt.datetime.now(TZ).replace(tzinfo=None)
t_end = now.replace(second=0, microsecond=0) - dt.timedelta(minutes=now.minute % 5)
codes = np.zeros((NS, h, w), np.uint8); state = np.zeros(NS, np.uint8)
mp = os.path.join(CACHE, "meta.json")
if os.path.exists(mp) and os.path.exists(os.path.join(CACHE, "codes.npy")):
    m = json.load(open(mp)); old_end = dt.datetime.strptime(m["t_end"], "%Y%m%d%H%M")
    oc = np.load(os.path.join(CACHE, "codes.npy")); os_ = np.load(os.path.join(CACHE, "state.npy"))
    sh = int((t_end - old_end) / STEP)
    if 0 <= sh < NS:
        k = NS - sh; codes[:k] = oc[sh:]; state[:k] = os_[sh:]
    print("cache loaded, shifted", sh)
slot_t = lambda i: t_end - (NS - 1 - i) * STEP

def fetch(i):
    k = key(slot_t(i))
    for _ in range(3):
        try:
            d = urllib.request.urlopen(urllib.request.Request(URL % k, headers={"User-Agent": "israel-rain-radar (non-commercial; credit: IMS)"}), timeout=30).read()
            r = ims.rates(io.BytesIO(d))[Y0:Y1, X0:X1]
            return i, 1, quant(r.reshape(h, 4, w, 4).mean((1, 3)).astype(np.float32) * GAIN)
        except urllib.error.HTTPError as e:
            return i, (2 if e.code == 404 else 0), None
        except Exception:
            time.sleep(1)
    return i, 0, None

recent = NS - 12                      # slots newer than ~1h are retried until they appear
todo = [i for i in range(NS) if state[i] == 0 or (state[i] == 2 and i >= recent)]
print("to fetch", len(todo))
with ThreadPoolExecutor(6) as ex:
    for i, st, c in ex.map(fetch, todo):
        if st == 1: codes[i] = c; state[i] = 1
        elif st == 2 and i < recent: state[i] = 2
ok = np.where(state == 1)[0]
if len(ok) == 0: sys.exit("no frames at all")
np.save(os.path.join(CACHE, "codes.npy"), codes); np.save(os.path.join(CACHE, "state.npy"), state)
json.dump({"t_end": key(t_end)}, open(mp, "w"))
last = int(ok[-1]); print("latest frame", key(slot_t(last)), "frames ok", len(ok))

# ---- radar5.json: last 576 five-minute frames ending at the latest frame
N5 = 576; i0 = last - (N5 - 1)
f5 = []; miss5 = []
for k in range(N5):
    i = i0 + k
    if i < 0 or state[i] != 1: miss5.append(k); f5.append(np.zeros((h, w), np.uint8))
    else: f5.append(codes[i])
def png64(a):
    b = io.BytesIO(); Image.fromarray(a, "L").save(b, "PNG", optimize=True); return base64.b64encode(b.getvalue()).decode()
OFF = N5 - 144                       # the page first loads only the newest 12 hours; the older part is fetched in the background
enc5 = [png64(a) for a in f5]
json.dump({"t0": epoch(slot_t(last) - (N5 - 1) * STEP), "dt": 300, "n": N5, "off": OFF, "old": 1, "w": w, "h": h, "lo": LO, "q": Q, "miss": miss5, "f": enc5[OFF:]},
          open(os.path.join(SITE, "radar5.json"), "w"), separators=(",", ":"))
json.dump({"f": enc5[:OFF]}, open(os.path.join(SITE, "radar5_old.json"), "w"), separators=(",", ":"))

# ---- radar.json: 504 steps of 20 minutes (mean of 4 frames) = 7 days ending 5 minutes after the latest frame
n = 504; end_t = slot_t(last) + STEP; start = end_t - dt.timedelta(hours=168)
si0 = last + 1 - 4 * n                  # slot index of the first frame of step 0
fs = []; miss = []
for k in range(n):
    idx = [si0 + 4 * k + j for j in range(4)]
    idx = [i for i in idx if 0 <= i < NS and state[i] == 1]
    if not idx: miss.append(k); R = np.zeros((h, w), np.float32)
    else: R = np.mean([lut[codes[i]] for i in idx], 0)
    fs.append(png64(quant(R)))
geo = {"lonW": ims.W + X0 / ims.SZ * (ims.E_ - ims.W), "lonE": ims.W + X1 / ims.SZ * (ims.E_ - ims.W),
       "mercN": ims.MN - Y0 / ims.SZ * (ims.MN - ims.MS), "mercS": ims.MN - Y1 / ims.SZ * (ims.MN - ims.MS)}
geo["latN"] = ims.unpx(X0, Y0)[0]; geo["latS"] = ims.unpx(X0, Y1)[0]
json.dump({"t0": epoch(start), "dt": 1200, "n": n, "w": w, "h": h, "lo": LO, "q": Q, "geo": geo, "miss": miss, "f": fs},
          open(os.path.join(SITE, "radar.json"), "w"), separators=(",", ":"))
print("written", {f: os.path.getsize(os.path.join(SITE, f)) for f in ("radar.json", "radar5.json", "radar5_old.json")}, "missing steps", len(miss), "missing 5-min", len(miss5))
