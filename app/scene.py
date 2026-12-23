"""One time-reversible scene. Images are BGR, masks and release times are scalar."""
import math
import cv2
import numpy as np
from .art import atlas, POSES, TILE
from .paths import WIDTH as W, HEIGHT as H

def ease(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)

class Scene:
    def __init__(self, name, frame, room, mask, origin=None, eyes=(), golden=False):
        self.name,self.frame,self.room=name,frame,room
        self.mask=np.ascontiguousarray(mask,dtype=np.float32)
        self.eyes=eyes
        self.golden=golden
        self.dove=name=="Dove"
        self.rng=rng=np.random.default_rng(450)
        inside=(self.mask>.52).astype(np.uint8)
        pix=cv2.findNonZero(inside)
        if pix is None or len(pix)<W*H*.016:
            raise ValueError("Move fully into view and try again")
        pix=pix.reshape(-1,1,2)
        x,y,w,h=cv2.boundingRect(pix)
        self.center=np.array((x+w*.5,y+h*.49),np.float32)
        self.origin=np.asarray(origin if origin is not None else self.center,np.float32)
        self.radius=max(190.,min(455.,max(w*.63,h*.68)))
        self.scale=max(.68,min(1.25,h/540))
        self.release=np.zeros_like(self.mask)
        xs,ys=np.meshgrid(np.arange(W//4)*4,np.arange(H//4)*4)
        def noise(step,amp):
            return cv2.resize(rng.uniform(-amp,amp,(H//step,W//step)).astype('f'),(W//4,H//4),interpolation=cv2.INTER_CUBIC)
        if name=="Particles":
            d=np.hypot(xs-self.origin[0],ys-self.origin[1])
            peak=max(100,np.percentile(d[inside[::4,::4]>0],99))
            field=.08+.49*d/peak+noise(85,.04)+noise(19,.034)+noise(5,.028)
            self.release=cv2.resize(field.clip(.055,.62).astype('f'),(W,H))
            self.dust(pix)
        elif name in ("Crow","Dove"):
            self.flock(pix,x,y,w,h,xs,ys,noise)
        elif name=="Portal":
            self.portal_sparks()

    def flock(self,pix,x,y,w,h,xs,ys,noise):
        rng=self.rng
        n=64 if self.dove else 76
        self.n=n
        p0=pix[rng.choice(len(pix),n),0].astype('f')
        rel=(p0[:,1]-y)/h
        offset=np.abs(p0[:,0]-self.center[0])/w
        order=np.argsort(rng.uniform(0,.34,n)+abs(rel-.51)*.69-offset*.44)
        p0=p0[order]
        self.launch=np.linspace(.175,.57,n)
        near=np.full_like(xs,1e9,dtype='f')
        field=np.ones_like(near)
        for (ox,oy),launch in zip(p0,self.launch):
            dist=(xs-ox)**2+(ys-oy)**2
            closer=dist<near
            field[closer]=launch+.03
            near[closer]=dist[closer]
        field+=noise(28,.022)+noise(6,.013)
        self.release=cv2.resize(field,(W,H))
        self.sheet=atlas(self.dove)
        wing=self.sheet[TILE*2:TILE*3,:,3]
        big=np.isin(np.arange(n),[6,19,29,42,57])
        self.span=rng.uniform(64,155,n)*self.scale
        self.span[big]=rng.uniform(165,215,big.sum())
        for (ox,oy),span,t in zip(p0.astype(int),self.span.astype(int),self.launch):
            r=span//2
            x1,x2=max(ox-r,0),min(ox+r,W)
            y1,y2=max(oy-r,0),min(oy+r,H)
            part=self.release[y1:y2,x1:x2]
            cut=cv2.resize(wing,(2*r,2*r))[y1-oy+r:y2-oy+r,x1-ox+r:x2-ox+r]
            np.minimum(part,t+.006,out=part,where=cut>130)
        # Far wings can fly behind the cutout, larger ones sweep over it.
        self.depth=rng.uniform(-.55,.76,n)
        self.depth[big]=1.15
        self.back=self.depth<-.22
        self.duration=rng.uniform(.25,.38,n)
        self.phase=rng.uniform(0,1,n)
        self.rate=rng.uniform(8.5,12.4,n) if self.dove else rng.uniform(10,16,n)
        sign=np.where(p0[:,0]+rng.normal(0,135,n)<self.center[0],-1,1)
        lift=rng.random(n)<(.76 if self.dove else .40)
        p3=np.column_stack([np.where(lift,p0[:,0]+sign*rng.uniform(120,530,n),
                                      np.where(sign<0,-260,W+260)),
                            np.where(lift,-240,p0[:,1]+rng.uniform(-430,160,n))])
        p1=p0+np.column_stack([sign*rng.uniform(55,215,n),rng.uniform(-220,-80,n)])
        p2=p3+np.column_stack([-sign*rng.uniform(120,360,n),rng.uniform(-160,205,n)])
        self.path=p0,p1,p2,p3
        f=108
        self.f0=p0[rng.integers(0,n,f)]
        self.v=rng.uniform([-330,-270],[330,-40],(f,2))
        self.delay=rng.uniform(.23,.62,f)
        self.spin=rng.uniform(-11,11,f)
        self.sz=rng.uniform(12,49,f)
        self.feather_span=np.minimum(rng.uniform(.27,.58,f),.995-self.delay)

    def sprites(self,t,light=False):
        """Per instance: xy, extent, angle, alpha, wing pose, facing, depth layer."""
        a,b,c,d=self.path
        def flock_at(time):
            q=np.clip((time-self.launch)/self.duration,0,1)
            u=q[:,None]
            pos=a*(1-u)**3+3*b*(1-u)**2*u+3*c*(1-u)*u*u+d*u**3
            opacity=ease(q/.085)*ease((1-q)/.16)
            angle=.42*np.arctan2((d-a)[:,0],np.maximum(130,(a-d)[:,1]))+.14*np.cos(q*9)
            size=self.span*(.42+.58*ease(q/.15))*(1+1.25*self.depth*q)
            pose=np.floor(((time-self.launch)*self.rate+self.phase)*POSES)%POSES
            return np.column_stack([pos,size,angle,opacity,pose,np.sign((d-a)[:,0]),self.back])
        birds=flock_at(t)
        f=np.clip((t-self.delay)/self.feather_span,0,1)
        pos=self.f0+self.v*f[:,None]
        pos[:,0]+=40*np.sin(f*7+self.spin)*f
        pos[:,1]+=f*f*405
        alpha=ease(f/.1)*ease((1-f)/.42)
        feathers=np.column_stack([pos,self.sz*(.9+.25*np.sin(f*8)),self.spin*(.6+f),
                                  alpha,0*f+POSES,np.ones_like(f),np.zeros_like(f)])
        layers=[feathers]
        if not light:
            for lag,strength in ((.005,.12),(.0025,.25)):
                shadow=flock_at(t-lag)
                shadow[:,4]*=strength
                layers.append(shadow)
        layers.append(birds)
        instances=np.vstack(layers).astype('f')
        return instances[instances[:,4]>.01]

    def dust(self,pix):
        rng=self.rng
        n=15000
        p=pix[rng.integers(len(pix),size=n),0]
        self.p=p.astype('f')
        self.rgb=self.frame[p[:,1],p[:,0],::-1].astype('f')/255.
        fire=rng.random(n)<.26
        self.rgb[fire]=rng.uniform([.95,.38,.08],[1,1,.65],(fire.sum(),3))
        self.delay=self.release[p[:,1],p[:,0]]
        dirn=self.p-self.origin
        dirn/=np.maximum(15,np.linalg.norm(dirn,axis=1))[:,None]
        self.v=(dirn*rng.uniform(130,440,(n,1))+rng.normal([100,-142],[88,73],(n,2))).astype('f')
        self.life=np.minimum(.99-self.delay,rng.uniform(.23,.51,n)).astype('f')
        self.seed=rng.uniform(0,6.28,n).astype('f')
        self.sz=rng.uniform(2.1,7.5,n).astype('f')
        self.sz[fire]*=1.25

    def portal_sparks(self):
        rng=self.rng
        n=1700
        self.seed=rng.uniform(0,math.tau,n).astype('f')
        self.sz=rng.uniform(1,4.5,n).astype('f')
        self.v=rng.uniform(0,1,n).astype('f')
        self.rgb=rng.uniform([.98,.46,.12] if self.golden else [.3,.58,1],[1,1,1],(n,3)).astype('f')

    def portal(self,t):
        open_=ease(t/.43)*ease((.98-t)/.33)
        center=self.center+(self.origin-self.center+.0)*(1-ease(t/.34))
        return center,self.radius*(.29+.71*open_)*ease((1-t)/.21)

    def points(self,t):
        if self.name=="Particles":
            q=np.clip((t-self.delay)/self.life,0,1)
            drift=q*(1.34-.34*q)
            pos=self.p+self.v*drift[:,None]
            pos[:,0]+=np.sin(8*q+self.seed)*32*q
            pos[:,1]+=np.cos(6*q+self.seed)*23*q+52*q*q
            strength=ease(q*12)*ease((1-q)*2.1)
            strength*=.91+.09*np.sin(self.seed+15*q)
            sizes=self.sz*(1-q*.77)
        else:
            center,r=self.portal(t)
            age=(self.v+3*t)%1
            angle=self.seed-t*7-age*.72
            rad=r+age**2*143
            pos=np.column_stack([rad*np.cos(angle),rad*np.sin(angle)])+center
            strength=(1-age)**1.5*ease(t/.19)*ease((1-t)/.15)*(self.seed<t*33)
            sizes=self.sz*(1-.6*age)
        pts=np.column_stack([pos,sizes,self.rgb,strength]).astype('f')
        return pts[strength>.01]
