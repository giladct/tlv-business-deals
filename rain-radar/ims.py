import numpy as np, math, json
from PIL import Image
MARKS=[(200,'#ff00fe'),(100,'#d00078'),(50,'#e10a12'),(40,'#fb3f00'),(30,'#ff7d01'),(24,'#ffa800'),(18,'#ffcf00'),(13,'#fefd19'),(9.0,'#7cff21'),(6.0,'#12f218'),(4.0,'#01d31c'),(2.0,'#00b02c'),(1.2,'#008c4d'),(0.7,'#00a09b'),(0.2,'#00c3c9'),(0.1,'#0165ef')]
def hx(h): return [int(h[i:i+2],16) for i in (1,3,5)]
# dense gradient polyline: colour -> rate (log interpolation between marks)
PTS=[];RT=[]
for (m0,c0),(m1,c1) in zip(MARKS,MARKS[1:]):
    a,b=np.array(hx(c0),float),np.array(hx(c1),float)
    for t in np.linspace(0,1,60,endpoint=False):
        PTS.append(a*(1-t)+b*t); RT.append(math.exp(math.log(m0)*(1-t)+math.log(m1)*t))
PTS.append(np.array(hx(MARKS[-1][1]),float)); RT.append(MARKS[-1][0])
PTS=np.array(PTS);RT=np.array(RT)
N,E_,S,W=34.5318966003582659,37.864813247553009,29.4468656950938161,31.7662931774178858
def merc(lat): return math.log(math.tan(math.pi/4+math.radians(lat)/2))
MN,MS=merc(N),merc(S)
SZ=940
def px(lat,lon): return (lon-W)/(E_-W)*SZ,(MN-merc(lat))/(MN-MS)*SZ
def unpx(x,y):
    lon=W+x/SZ*(E_-W); m=MN-y/SZ*(MN-MS); lat=math.degrees(2*math.atan(math.exp(m))-math.pi/2); return lat,lon
_cache={}
def rate_of(packed):
    r=_cache.get(packed)
    if r is None:
        c=np.array([(packed>>16)&255,(packed>>8)&255,packed&255],float)
        d=((PTS-c)**2).sum(1); i=int(d.argmin())
        r=float(RT[i]) if d[i]<40**2 else 0.0   # too far from colour bar => not rain
        _cache[packed]=r
    return r
def rates(path):
    a=np.array(Image.open(path).convert('RGBA'))
    out=np.zeros(a.shape[:2],np.float32); m=a[...,3]>0
    if not m.any(): return out
    p=(a[...,0].astype(np.uint32)<<16)|(a[...,1].astype(np.uint32)<<8)|a[...,2].astype(np.uint32)
    u,inv=np.unique(p[m],return_inverse=True)
    out[m]=np.array([rate_of(int(x)) for x in u],np.float32)[inv]
    return out
