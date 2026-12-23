"""OpenGL renderer with a reduced-detail OpenCV path for driver failures."""
import cv2
import numpy as np
from .paths import WIDTH as W, HEIGHT as H, BASE
from .art import TILE, POSES
from .control import EFFECTS
from .scene import ease

QUAD="""#version 330
in vec2 xy;
void main() {gl_Position=vec4(xy*2.-1.,0,1);}
"""
SPRITE="""#version 330
in vec2 xy;
in vec2 center;
in float span,angle,opacity,pose,facing;
out vec2 coord;
out float alpha;
void main(){
    vec2 d=xy-.5;
    vec2 p=center+mat2(cos(angle),sin(angle),-sin(angle),cos(angle))*d*span;
    gl_Position=vec4(p/vec2(640,360)-1.,0,1);
    coord=vec2(d.x*facing+.5,(pose+xy.y)/13.);
    alpha=opacity;
}
"""
INK="""#version 330
uniform sampler2D atlas;
in vec2 coord;
in float alpha;
out vec4 color;
void main(){
    vec4 c=texture(atlas,coord);
    color=vec4(c.rgb,c.a*alpha);
}
"""
DUST="""#version 330
in vec2 xy;
in float span;
in vec4 tint;
out vec4 col;
void main(){
    gl_Position=vec4(xy/vec2(640,360)-1.,0,1);
    col=tint;
    gl_PointSize=span;
}
"""
GRAIN="""#version 330
in vec4 col;
out vec4 color;
void main(){
    vec2 u=gl_PointCoord-.5;
    float rr=dot(u,u);
    float core=1.-smoothstep(.012,.103,rr);
    float halo=1.-smoothstep(.03,.25,rr);
    color=vec4(col.rgb*(1.+.28*core),col.a*(.7*core+.3*halo));
}
"""

class Renderer:
    def __init__(self):
        self.ctx=None
        self.label="OpenCV"
        self.light=False
        self.slowframes=0
        self.problem=""
        try:
            self.setup()
        except Exception as exc:
            self.fallback(exc)

    def fallback(self,exc):
        self.problem=str(exc)
        self.close()
        self.label="OpenCV · reduced detail"

    def setup(self):
        import moderngl as gl
        self.gl=gl
        c=self.ctx=gl.create_standalone_context(require=330)
        self.label=c.info["GL_RENDERER"]
        self.target=c.simple_framebuffer((W,H),components=4)
        self.target.use()
        self.prog=c.program(vertex_shader=QUAD,fragment_shader=(BASE/'assets/composite.glsl').read_text())
        quad=c.buffer(np.asarray([0,0,1,0,0,1,1,1],'f'))
        self.main=c.vertex_array(self.prog,[(quad,'2f','xy')])
        self.textures=[]
        for i,key in enumerate(('roomTex','sourceTex','maskTex','releaseTex')):
            tex=c.texture((W,H),3 if i<2 else 1,dtype='f1')
            tex.repeat_x=tex.repeat_y=False
            self.textures.append(tex)
            self.prog[key]=i
        self.atlas=c.texture((TILE,TILE*(POSES+1)),4)
        self.atlas.repeat_x=self.atlas.repeat_y=False
        sp=c.program(vertex_shader=SPRITE,fragment_shader=INK)
        sp['atlas']=4
        self.instances=c.buffer(reserve=512*7*4)
        self.sprites=c.vertex_array(sp,[(quad,'2f','xy'),
            (self.instances,'2f 1f 1f 1f 1f 1f /i','center','span','angle','opacity','pose','facing')])
        self.grains=c.buffer(reserve=16000*7*4)
        self.points=c.vertex_array(c.program(vertex_shader=DUST,fragment_shader=GRAIN),
                                   [(self.grains,'2f 1f 4f','xy','span','tint')])
        c.blend_func=gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA
        c.enable(gl.PROGRAM_POINT_SIZE)

    def load(self,s):
        self.scene=s
        if not self.ctx:
            return
        try:
            for i,data in enumerate((s.room,s.frame,s.mask,s.release)):
                a=cv2.cvtColor(data,cv2.COLOR_BGR2RGB) if i<2 else (data*255).astype('uint8')
                self.textures[i].write(a)
                self.textures[i].use(i)
            self.prog['kind']=EFFECTS.index(s.name)
            self.prog['gold']=int(s.golden)
            for key,eye in zip(('eyeA','eyeB'),s.eyes or [(-200,-200)]*2):
                self.prog[key]=tuple(map(float,eye))
            if hasattr(s,'sheet'):
                self.atlas.write(s.sheet)
                self.atlas.use(4)
        except Exception as exc:
            self.fallback(exc)

    def close(self):
        if self.ctx:
            self.ctx.release()
            self.ctx=None

    def render(self,t):
        if t<=0:
            return self.scene.frame
        if t>=1:
            return self.scene.room
        if self.ctx:
            try:
                return self.gpu(t)
            except Exception as exc:
                self.fallback(exc)
        return cpu(self.scene,t)

    def draw_birds(self,data):
        if data.size:
            self.instances.write(np.ascontiguousarray(data[:,:7]))
            self.sprites.render(self.gl.TRIANGLE_STRIP,vertices=4,instances=len(data))

    def gpu(self,t):
        gl,c,s=self.gl,self.ctx,self.scene
        birds=hasattr(s,'sheet')
        center,r=s.portal(t) if s.name=='Portal' else (s.origin,0)
        self.prog['t']=float(t)
        self.prog['radius']=float(r)
        self.prog['center']=tuple(map(float,center))
        self.prog['passID']=0
        c.disable(gl.BLEND)
        self.main.render(gl.TRIANGLE_STRIP)
        c.enable(gl.BLEND)
        if birds:
            data=s.sprites(t,self.light)
            self.draw_birds(data[data[:,7]>0])
            self.prog['passID']=2
            self.main.render(gl.TRIANGLE_STRIP)
            self.draw_birds(data[data[:,7]==0])
        else:
            points=s.points(t)
            if self.light:
                points=points[::2].copy()
            if points.size:
                self.grains.write(points)
                self.points.render(gl.POINTS,vertices=len(points))
        rgb=np.frombuffer(self.target.read(components=3,alignment=1),np.uint8).reshape(H,W,3)
        return cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR)

