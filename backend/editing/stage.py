from pathlib import Path
import os,sys,shutil,subprocess,time,json,functools
from math import *
import numpy as np, moderngl as gl
from PIL import Image,ImageDraw,ImageFont
from scipy.ndimage import distance_transform_edt,gaussian_filter
os.chdir(Path(__file__).resolve().parent)
W,H=1920,1080
ctx=gl.create_standalone_context(require=330,**({'backend':'egl'} if sys.platform.startswith('linux') else {}))
pr=ctx.program(vertex_shader="""#version 330
out vec2 uv;uniform vec4 box;uniform vec3 pose;
void main(){
 uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
 vec2 a=(uv-.5)*box.zw;
 float h=1.-a.x*sin(pose.y)/1850.+a.y*sin(pose.z)/1850.;
 a*=cos(pose.yz);
 float c=cos(pose.x),s=sin(pose.x);
 vec2 p=mat2(c,s,-s,c)*a+(box.xy-vec2(960.,540.))*h;
 gl_Position=vec4(p/vec2(960.,540.),0.,h);
}""",fragment_shader=Path('light.frag').read_text(encoding='utf-8-sig').replace('// INCLUDE_SETS',Path('sets.glsl').read_text('utf8')))
quad=ctx.vertex_array(pr,[])
fb=ctx.simple_framebuffer((W,H),components=3);fb.use()
ctx.enable(gl.BLEND);ctx.blend_func=gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA
U={k:pr[k]for k in pr}
def make(im):
 tex=ctx.texture(im.size,4,im.tobytes());tex.repeat_x=tex.repeat_y=False
 tex.build_mipmaps();tex.filter=gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR
 return tex
blank=make(Image.new('RGBA',(1,1),'white'))
dirfont=Path(os.getenv('ZOD_FONTS','C:/Windows/Fonts/'))
fonts={'n':'Noto Sans SC Bold (TrueType).otf','r':'Noto Sans SC Medium (TrueType).otf','e':'segoeuib.ttf','m':'consolab.ttf','l':'consola.ttf','b':'arialbd.ttf'}
@functools.lru_cache(None)
def font(f,n):return ImageFont.truetype(str(dirfont/fonts[f]),n)
@functools.lru_cache(168)
def word(s,f,glass):
 N=(520 if len(s)<9 else 250) if glass else (320 if len(s)<9 else 152)
 ft=font(f,N);k=(-.054 if f in ('b','e') else -.025 if f in ('n','r') else -.012)*N
 width=ceil(sum(ft.getlength(x)+k for x in s)-k)
 im=Image.new('L',(width+80,int(N*1.8)));dr=ImageDraw.Draw(im)
 x=40
 for a in s:
  dr.text((x,N*1.25),a,font=ft,fill=255,anchor='ls');x+=ft.getlength(a)+k
 crop=im.getbbox() or (32,32,56,56)
 im=im.crop((crop[0]-12,crop[1]-12,crop[2]+12,crop[3]+12))
 if glass:
  m=np.array(im)>127
  d=gaussian_filter(distance_transform_edt(m)-distance_transform_edt(~m),2.6)
  y,x=np.gradient(d)
  w=np.stack([np.clip(127.5+d,0,255),127.5+x*117,127.5+y*117,np.array(im)],2)
  out=Image.fromarray(np.clip(w,0,255).astype('uint8'))
 else:
  out=Image.new('RGBA',im.size,'white');out.putalpha(im)
 return make(out),N
K='0a0d16';I='f8faff';M='8390ad';B='267cff';C='49cfff';R='ff4e69';O='ff8652';G='32edb1'
@functools.lru_cache(None)
def rgb(s):return tuple(a/255 for a in bytes.fromhex(s))
def draw(tx,x,y,w,h,a=1,col=I,mode=1,rot=0,tilt=0,pitch=0,phase=0):
 if a<.002 or w<.1 or h<.1:return
 tx.use();U['box'].value=(x,y,w,h);U['pose'].value=(rot,tilt,pitch)
 U['alpha'].value=min(1,a);U['tint'].value=rgb(col);U['mode'].value=mode;U['phase'].value=phase
 quad.render(vertices=3)
def text(s,x,y,n,col=I,a=1,mode=1,rot=0,tilt=0,pitch=0,phase=0,f=None):
 f=f or ('e' if s.isascii() else 'n')
 tx,size=word(s,f,mode==3)
 draw(tx,x,y,tx.width*n/size,tx.height*n/size,a,col,mode,rot,tilt,pitch,phase)
def dot(x,y,w,h,col,a=1,r=0):draw(blank,x,y,w,h,a,col,5,r)
def box(x,y,w,h,col,a=1,r=0):draw(blank,x,y,w,h,a,col,6,r)
def bg(t,white=0,energy=.25,warm=0,phase=0):
 U['beat'].value=t;U['white'].value=white;U['energy'].value=energy;U['exposure'].value=warm
 draw(blank,960,540,W,H,1,I,0,phase=phase)
def clamp(x):return max(0.,min(1.,x))
def S(t,l,r):
 x=clamp((t-l)/(r-l));return x*x*(3-2*x)
def E(t,l,r):return 1-(1-clamp((t-l)/(r-l)))**4
def P(t,l,r):return clamp((t-l)/(r-l))**3
def mix(a,b,u):return a+(b-a)*u
def flash(t,x,w=.13):return exp(-((t-x)/w)**2)
def glyphs(s,x,y,n,col,t,start,step=.145,d=.94,f='n',mode=1,space=.99,a=1):
 for i,char in enumerate(s):
  z=E(t,start+i*step,start+i*step+d)
  text(char,x+(i-(len(s)-1)/2)*n*space,y+(1-z)*.66*n,n,col,a*z,mode,pitch=1.26*(1-z),f=f)
def mono(s,x,y,n,c=I,a=1,**kwargs):text(s,x,y,n,c,a,f='m',**kwargs)
def seq(parts,x,y,n,a=1,tilt=0,rot=0):
 # Multiple spans on one baseline
 u=.538*n;size=sum(len(k) for k,c in parts);q=-size/2
 for k,c in parts:
  if k.strip():
   j=(len(k)-len(k.lstrip()))-(len(k)-len(k.rstrip()))
   h=(q+len(k)/2+j/2)*u
   adj=(.12 if k.strip() in ['.','...',',',':'] else 0)*n
   mono(k.strip(),x+h*cos(rot),y+h*sin(rot)+adj,n,c,a,tilt=tilt,rot=rot)
  q+=len(k)
