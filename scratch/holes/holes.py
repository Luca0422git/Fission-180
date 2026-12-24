"""How many times the mean in a crease has to count: a hole with flat sides against the round hole of the SAME AREA (and, beside it, the one
through its corners). CREASE_OUT=<folder of the pickles> python holes.py"""
import glob,os,pickle,re,math
import numpy as np
from scipy.interpolate import LinearNDInterpolator
W=10.0; B=.2; C=os.environ["CREASE_OUT"].rstrip("/")+"/"
def on_skin(d,p):
    cx,cy,base=d["c"]; q=p[:,:2]-np.array([cx,cy]); a=(np.degrees(np.arctan2(q[:,1],q[:,0]))-base+180)%360-180
    if not d["angles"]:
        r=float(d["kind"][4:] or d["R"]); return abs(np.hypot(*q.T)-r)<2e-3*r,np.radians(a)*r
    R=d["R"]; an=np.array(d["angles"]); v=R*np.stack([np.cos(np.radians(base+an)),np.sin(np.radians(base+an))],1); seg=np.linalg.norm(np.diff(v,axis=0),axis=1); cum=np.concatenate([[0],np.cumsum(seg)])
    best=np.full(len(p),9e9); s=np.zeros(len(p))
    for i in range(len(seg)):
        w=(v[i+1]-v[i])/seg[i]; t=((q-v[i])@w).clip(0,seg[i]); far=np.linalg.norm(q-v[i]-t[:,None]*w,axis=1); m=far<best; best[m]=far[m]; s[m]=cum[i]+t[m]
    return best<2e-3*R,s-cum[-1]/2
def load(f):
    d=pickle.load(open(f,"rb"))
    for label,(p,v) in d["rows"].items():
        p,v=p.astype(float),v.astype(float); on,s=on_skin(d,p); yield dict(d,form=d["form"]+label[0],p=p[on],v=v[on],s=s[on])
def zone_of(z,zone): return abs(z-W/2)<W/4 if zone=="mid" else (z<W/8)|(z>W*7/8)
truth={}
for f in glob.glob(C+"O_arc*.pkl"):
    for d in load(f):
        for zone in ("mid","end"):
            k=(d["form"],d["R"],round(float(d["kind"][4:] or d["R"]),2),zone); v=d["v"][zone_of(d["p"][:,2],zone)].max()
            if k not in truth or d["h"]<truth[k][0]: truth[k]=(d["h"],v)
def means(d,zone):
    an=np.array(d["angles"]); seg=2*d["R"]*np.sin(np.radians(np.diff(an))/2); cum=np.concatenate([[0],np.cumsum(seg)])-seg.sum()/2; z=d["p"][:,2]
    zs=np.linspace(W/4,3*W/4,21) if zone=="mid" else np.concatenate([np.linspace(.02,W/8,11),np.linspace(W*7/8,W-.02,11)])
    u=(np.arange(-20,20)+.5)/20; U,V=np.meshgrid(u,u); ins=U**2+V**2<1; U,V=U[ins],V[ins]; out=[]
    for j in range(1,len(an)-1):
        if abs(an[j])>100: continue
        k=(d["s"]>cum[j]-.6*seg[j-1]-1)&(d["s"]<cum[j]+.6*seg[j]+1); f=LinearNDInterpolator(np.stack([d["s"][k],z[k]],1),d["v"][k]); w=np.where(U<0,seg[j-1],seg[j])*B
        Y=f((cum[j]+U*w)[None,:]+0*zs[:,None],zs[:,None]+(V*w)[None,:]); A=np.where(np.isnan(Y),0,w**2)
        out.append(np.nanmax((np.nan_to_num(Y)*A).sum(1)/np.maximum(A.sum(1),1e-9)))
    return max(out),float(seg[0])
g={}
for f in sorted(glob.glob(C+"O_[0-9]*.pkl")):
    for d in load(f):
        step=float(d["kind"]); n=360/step; same=round(d["R"]*math.sqrt(n/2*math.sin(math.radians(step))/math.pi),2)
        for zone in ("mid","end"):
            one,two=truth.get((d["form"],d["R"],same,zone)),truth.get((d["form"],d["R"],round(d["R"],2),zone))
            m,w=means(d,zone)
            if d["h"]>.3*w: continue
            g.setdefault((step,round(w/10,2),d["R"],d["phase"],d["form"]),[]).append((one[1]/m if one else np.nan,two[1]/m if two else np.nan))
print("needed factor (worst mesh and place, elements under 0.3 of the facet)"); print("turn  facet/thick  R  phase load | same area | through the corners | same area, from .. to")
for k in sorted(g):
    a=np.array(g[k]); print("%4g  %.2f  R%-3g %-3g %-8s | %.3f | %.3f | %.3f..%.3f"%(k[0],k[1],k[2],k[3],"pulled" if k[4][1]=="p" else "bent",*a.max(0),a[:,0].min(),a[:,0].max()))
