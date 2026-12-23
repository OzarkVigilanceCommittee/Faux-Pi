/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * plant.FittedChamber in C, for fit.py. */
#include <math.h>
typedef struct {double g[6],pt,Bc,Kc,Be,Bb,Kb,tauN,Ka,Kw,Km,Lm,tau,w,d,room;} P_t;
typedef struct {double c,e,b,n,a,m,s;} X_t;
static const double UK[7]={0,.1,.2,.3,.45,.7,1.};
static inline double heat(const P_t*p,double u){ double y=0; for(int i=0;i<6;i++){ if(u<=UK[i+1]) return y+p->g[i]*(u-UK[i]); y+=p->g[i]*(UK[i+1]-UK[i]); } return y; }
static inline void pstep(X_t*x,const P_t*p,double u,double dt,double lid){
  double f=1-p->pt*(x->c-25); if(f<0.02)f=0.02;
  double q=heat(p,u)*f;
  double dc=q-p->Bc*(x->c-x->e), de=p->Kc*(x->c-x->e)-p->Be*(x->e-x->a)-p->Bb*(x->e-x->b), db=p->Kb*(x->e-x->b);
  double da=p->Ka*(x->e-x->a)-p->Kw*(x->a-x->m)-lid*(x->a-p->room), dm=p->Km*(x->a-x->m)-p->Lm*(x->m-p->room);
  double ds=(p->w*x->e+(1-p->w)*x->a-x->s)/p->tau, dn=(x->e-x->n)/p->tauN;
  x->c+=dt*dc;x->e+=dt*de;x->b+=dt*db;x->a+=dt*da;x->m+=dt*dm;x->s+=dt*ds;x->n+=dt*dn;}
void sim(const double*pp,int n,const double*u,double s0,double n0,double m0,double*S,double*N){
  P_t p=*(const P_t*)pp; X_t x={n0,n0,n0,n0,s0,m0,s0}; 
  for(int i=0;i<n;i++){ S[i]=x.s;N[i]=x.n;
    for(int k=0;k<2;k++){ double t=i+k*.5+.25-p.d; int j=(int)floor(t); pstep(&x,&p,u[j<0?0:j],.5,0);} } }