def mix(front,back,alpha):
    a=cv2.cvtColor(alpha,cv2.COLOR_GRAY2BGR)
    return cv2.add(cv2.multiply(front,a,dtype=cv2.CV_8U),cv2.multiply(back,1.-a,dtype=cv2.CV_8U))

def cpu(s,t):
    if s.name=='Portal':
        center,r=s.portal(t)
        p=ease((t-.26)/.45)
        if p >= 1:
            # A zero-scale inverse warp repeats the top-left pixel over the frame.
            # Work on a copy because the sparks below modify the destination.
            out=s.room.copy()
        else:
            transform=cv2.getRotationMatrix2D(tuple(float(v) for v in center),-240*p,1.-p)
            front=cv2.warpAffine(s.frame,transform,(W,H))
            mask=cv2.warpAffine(s.mask,transform,(W,H))
            out=mix(front,s.room,mask)
        acc=(40,167,254) if s.golden else (255,198,99)
        ring=np.zeros_like(out)
        if t<.96:
            cv2.ellipse(ring,tuple(center.astype(int)),(int(r),int(r)),0,-90,min(270,int(1800*t-90)),acc,7,cv2.LINE_AA)
            out=cv2.add(out,cv2.add(ring,cv2.GaussianBlur(ring,(29,29),9)))
    else:
        alpha=s.mask*np.clip((s.release-t)*36+.5,0,1)
        out=mix(s.frame,s.room,alpha)
    if hasattr(s,'sheet'):
        for x,y,span,angle,opacity,pose,sign,_ in s.sprites(t,True):
            tile=s.sheet[int(pose)*TILE:(int(pose)+1)*TILE]
            if sign<0:
                tile=cv2.flip(tile,1)
            size=max(2,int(span))
            x0,y0=int(x)-size//2,int(y)-size//2
            x1,y1,x2,y2=max(x0,0),max(y0,0),min(W,x0+size),min(H,y0+size)
            if x2<=x1 or y2<=y1:
                continue
            mat=cv2.getRotationMatrix2D((TILE/2,TILE/2),-np.degrees(float(angle)),size/TILE)
            mat[:,2]+=(size-TILE)*.5
            patch=cv2.warpAffine(tile,mat,(size,size))[y1-y0:y2-y0,x1-x0:x2-x0]
            roi=out[y1:y2,x1:x2]
            roi[:]=mix(patch[:,:,2::-1],roi,patch[:,:,3].astype('f')*(opacity/255))
    else:
        pts=s.points(t)
        pts=pts[(pts[:,0]>=1)&(pts[:,0]<W-2)&(pts[:,1]>=1)&(pts[:,1]<H-2)]
        x,y=pts[:,:2].astype(int).T
        rgb=(pts[:,5:2:-1]*255*pts[:,6:7]+out[y,x]*(1-pts[:,6:7])).astype(np.uint8)
        for dy,dx in [(0,0),(0,1),(1,0),(1,1)]:
            out[y+dy,x+dx]=rgb
    return out
