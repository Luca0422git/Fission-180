"""How many times the mean in a crease that stands alone has to count: a notch of two flat faces against a round one. The reference is the round
notch of the SAME AREA, or the one through its corner and ends where the two differ by more than a tenth (always the latter where the corner lies
beside the lowest place: the area is smaller still). Fixed before the first number was seen. CREASE_OUT=<folder of the pickles> python vees.py"""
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
for f in glob.glob(C+"V*_arc*.pkl"):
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
def same(half,R):
    t=math.cos(math.radians(half))*R; A=R*R*math.sin(math.radians(half))*(1-math.cos(math.radians(half))); lo,hi=t+1e-9,R
    f=lambda r:(lambda p:r*r*(p-math.sin(p)*math.cos(p)))(math.acos(min(1,t/r)))
    for _ in range(80):
        m=(lo+hi)/2; lo,hi=(m,hi) if f(m)<A else (lo,m)
    return round(hi,2)
g={}
for f in sorted(glob.glob(C+"V*_vee_*.pkl")):
    for d in load(f):
        half=float(d["form"][1:-1]); R=d["R"]
        for zone in ("mid","end"):
            one,two=truth.get((d["form"],R,same(half,R),zone)),truth.get((d["form"],R,round(R,2),zone))
            if not two or not one: print("no round one for",d["form"],R,zone); continue
            m,w=means(d,zone); an=d["angles"]; wide=2*R*math.sin(math.radians(max(an[1]-an[0],an[2]-an[1]))/2); small=2*R*math.sin(math.radians(min(an[1]-an[0],an[2]-an[1]))/2)
            if d["h"]>.3*small: continue
            ref=one[1] if d["phase"]==0 and two[1]<1.1*one[1] else two[1]
            g.setdefault((half,round(wide/10,2),R,d["phase"],d["form"][-1]),[]).append((ref/m,one[1]/m,two[1]/m,1 if ref is one[1] else 0))
print("needed factor (worst place and mesh, elements under 0.3 of the narrower face)"); print("turn  wider face/thick  R  beside load | needed | same area | through the corner | from .. to, meshes")
worst={}
for k in sorted(g):
    a=np.array(g[k]); worst[k[0]]=max(worst.get(k[0],0),a[:,0].max())
    print("%4g  %.2f  R%-3g %-3g %-6s | %.3f%s | %.3f | %.3f | %.3f..%.3f, %d"%(k[0],k[1],k[2],k[3],"pulled" if k[4]=="p" else "bent",a[:,0].max()," (area)" if a[0,3] else "",a[:,1].max(),a[:,2].max(),a[:,0].min(),a[:,0].max(),len(a)//2))
print("WORST for each turn:",{k:round(float(v),3) for k,v in worst.items()})
