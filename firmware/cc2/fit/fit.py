# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Fits plant.FittedChamber (and with it the heat curve in cc2_core.h) to the developer's J26 FULL logs.
python fit.py "<folder with J26 FULL 2026-12-19/20/21.csv>"        needs numpy, scipy, gcc; about 40 s
Prints, per chamber and smoothing strength, the share of full heat at 10, 20, 30, 45, 70 and 100 % power
and the other plant numbers. FittedChamber.FIT is the middle strength (10)."""
import csv, ctypes, os, subprocess, sys, tempfile
import numpy as np
from scipy.optimize import least_squares
HERE = os.path.dirname(os.path.abspath(__file__))

def logs(folder):
    out = {}
    for d in ('19', '20', '21'):
        r = csv.reader(open(os.path.join(folder, 'J26 FULL 2026-12-%s.csv' % d), errors='replace')); h = next(r); O = {'L': [], 'R': []}
        ix = {c: [h.index('%s %s' % (c, k)) for k in ('chamber C', 'heater C', 'regulates to C', 'heater output %')] for c in 'LR'}
        for x in r:
            if len(x) != len(h): continue
            try: t = int(x[0][11:13]) * 3600 + int(x[0][14:16]) * 60 + float(x[0][17:])
            except ValueError: continue
            for c in 'LR':
                try: O[c].append([t] + [float(x[i]) for i in ix[c]])
                except ValueError: pass
        for c in 'LR': out[d, c] = np.array(O[c])
    return out

if __name__ == '__main__' and len(sys.argv) < 2: raise SystemExit(__doc__)
so = os.path.join(tempfile.mkdtemp(prefix='fp-fit-'), 'plant.so')
subprocess.run(['gcc', '-O3', '-ffast-math', '-fPIC', '-shared', os.path.join(HERE, 'plant.c'), '-o', so, '-lm'], check=True)
L = logs(sys.argv[1]); H = lambda s: sum(int(a) * b for a, b in zip(s.split(':'), (3600, 60, 1)))
S = ctypes.CDLL(so).sim; D = ctypes.c_double; dp = np.ctypeslib.ndpointer(float)
S.argtypes=[dp,ctypes.c_int,dp,D,D,D,dp,dp]; S.restype=None
def seg(parts):
    o=[]; 
    for d,c,s,e in parts:
        a=L[d,c].copy(); a[:,0]+=86400*int(d); o.append(a[(a[:,0]>=int(d)*86400+H(s))&(a[:,0]<=int(d)*86400+H(e))])
    o=np.vstack(o); o=o[(o[:,2]>1)]; t=np.arange(o[0,0],o[-1,0]); g=lambda k:np.interp(t,o[:,0],o[:,k])
    i=np.searchsorted(o[:,0],t,side='right')-1
    return dict(t=t-t[0],s=g(1),n=g(2),u=o[i,4]/100.,tr=o[i,3])
RUNS={'L':[('L60-90 12-20',[('20','L','00:25:50','00:58:00')]),('L100 12-20',[('20','L','09:14:26','11:33:00')]),('L45 12-20',[('20','L','20:05:32','20:51:20')]),('L60 12-21',[('21','L','21:38:14','21:58:30')])],
      'R':[('R75 12-19',[('19','R','23:03:43','23:35:40')]),('R60-90 12-19',[('19','R','23:45:10','23:59:59'),('20','R','00:00:00','00:21:20')]),('R100 12-20',[('20','R','10:35:50','10:56:30')])]}
NM='g1 g2 g3 g4 g5 g6 pt Bc Kc Be Bb Kb tauN Ka Kw Km Lm tau w d'.split(); NP=len(NM)
P0=np.array([3.,3,3,3,2,2,.003,.1,.05,.03,.01,.006,4,.003,.003,.001,.0003,12,.1,2]); LO=np.array([.05]*6+[1e-5,.01,.003,.002,1e-4,.001,.5,1e-4,1e-5,1e-5,1e-6,1,1e-3,.2]); HI=np.array([60.]*6+[.007,1.5,1.5,.5,.3,.05,40,.1,.1,.1,.02,60,.8,10])
def simr(p,room,r,m0):
    n=len(r['t']); a=np.empty(n); b=np.empty(n); S(np.r_[p,room].copy(),n,r['u'].copy(),r['s'][0],r['n'][0],m0,a,b); return a,b
def fit(ch,seed=0,lam=0.):
    R=[(k,seg(p)) for k,p in RUNS[ch]]; nr=len(R)
    def un(q): return np.exp(q[:NP]),q[NP:NP+nr],q[NP+nr:]
    def res(q):
        p,rm,m0=un(q); o=[]
        for (k,r),a,b in zip(R,rm,m0):
            s,n=simr(p,a,r,b); w=1/np.sqrt(len(s)/1500.); o+=[(s-r['s'])*2*w,(n-r['n'])*w]
            o+=[np.diff(n[::4]-r['n'][::4])*2*w]
        o.append(np.diff(q[:6])*lam); o.append((rm-18)/3); o.append((m0-np.array([r['s'][0] for _,r in R]))/10); v=np.concatenate(o); return np.where(np.isfinite(v),np.clip(v,-1e3,1e3),1e3)
    rng=np.random.default_rng(seed); q0=np.r_[np.log(np.maximum(P0,1e-6))+rng.normal(0,.3*(seed>0),NP),np.full(nr,18.),[r['s'][0] for _,r in R]]
    lo=np.r_[np.log(np.maximum(LO,1e-6)),np.full(nr,8.),np.full(nr,5.)]; hi=np.r_[np.log(HI),np.full(nr,32.),np.full(nr,95.)]
    q0=np.clip(q0,lo+1e-6,hi-1e-6)
    r=least_squares(res,q0,bounds=(lo,hi),x_scale=np.r_[np.ones(NP)*.3,np.full(nr,3.),np.full(nr,5.)],max_nfev=35,loss='soft_l1',f_scale=2.)
    return ch,seed,r.cost,r.x
if __name__=='__main__':
    from multiprocessing import Pool
    J=[(c,1,l) for l in (3.,10.,25.) for c in 'LR']
    with Pool(4) as P: Z=P.starmap(fit,J)
    for (c,_,l),z in zip(J,Z):
        q=z[3]; nr=len(RUNS[c]); p=np.exp(q[:NP]); g=np.cumsum(p[:6]*np.diff([0,.1,.2,.3,.45,.7,1])); print(c,l,round(z[2]),'heat curve',(g/g[-1]).round(3),dict(zip(NM[6:],p[6:].round(5).tolist())),q[NP:NP+nr].round(1))
