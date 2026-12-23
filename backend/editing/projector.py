"""Projection, glyph correspondence, material lighting and camera choreography."""
import sys, difflib, colorsys, io, zipfile
from stage import *
from motion import rect,stroke,disc,cursor
from studio import buffer
from framing import compose as composition
from sculpt import model
from illustration import ballet,render_piece
from bisect import bisect_right

VERT="""#version 330
out vec2 uv;
void main(){uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(uv*2.-1.,0.,1.);}"""
def pipeline(path):
    program=ctx.program(vertex_shader=VERT,fragment_shader=Path(path).read_text(encoding='utf-8-sig'))
    return program,ctx.vertex_array(program,[])
lens,compose=pipeline('optics.frag')
sky,light=pipeline('space.frag')
for n,channel in enumerate(('prevFrame','nextFrame','stencil')):lens[channel]=n
COLORS=('light','dark','color','milk','aurora')
FX=('cut','through','mask','wipe','spin','slide')
def lum(c):return sum(i*j for i,j in zip(rgb(c),(.2126,.7152,.0722)))
def paint(a,b,t):return ''.join('%02x'%round(mix(v,w,t)) for v,w in zip(bytes.fromhex(a),bytes.fromhex(b)))
def contrast(c):return '151619' if lum(c)>.55 else 'fffefa'
def safe(c,base,threshold=.4):
    if abs(lum(c)-lum(base))>=threshold:return c
    return paint(c,contrast(base),.7)
def spring(x):
    if x<=0:return 0
    return 1-exp(-7.6*x)*cos(9.4*x)
def arch(u,a,w):return exp(-((u-a)/w)**2)
def arc(u,points,linear=False):
    weights=[hypot((x-X)*1.78,y-Y)+1.e-6 for (x,y),(X,Y) in zip(points,points[1:])]
    pos=clamp(u)*sum(weights)
    for i,w in enumerate(weights):
        if pos<=w or i==len(weights)-1:break
        pos-=w
    k=pos/w
    if linear:return tuple(mix(a,b,k) for a,b in zip(points[i],points[i+1]))
    p=points[max(i-1,0)],points[i],points[i+1],points[min(len(points)-1,i+2)]
    return tuple(b+.5*k*((c-a)+k*((2*a-5*b+4*c-d)+k*(3*(b-c)+d-a))) for a,b,c,d in zip(*p))
def family(s,mono=False):
    return ('m' if mono else 'e') if s.isascii() else 'n'
def bounds(s,w,h,mono=False):
    tx,n=word(s,family(s,mono),False)
    scale=min(w/tx.width,h/tx.height)
    return tx,tx.width*scale,tx.height*scale
def clean(s):
    return ''.join(c for c in str(s) if ord(c)<=65535 and c not in '\ufe0f\u200d').strip() or '·'

def label(s,x,y,w,h,c,a=1,rot=0,turn=0,mono=False,fx=1):
    if not s or a<.002 or w<1:return
    s=clean(s);tx,ww,hh=bounds(s,w,h,mono)
    if fx==3 and len(s)<=12:tx=word(s,family(s,mono),True)[0]
    draw(tx,x,y,ww,hh,a,c,fx,rot,turn)

@functools.lru_cache(55)
def art(kind,c,s,caption):
    im=model(kind,c,s,caption)
    return make(im.convert('RGBA'))
def object_at(tx,x,y,size,angle=0,yaw=0,a=1,shade=1,depth=.8):
    if size<1 or a<.003:return
    w=size*min(1,tx.width/tx.height);h=w*tx.height/tx.width
    if x+w+h<0 or x-w-h>1920 or y+w+h<0 or y-h-w>1080:return
    if shade:
        dot(x+w*.042,y+h*.46,w*1.38,.29*h,'121119',a*.39*shade)
        draw(tx,x+w*.022,y+h*.061,w,h,a*.07*shade,'12111a',1,angle,yaw)
    if size>125 and depth:
        for v in (1,.63,.32):
            draw(tx,x+sin(yaw)*size*.055*depth*v,y+size*.017*depth*v,w,h,a*.79,'202125',1,angle,yaw)
    draw(tx,x,y,w,h,a,'ffffff',34,angle,yaw,phase=yaw*1.4)
@functools.lru_cache(120)
def letters(s,mono):
    # Keep the baseline, punctuation and advance of every individual glyph.
    f=family(s,mono);n=208;ft=font(f,n);pen=0;items=[]
    for ch in s:
        adv=ft.getlength(ch)
        l,t,r,b=ft.getbbox(ch,anchor='ls')
        items.append((ch,pen+(l+r)*.5,(t+b)*.5,r-l+16,b-t+16))
        pen+=adv-n*(.008 if mono else .045 if f=='e' else .026)
    return items,max(pen,1)
@functools.lru_cache(400)
def glyph(ch,f):
    ft=font(f,208);l,t,r,b=ft.getbbox(ch,anchor='ls')
    im=Image.new('RGBA',(r-l+16,b-t+16));ImageDraw.Draw(im).text((8-l,8-t),ch,font=ft,fill='white',anchor='ls')
    return make(im)
def positions(s,x,y,w,h,mono=False):
    items,pen=letters(s,mono);k=min(w/(pen+12),h/208)
    return [(ch,x+(px-pen*.5)*k,y+(py+78)*k,W*k,H*k,family(s,mono)) for ch,px,py,W,H in items]
def putchar(g,c,alpha=1,dx=0,dy=0,scale=1,rot=0,yaw=0):
    ch,x,y,w,h,f=g
    if alpha<.005 or ch.isspace() or scale<.002:return
    draw(glyph(ch,f),x+dx,y+dy,w*scale,h*scale,alpha,c,1,rot,yaw)
def kinetic(s,x,y,w,h,c,u,span=.28,side=1,mono=False):
    if not s or u<=0:return
    chars=positions(clean(s),x,y,w,h,mono)
    for n,g in enumerate(chars):
        k=(u/span-.42*n/max(1,len(chars)-1))/.65
        if k<=0:continue
        p=spring(k)
        putchar(g,c,min(1,k*4),side*(1-p)*h*.19,(1-p)*min(175,h*.59),.74+.26*p,side*(p-1)*.21,(1-p)*1.12)
def transform(before,after,u,hit,fg,accent,obj,caption):
    # Edit distance preserves repeated characters and moves unchanged substrings intact.
    a,b=clean(before),clean(after)
    mono=a.isascii() and b.isascii()
    y=472 if caption else 530
    A=positions(a,960,y,1550,290,mono);B=positions(b,960,y,1580,320,mono)
    t=S(u,hit-.19,hit+.21)
    c=paint(fg,accent,t)
    for op,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if op=='equal':
            for m,n in zip(range(i,j),range(k,l)):
                p=S(u,hit-.18+.085*m/len(a),hit+.145+.085*m/len(a))
                old=A[m];new=B[n]
                g=(old[0],*[mix(v,w,p) for v,w in zip(old[1:5],new[1:5])],old[-1])
                putchar(g,c,dy=-52*sin(pi*p),rot=.021*sin(2*pi*p))
        else:
            for m in range(i,j):
                p=S(u,hit-.17+.14*m/len(a),hit+.05+.08*m/len(a))
                putchar(A[m],paint(fg,accent,p),1-p,48*p,160*p,1-.62*p,.34*p,1.16*p)
            for n in range(k,l):
                v=(u-hit+.048-.135*n/len(b))/.18;p=spring(v)
                putchar(B[n],accent,clamp(v*4),-34*(1-p),-160*(1-p),p,.18*(p-1),1.4*(1-p))
    # Sweeping playhead follows the boundary of the edited run.
    px=mix(150,1770,S(u,hit-.235,hit+.228))
    glow=arch(u,hit,.155)
    dot(px,y,175,565,accent,glow*.42)
    rect(px,y,6,310,accent,glow,3)
    if u<hit-.04:
        obj(960,785,148*(1-.32*arch(u,hit-.11,.039)),.07*sin(13*u),.26,1-S(u,hit-.13,hit-.04))
    else:
        p=E(u,hit+.075,hit+.34)
        if p>0:rect(960,y+192,p*min(1320,30+len(b)*87),10,accent,(1-S(u,.82,1))*.9,6)
@functools.lru_cache(28)
def contours(text):
    # Sample solid glyph coverage. Increase density with word length.
    s=clean(text);ft=font(family(s),200)
    l,t,r,b=ft.getbbox(s);im=Image.new('L',(max(1,r-l),max(1,b-t)))
    ImageDraw.Draw(im).text((-l,-t),s,font=ft,fill=255)
    scale=min(1490/im.width,490/im.height)
    W,H=im.width*scale,im.height*scale
    step=max(8,min(16,int(47*im.height/max(im.width,1))))
    for _ in range(10):
        ratio=step/im.height;mask=np.asarray(im.resize((max(1,round(im.width*ratio)),step),Image.Resampling.BOX))
        yy,xx=np.where(mask>99)
        if len(yy)<380:break
        step=max(5,step-1)
    pts=[((x+.5)/mask.shape[1]-.5,(y+.5)/step-.5) for x,y in zip(xx,yy)]
    return [(float(x)*W,float(y)*H) for x,y in pts],H/step,W,H


def family_orbit(tx,i,u,t,amount,side=0):
    # Macro pieces are art-directed along two ellipses displaced in depth.
    for j in range(10):
        angle=(j+.4)*2*pi/10+i*.21+.54*u+.12*sin(3.1*u)
        z=.5+.5*sin(4.2*j+1.2*u)
        x=960+cos(angle)*(1040+81*z)*amount+side*40
        y=534+sin(angle)*(535+48*z)*amount
        w=(156+312*z)*(1-.19*side)
        object_at(tx,x,y,w,angle*.39+.09*sin(t+j),.52*sin(angle+u),1,.63,.62)

def control(scene,u,h,a,b,fg,ac,base,prop):
    # The setting wheel turns under the marker. Each detent and the
    # output text share a common response curve and the score clock.
    p=S(u,h-.185,h+.035)
    zoom=E(u,0,h+.1);x=830-344*zoom;y=528
    scale=1150-597*zoom
    for j in range(57):
        theta=j*2*pi/57-1.63*p
        X=x+cos(theta)*scale*.574;Y=y+sin(theta)*scale*.574
        lit=arch((theta+pi*2)%(pi*2),pi*1.5,.21)
        length=(.067 if not j%4 else .031)*scale*(1+.72*lit)
        stroke(X,Y,X+length*cos(theta),Y+length*sin(theta),5 if j%4 else 8,ac if lit>.1 else fg,.21+.7*lit)
    object_at(prop,x,y,scale,1.63*(1-p)+.15*sin(u*pi),.02)
    disc(x,y-scale*.686,23,ac)
    val=E(u,h-.09,h+.25)
    if u>.08:kinetic(a,1312,463-156*val,850-107*val,150-53*val,fg,u-.112,.225,mono=True)
    if val>.001:
        draw(blank,1312,569,1000,204,.34*(1-val),ac,5)
        kinetic(b,1312,590,868,247,ac,u-h+.002,.244)
        rect(1312,420,750*val,3,fg,val*.35,1)
def roll(a,b,u,h,fg,ac,base,t):
    # A cylinder of glyphs rolling into register. Neighbours are the actual
    # glyphs being replaced, never random filler digits or fabricated data.
    first=positions(clean(a),960,480,1510,235,True)
    last=positions(clean(b),960,480,1510,295,True)
    for j,run in enumerate((first,last)):
        for i,g in enumerate(run):
            f=i/max(1,len(run)-1)
            p=S(u,h-.235+f*.17,h+.027+f*.19)
            phi=(p-j)*pi*.87
            visible=max(0,cos(phi))
            if visible>0:
                g=list(g);g[4]*=visible
                putchar(g,fg if not j else ac,visible**.6,0,220*sin(phi),.88+.12*visible)
    m=S(u,h-.245,h+.252)
    for sign in (-1,1):
        y=485+sign*(192+37*arch(u,h,.17))
        rect(960,y,1552,3,fg,.26,1)
        rect(190+m*770,y,1540*m,6,ac,.92,2)
        disc(190+1540*m,y,16+18*arch(u,h,.2),ac)
    for i in range(46):
        x=190+i*34
        height=(18 if i%5 else 35)*(1+.56*arch(x,190+1540*m,135))
        rect(x,743+height*.5,3,height,fg,.4,1)
def console(a,b,u,h,fg,ac,base,tx):
    # A single uninterrupted line of code. The caret tracks actual advances.
    x=244;size=min(133,1380/max(1,max(len(a),len(b))*.575))
    k=S(u,h-.03,h+.16)
    y=530-109*k
    width=min(1420,(letters(a,True)[1]+12)*size/208)
    glyphs=positions(a,x+width/2,y,width,size,True)
    n=round(S(u,.0,h*.84)*len(a))
    stroke(x-74,y-19,x-52,y,9,ac)
    stroke(x-74,y+19,x-52,y,9,ac)
    for j,g in enumerate(glyphs[:n]):putchar(g,ac if j<len(a.partition(' ')[0]) else fg)
    edge=x if not n else glyphs[n-1][1]+glyphs[n-1][3]*.5
    rect(edge+11,y,8,size,ac,(1-k)*(.79+.21*sin(u*29)),3)
    if k>0:
        width=min(1410,(letters(b,True)[1]+12)*size/208)
        kinetic(b,x+width/2,659,width,size,ac,u-h+.01,.21,mono=True)
        dot(312+1203*k,645,330,375,ac,.31*sin(k*pi))

def split_rows(rows,u,h,fg,ac,base):
    n=len(rows)
    for j,(a,b) in enumerate(rows):
        p=S(u,h-.21+j*.21/n,h+.11+j*.21/n)
        y=475+(j-(n-1)/2)*min(214,736/n)
        x=mix(960+252*sin(3.81*j+1.6),960,p)
        val=a if p<.5 else b
        w=mix(981,1280,p)
        size=min(174,552/n)
        q=abs(2*p-1)
        # A matching baseline and fixed right margin make columns visibly settle.
        widths=[bounds(clean(v),1280,size,True)[1] for _,v in rows]
        final=960+(max(widths)-widths[j])/2
        label(val,x+(final-960)*p,y,w,size,paint(fg,ac,p),.19+.81*q,rot=.048*(1-p)*sin(12*j),turn=(1-q)*1.55,mono=True)
        length=1400*S(u,.028,.24)
        if j<n-1:rect(960,y+min(214,736/n)*.5,length,2,fg,.24,1)
        if .02<p<.98:dot(x,y,1300,118,ac,.34*(1-q))
    ctrl=S(u,h-.27,h+.29)
    for sign in [-1,1]:
        x=960+sign*(714+147*(1-ctrl))
        rect(x,462,4,721,fg,.25,2)
        rect(x,102+360*ctrl,8,max(1,720*ctrl),ac,.91,3)
        disc(x,102+720*ctrl,32,ac)

class Projector:
    def __init__(self,job,assets,line,lines):
        self.inserts={};self.clips={};self.folder=Path(sys.argv[1]).resolve()
        self.job=job;self.assets=assets;self.plan=p=job['plan'];d=p['studio']
        self.rows=d['scenes'];self.shots=p['shots'];self.starts=[s['start'] for s in self.shots]
        self.colors=d['palette'];self.end=job['request']['seconds'];self.panes=buffer(),buffer()
        self.frames={};self.hand=cursor()
        self.pieces={key:render_piece(piece,self.colors) for key,piece in d.get('sprites',{}).items()
                     if any(a['id']==key for r in self.rows for a in r.get('cast',[]))}
        self.original=None
        if p.get('edition')==9:
            from take import Filmed
            self.film=Filmed(self,pipeline)
        if d.get('emblem') and any(r['object']=='emblem' for r in self.rows):
            from enamel import emboss
            im=emboss(d['emblem'],[*self.colors,'ffffff','13161b'])
            if im is not None:self.original=make(im)
        self.library={a['name'].split('.')[0]:a for a in job['repo']['media']}
        self.look=None
        if p.get('edition')==8:
            for m in self.library.values():
                layout=composition(m)
                if not layout:continue
                with Image.open(self.folder/m['name']) as im:
                    thumb=im.convert('RGB').resize((38,25))
                    colors=thumb.get_flattened_data() if hasattr(thumb,'get_flattened_data') else thumb.getdata()
                    sw=max(colors,key=lambda v:max(v)-min(v))
                key=''.join('%02x'%v for v in sw) if max(sw)-min(sw)>89 else self.colors[1]
                # Keep the photographed product's chroma across the open, action and signature.
                self.colors=[self.colors[0],key,paint(self.colors[2],key,.91)]
                self.look={'split':5,'field':3,'keys':4}.get(layout[0])
                break
        self.strength=d.get('exposure',{})
        self.motion=d.get('pace',{})
        for r in self.rows:
            if r['op']=='scan':continue
            if r['op'] in ('seal','strike','cascade','sculpt','trace','flow'):
                self.prop(r)
    def prop(self,r):
        obj=r['object']
        if obj=='emblem' and self.original is not None:return self.original
        cap=r['a'] if obj=='keycap' and r['op'] in ('sculpt','strike') else ''
        return art(obj,self.colors[0],self.colors[1],cap)
    def camera(self,i,u):
        row=self.rows[i];style=row['camera'];dir=1 if i%2==0 else -1
        if row['op']=='scan':return (0.,0.,1.,0.)
        hit=row['event']
        j=arch(u,hit,.13)
        z=1.016;dx=dy=tilt=0
        if style=='arc':
            a=sin(pi*u)
            z+=.064*a;tilt=.031*dir*sin(2*pi*u)*a;dx=.021*dir*a
        elif style=='pull':
            z+=.4*(1-E(u,0,.68))+.048*u
            dy=-.053*(1-E(u,0,.5))
        elif style=='dive':
            z+=.081*S(u,.04,.68)+.048*j-.052*S(u,.78,1.)
            dy=.018*sin(pi*u)
        elif style=='track':
            dx=.036*dir*cos(u*pi);z+=.094;tilt=.028*dir*sin(2*pi*u)
        else:z+=.012*j
        z+=self.motion.get(str(i),0)*sin(pi*u)**2
        if row['op']=='flow':dx*=.42;z=min(1.067,z)
        # Keep settled information in the title-safe rectangle.
        if u>.4 or row['op'] not in ('sculpt','cascade','seal'):
            z=min(z,1.12)
        return (dx,dy,z,tilt)
    def background(self,r,t,u,i):
        c,s,hot=self.colors;st=r['style']
        if lum(c)<.245 and st in ('dark','aurora'):
            c,s=hot,c
        if st=='aurora' and abs(lum(c)-lum(s))<.1:s=hot
        if st=='color' and i%2:s,c=c,s
        base={'light':paint('f5f6f7',s,.054),'dark':paint('06080c',c,.043),'color':paint(c,'131313',.10),
            'milk':'f7edd6','aurora':paint('060711',c,.044)}[st]
        fg=contrast(base)
        accent=safe(c if st!='color' else hot,base)
        if abs(lum(accent)-lum(fg))<.07 and st!='color':accent=safe(s,base,.34)
        F=safe(hot,base,.36)
        sky['style'].value=COLORS.index(st)
        sky['surfaceMode'].value=0 if r['op'] in ('seal','kinetic') else (2 if r['op']=='canvas' and r['camera'] in ('dive','track','arc') else 1)
        if self.plan.get('edition')==8:
            choice=self.plan['studio'].get('surface')
            active=self.look or {'pulse':4,'chamber':1,'ambient':3,'breaks':2}.get(self.plan['studio']['arrangement'],1)
            sky['surfaceMode'].value={'silk':1,'ripple':2,'glass':3,'blade':4,'dots':5}.get(choice,active)
            if self.look and r.get('segment'):accent=safe(self.colors[1],base,.36)
        sky['lightA'].value=rgb(c);sky['lightB'].value=rgb(s)
        sky['surface'].value=rgb(base)
        sky['time'].value=t;sky['phase'].value=u
        points=r['path']
        sky['focus'].value=arc(u,points) if points else (.5+.35*sin(u*4),.48+.23*cos(5*u))
        strength=max((arch(t,e['time'],.134)*e['gain']*1.5 for e in self.plan['events'] if abs(t-e['time'])<.4),default=0)
        sky['impact'].value=strength
        light.render(vertices=3)
        U['beat'].value=t
        return base,fg,accent,F
    def frame(self,t):
        i=max(0,bisect_right(self.starts,t)-1)
        if self.plan.get('edition')==9:
            from take import smooth
            near=i if i and t-self.starts[i]<.23 else i+1 if i+1<len(self.rows) and self.starts[i+1]-t<.23 else None
            join=self.rows[near]['transition'] if near is not None else 'snap'
            reach={'iris':.218,'glide':.19}.get(join,0)
            if not reach:
                fb.use()
                s=self.shots[i];self.film.draw(i,t,clamp((t-s['start'])/(s['end']-s['start'])),label,self.title)
                return
            sample=None
            for m,k in enumerate((near-1,near)):
                self.panes[m].use();s=self.shots[k];self.film.draw(k,t,clamp((t-s['start'])/(s['end']-s['start'])),label,self.title)
                if k==i:sample=self.film.sample
                lens['lens' if not m else 'lensB'].value=(0.,0.,1.,0.)
            self.film.sample=sample
            fb.use()
            for m,pane in enumerate(self.panes):pane.color_attachments[0].use(m)
            blank.use(2)
            lens['fx'].value=3 if join=='iris' else 5
            lens['tick'].value=t;lens['k'].value=smooth(t,self.starts[near]-reach,self.starts[near]+reach)
            lens['flare'].value=rgb(self.colors[2]);compose.render(vertices=3)
            return
        near=min([j for j in (i,i+1) if 0<j<len(self.starts)],key=lambda j:abs(self.starts[j]-t),default=None)
        f=fx=0
        if near:
            edge=self.starts[near];mode=self.rows[near]['transition']
            reach={'cut':0,'mask':.245,'through':.191,'spin':.181,'slide':.142,'wipe':.193}[mode]
            if reach and abs(t-edge)<reach:
                f=S(t,edge-reach,edge+reach);fx=FX.index(mode);i=near-1
        for j,target in enumerate(self.panes):
            if j and not fx:break
            idx=i+j;shot=self.shots[idx];row=self.rows[idx]
            # During a transition both cameras keep moving. Hold the incoming
            # action for the first full frame so it is never lost in a wipe.
            u=clamp((t-shot['start'])/(shot['end']-shot['start']))
            target.use();self.scene(idx,u,t)
            lens['lensB' if j else 'lens'].value=self.camera(idx,u)
        fb.use()
        if fx==2:
            mark=self.rows[i]['b'] or self.rows[i+1]['b']
            tx,w,h=bounds(clean(mark),1570,665)
            lens['portal'].value=1920/w,1080/h
            tx.use(2)
        else:blank.use(2)
        for k,plane in enumerate(self.panes):plane.color_attachments[0].use(k)
        lens['fx'].value=fx;lens['tick'].value=t;lens['k'].value=f;lens['flare'].value=rgb(self.colors[2])
        compose.render(vertices=3)
        # A moving physical foreground replaces the opaque cut at the hand-off.
        # Anchor its path to the next shot's actual subject, independent of its name.
        if near is not None:
            incoming=self.rows[near];outgoing=self.rows[near-1]
            dt=t-self.starts[near]
            if self.plan['studio'].get('version',1)<2 and abs(dt)<.29 and incoming['transition'] in ('slide','wipe','through'):
                forward=incoming['transition']!='slide'
                x=(dt/.29+1)*.5
                if not forward:x=1-x
                if incoming['op']=='scan' or outgoing['op']=='scan':
                    tx=self.assets[(incoming if incoming['op']=='scan' else outgoing)['a']+'.img']
                    if incoming['transition']=='through':
                        for z in range(2):
                            f=clamp(x+.055*z)
                            h=sin(f*pi)
                            if h>.01:
                                self.photo(tx,960+(-1 if z else 1)*(1890-1080*h),540-170*(2*f-1),1180*h,(f-.5)*.37,.85*(1-f),.1,h**2*.90)
                elif incoming['op'] not in ('compare','gallery') and outgoing['op']!='gallery':
                    tx=self.prop(incoming)
                    if incoming['transition']=='through':
                        for j in range(4):
                            f=clamp(x-.034*j)
                            theta=j*pi/2+.49
                            d=1010+1090*(f-.49)**2
                            h=sin(f*pi)
                            if h>.01:
                                object_at(tx,960+cos(theta)*d,540+sin(theta)*d*.7,1190*h**2,theta-.65*f,.78*(1-f),h,0,.38)
                    else:
                        for j in range(3):
                            f=clamp(x-.044*j)
                            size=(1030-j*202)*sin(pi*f)
                            if size>5:object_at(tx,-890+4190*f,480+363*sin(pi*f+1.95*j),size,-.72+.9*f+j*.2,.76-f,1,0,.28)
    def scene(self,i,u,t):
        r=self.rows[i];op=r['op'];h=r['event'];a,b,cap=r['a'],r['b'],r['caption']
        base,fg,ac,tone=self.background(r,t,u,i)
        if str(i) in self.strength:
            fg=self.strength[str(i)];ac=paint(fg,ac,.4)
        obj=lambda *args:object_at(self.prop(r),*args)
        burst=arch(u,h,.052)
        # Carry the exact object (same texture, source, physical transform)
        # into a swarm. Preserve the original instead of cutting to a blank grid.
        if i and op=='cascade' and self.rows[i-1]['object']==r['object'] and u<.24:
            obj(960,505,712*(1-S(u,.04,.24)),.14+u*2.7,.66*u,1-S(u,0,.23))
        if op=='performance':
            self.perform(r,u,h,base,fg,ac,tone)
        elif op=='canvas':
            ballet(self,r,u,t,ac,object_at)
        elif op=='gallery':
            self.gallery(a.split('|'),u,t,cap)
        elif op=='input':
            # The next live or photographed scene supplies the visual result.
            run=clean(a)
            glyphs=positions(run,960,540,1450,141,True)
            count=round(E(u,0,.71)*len(glyphs))
            for j,g in enumerate(glyphs[:count]):
                putchar(g,ac if j<len(run.partition(' ')[0]) else fg)
            caret=glyphs[count-1][1]+glyphs[count-1][3]*.53 if count else glyphs[0][1]
            rect(caret+9,540,6,min(123,2340/len(run)),ac,.73+.27*sin(t*12),3)
        elif op=='rewrite' and r.get('motion')=='dial':
            control(r,u,h,a,b,fg,ac,base,art('dial',*self.colors[:2],''))
        elif op=='rewrite' and r.get('motion')=='terminal':
            console(a,b,u,h,fg,ac,base,self.prop(r))
        elif op=='rewrite' and r.get('motion')=='reel':
            roll(a,b,u,h,fg,ac,base,t)
        elif op=='rewrite':
            transform(a,b,u,h,fg,ac,lambda *args:object_at(art('keycap',*self.colors[:2],''),*args),cap)
        elif op=='sculpt':
            # Macro opening to tabletop reveal. The camera and prop move separately.
            if r.get('surfaces'):self.surround(r,u,t)
            q=S(u,.01,h+.044);side=-1 if i%2==0 else 1
            x=mix(960,960+side*(410 if b else 0),q);y=mix(535,510,q)
            if r['path']:
                px,py=arc(q,r['path']);x+=(px-.5)*770*(1-q);y+=(py-.5)*550*(1-q)
            w=mix(1410,785,q)*(1+.048*sin(5*u))*(1+.065*burst)
            tx=self.prop(r)
            # Secondary copies on different depth planes pass out of focus at the edges.
            for j in range(0 if r.get('surfaces') else 5):
                th=(j/5+.12)*2*pi+.25*u
                radius=1-.28*(1-q)+.37*q
                object_at(tx,x+1210*cos(th)*radius,y+850*sin(th)*radius,205+j*52,.77*j+u*.4,.8,.84*(1-q),0,0)
            if r.get('surfaces'):
                # Start on a macro, retain two other layers while the hero image lands.
                samples=r['surfaces'][:3]
                for j in reversed(range(len(samples))):
                    f=self.assets[samples[j]+'.img']
                    angle=side*(.29*(1-q)+.12*j+.024*sin(t*2))
                    ww=w*min(1.13,1.02*f.width/f.height)*(1-.032*j)*(1+.88*(1-q))
                    self.photo(f,x+side*(16+43*j*q),y-17*j+19*sin(t),ww,angle,side*(.63-.51*q),.26*(1-q))
            else:
                object_at(tx,x,y,w,side*(.38-.51*q+.06*sin(u*6)),side*(.77-.95*q+.21*sin(6*u)))
                if len(a)<=7 and a and not b and r['object'] not in ('keycap','emblem'):
                    label(a,x,y+380,410,73,ac,S(u,.26,.49))
            if b:
                if len(b)>=8 and not b.isascii():
                    mid=min(range(2,len(b)-1),key=lambda j:abs(j-len(b)/2)-(3 if b[j-1] in '，、。？！ ' else 0))
                    kinetic(b[:mid].rstrip('， '),960-side*441,385,726,164,fg,u-h*.84,.207,-side)
                    kinetic(b[mid:].lstrip('， '),960-side*441,557,726,146,ac,u-h*.84-.069,.227,-side)
                else:
                    kinetic(b,960-side*441,490,716,268,fg,u-h*.84+.02,.24,-side)
                if cap:kinetic(cap,960-side*436,701,715,68,ac,u-h-.071,.21)
                cap=''
        elif op=='strike':
            side=1 if i%2 else -1
            hit=S(u,h-.117,h);response=E(u,h,h+.264)
            angle=side*(.18*cos(5*u))*(1-hit)
            x=960+side*545*response if b else 960;y=517+35*burst
            size=(640-188*response)*(1-.19*burst)
            for j in range(3):
                p=(u-h-j*.038)/.365
                if 0<p<1:draw(blank,960,466,540+1710*p,540+1710*p,.61*(1-p)**2,ac,32)
            obj(x,y,size,angle,.51*side*(1-E(u,0,h))+.19*side*response)
            if u<h+.12:
                if r['path']:xx,yy=arc(E(u,0,h),r['path']);xx=xx*1920;yy=yy*1080
                else:xx=960+641*(1-E(u,0,h));yy=522+398*(1-E(u,0,h))
                xx=mix(xx,960,hit);yy=mix(yy,489,hit)
                draw(self.hand,xx+50,yy+65,116-32*burst,145-39*burst,1-S(u,h,h+.12),'ffffff',34)
            kinetic(b,960-side*315,456,885,222,fg,u-h-.057,.241)
        elif op=='cascade':
            tx=self.prop(r);pts,step,w,hh=contours(b)
            y=455 if cap else 540
            phase=S(u,h-.245,h+.21)
            settle=S(u,h+.14,min(.95,h+.34))
            # The digit/word is made of the same objects that just flew past camera.
            z=1+1.72*(1-phase)
            for n,(X,Y) in enumerate(pts):
                f=n/max(1,len(pts));lag=(X/w+.5)*.12+.046*(sin(n*44)*.5+.5)
                k=S(u,h-.338+lag,h+.06+lag)
                theta=n*2.399+u*4.6;radius=120+871*((n*37)%101)/101
                xx=960+mix(radius*cos(theta),X,k)*z
                yy=y+mix(radius*.68*sin(theta),Y,k)*z
                if r['path'] and k<1:
                    px,py=arc((u*1.5+f)%1,r['path']);xx+=1040*(px-.5)*(1-k);yy+=560*(py-.5)*(1-k)
                size=(1.03+1.5*(1-k))*(1+.26*arch(u,h-.03+lag,.062))*step
                object_at(tx,xx,yy,size,(1-k)*theta,.12+(1-k)*cos(theta),1-settle,0,0)
            if settle>.001:label(b,960,y,w*1.022,hh*1.07,fg,settle)
        elif op=='kinetic':
            # The text is a change of pace. No competing prop, caption or label.
            if b and u>=h:
                self.title(b,(u-h)/(1-h),ac,tone)
            else:
                self.title(a,u/h if b else u,fg,ac)
        elif op=='compare' and r.get('pairs'):
            split_rows(r['pairs'],u,h,fg,ac,base)
        elif op=='compare':
            # A true aperture, revealing different text through the same moving boundary.
            k=S(u,h-.218,h+.225)
            x=2050-2180*k
            y=484 if cap else 540
            if r.get('surfaces'):
                source=self.assets[r['surfaces'][0]+'.img']
                draw(source,960,540,1920,1080,.28,'ffffff',36)
            label(a,960,y,1440,309,fg)
            if u<h:rect(960,y+198,1340*E(u,0,h),4,fg,.36,2)
            if x<1920:
                pane=ac
                rect((x+1930)/2,540,1930-x,1100,pane,1,0)
                ctx.scissor=(max(0,int(x)),0,max(1,1920-max(0,int(x))),1080)
                if r.get('surfaces'):
                    draw(source,960,540,1920,1080,.22,'ffffff',36)
                label(b,960,y,1440,310,contrast(pane))
                ctx.scissor=None
                if 0<x<1920:
                    rect(x,540,8,1080,'ffffff',.9,2)
                    disc(x,y,86,'ffffff')
                    for sign in (-1,1):
                        for j in (-1,1):stroke(x+sign*20,y,x+sign*11,y+j*10,4,'142025')
            if k>.5:
                fg=contrast(ac)
                draw(self.hand,x+47,y+68,100,124,1-S(k,.86,1),'ffffff',34)
            elif x<1919:draw(self.hand,x+47,y+68,100,124,1,'ffffff',34)
        elif op=='trace':
            path=r['path'] or [[.11,.56],[.31,.22],[.45,.51],[.57,.32],[.71,.58],[.88,.19]]
            q=S(u,.008,h+.19)
            pts=[]
            for j in range(81):
                f=q*j/80;x,y=arc(f,path,True)
                pts.append((210+x*1490,125+y*505))
            for j,((x,y),(xx,yy)) in enumerate(zip(pts,pts[1:])):
                v=j/80*q
                stroke(x,y,xx,yy,26+11*sin(10*v),paint(ac,tone,v))
            x,y=pts[-1];p=E(u,h+.12,h+.32)
            theta=-.81+.13*sin(9*q)-.53*p
            scale=(506+36*sin(9*u))
            obj(x-.49*scale*cos(theta)+268*p,y-.49*scale*sin(theta)-229*p,scale,theta,0,1-p)
            kinetic(b,960,727,1370,150,fg,u-h+.02,.29)
        elif op=='flow':
            pieces=[s.strip() for s in a.split('|') if s.strip()][:6] or [a]
            # Independent lanes, then each input accelerates towards a shared vanishing point.
            k=S(u,h-.05,h+.16)
            tx=self.prop(r)
            if r.get('surfaces'):self.surround(r,u,t)
            for j,s in enumerate(pieces):
                f=(j+.5)/len(pieces)
                q=S(u,h-.27+.16*f,h+.052+.16*f)
                if q>=1:continue
                x=mix(549,1260,q);y=mix(450+704*(f-.5),451,q)
                draw(blank,x,y,780*(1-q),120*(1-q),.15*(1-q),ac,5)
                label(s,x,y,651*(1-q),min(123,567/len(pieces))*(1-q),fg,1-q,-.077*(f-.5),q*.85)
                dot(mix(875,1180,q),y,115,30,ac,q*(1-q))
            if r.get('surfaces'):
                tx=self.assets[r['surfaces'][0]+'.img']
                self.photo(tx,1335-901*k,454,(844-215*k)*min(1,tx.width/tx.height),-.17+.15*sin(u*5),.43*cos(2*pi*u),-.15)
            else:obj(1305-877*k,454,541-110*k,-.16+sin(u*5)*.18,.45*cos(2*pi*u))
            kinetic(b,1282,486,924,241,ac,u-h-.099,.225)
        elif op=='scan':
            self.scan(r,u,t,ac,fg)
            if r.get('callout'):
                p=S(u,.025,.16)*(1-S(u,.58,.76))
                rect(960,1048,1940,298,base,p*.94,0)
                label(r['callout'],960,973,1490,73,fg,p)
        elif op=='seal':
            # Single lockup. Give the product name a stable baseline.
            p=E(u,0,.48)
            brand=clean(b)
            tx,w,ht=bounds(brand,1280,199)
            lift=48*S(u,.22,.48) if cap else 0
            self.title(brand,u,fg,paint(fg,ac,.47),960,548-lift,1280,199,True)
            if cap and cap.casefold()!=brand.casefold():
                f=S(u,.29,.51)
                tx,_=word(clean(cap),'r',False)
                sc=min(1230/tx.width,77/tx.height) if self.plan.get('edition')==8 else min(1010/tx.width,58/tx.height)
                draw(tx,960,582+ht*.53+35*(1-f),tx.width*sc,tx.height*sc,f,paint(base,fg,.81))
    def title(self,s,u,ink,tint,x=960,y=540,w=1420,h=213,end=False):
        if not s:return
        text=clean(s)
        f=('e' if text.isascii() else 'n') if end else ('e' if text.isascii() else 'r')
        tx,_=word(text,f,False)
        entrance=E(u+.044,0,.41)
        sc=min(w/tx.width,h/tx.height)*(1+.22*(1-entrance)+(.014 if end else .065)*u)
        U['skyTone'].value=rgb(tint)
        draw(tx,x,y+77*(1-entrance),tx.width*sc,tx.height*sc,1,ink,41,0,.39*(1-entrance),phase=.048+1.32*clamp(u/.32))
    def photo(self,tx,x,y,w,turn=0,tilt=0,pitch=0,alpha=1):
        h=w*tx.height/tx.width
        dot(x+45,y+h*.43,w*1.56,h*.69,'060919',.52*alpha,turn)
        for k in (17,8):
            draw(tx,x+sin(tilt)*k*1.5,y+k,w,h,.5*alpha,'172132',1,turn,tilt,pitch)
        U['cropWindow'].value=(0,0,1,1)
        draw(tx,x,y,w,h,alpha,'ffffff',35,turn,tilt,pitch)
    def gallery(self,ids,u,t,caption):
        txs=[self.assets[name+'.img'] for name in ids]
        n=len(txs)
        v=u*n
        step=min(n-1,int(v));k=S(v-step,.55,.997) if step<n-1 else 0
        offset=step+k
        close=arch(k,.5,.28)
        now=txs[round(offset)]
        draw(now,960,540,1920,1080,.64,'ffffff',36)
        for j in sorted(range(n),key=lambda j:-abs(j-offset)):
            tx=txs[j];dx=j-offset
            if abs(dx)>1.4:continue
            scale=(1-.154*abs(dx))*(1-.166*close)
            if step==0:scale*=.76+.24*E(u,0,.197)
            if j==n-1:scale*=1+.41*S(u,.863,1.)
            x=960+dx*1565
            y=(459 if caption else 540)+139*abs(dx)+76*sin(pi*k)
            w=min(1640,852*tx.width/tx.height)*scale
            self.photo(tx,x,y,w,.068*dx-.092*sin(pi*k),-.65*dx,.25*(1-u))
    def surround(self,r,u,t):
        # Moving photographic detail beyond the focal plane.
        ids=r.get('surfaces',[])
        if not ids:return
        tx=self.assets[ids[0]+'.img']
        draw(tx,960,540,1920,1080,.18,'ffffff',36)
        for j in range(6):
            a=j*2*pi/6+.384*u+.2
            x=960+cos(a)*(1370+105*sin(3*u))
            y=526+sin(a)*800
            sample=self.assets[ids[j%len(ids)]+'.img']
            self.photo(sample,x,y,708,.21*sin(a+u),-.57*cos(a),.26,.82)
    def footage(self,name,u,duration,offset):
        timing=self.library[name]['footage']
        if name not in self.clips:
            self.clips[name]=[zipfile.ZipFile(self.folder/(name+'.clip')),None,-1]
        clip,tx,index=self.clips[name]
        stamp=(offset+u*duration)%timing['duration']
        target=max(0,bisect_right(timing['times'],stamp)-1)
        if target!=index:
            with Image.open(io.BytesIO(clip.read(str(target)+'.jpg'))) as source:
                if source.width*source.height>2300000:raise ValueError('Oversized frame')
                frame=source.convert('RGBA')
            if tx is None:tx=make(frame)
            else:
                tx.write(frame.tobytes())
                tx.build_mipmaps()
            self.clips[name][1:]=tx,target
        return tx
    def detail(self,asset,layout,r,u,stamp,accent,ink):
        name=r['a'];seg=r['segment']
        kind,region,detail=layout
        timing=asset['footage'];times=timing['times'][1::2];acts=asset['actions']
        archive,_,frame=self.clips[name]
        def texture(box):
            key=(name,frame,box)
            if key not in self.inserts:
                with Image.open(io.BytesIO(archive.read(str(frame)+'.jpg'))) as im:
                    self.inserts[key]=make(im.crop(box).convert('RGBA'))
            return self.inserts[key]
        def plate(tx,x,y,w,turn=0,tilt=0):
            h=w*tx.height/tx.width
            dot(x,y+.43*h,w*1.5,h*.67,'050818',.43,turn)
            U['cropWindow'].value=(0,0,1,1)
            draw(tx,x,y,w,h,1,'ffffff',35,turn,tilt)
        index=bisect_right(times,stamp)
        latest=acts[max(0,index-1)]
        done=seg in ('result','reveal')
        landing=S(u,0,.62) if seg=='result' else float(done)
        spin=(1-E(u,0,.84)) if seg in ('establish','reveal') else 0
        if seg=='action' and stamp<times[0]:spin*=.2
        sign=-1 if r['camera'] in ('arc','pull') else 1
        breath=sin(u*pi)
        if kind=='split':
            tx=texture(detail)
            cut=S(stamp,times[-1]-.18,times[-1]+.27)
            pop=arch(stamp,times[-1]+.17,.185)
            x=1420-460*landing
            w=min(677,672*tx.width/tx.height)*(1+.088*pop+.096*landing+.06*breath)
            plate(tx,x,542,w,spin*.16*sign,sign*(.47*spin+.15*pop))
            if landing<.99:
                val=latest.get('state') if index else acts[0]['name']
                if not val:val=acts[0]['value']
                self.title(val,clamp((stamp-.15)*1.62),ink,accent,523-1130*landing,505,840,148)
                if index:
                    p=S(stamp,times[0],times[0]+.16)
                    rect(530-1130*landing,634,793*p,4,accent,p*(1-cut),2)
                    label('Enter',520-1130*landing,714-32*pop,450,76,accent,p*(1-.5*cut))
                for n in range(7):
                    t=clamp((stamp-times[-1]+.36-.038*n)/.4)
                    if 0<t<1:disc(909+214*t,544+(n-3)*34*sin(t*pi),13*sin(t*pi),accent)
            return
        if kind=='field':
            # Keep the real field and its connected list together. Magnify just the committed value as the list closes.
            expanded=0<index<len(acts)
            tx=texture(region if expanded else detail)
            w=min(1180+201*landing+46*breath-205*spin, (490 if expanded else 356)*tx.width/tx.height)
            h=w*tx.height/tx.width
            t=S(stamp,times[0]-.32,times[0])
            tt=S(stamp,times[-1]-.05,times[-1]+.34)
            y=495-196*t+242*tt
            if expanded:y+=w*((region[3]-region[1])-(detail[3]-detail[1]))/tx.width*.5
            plate(tx,960,y,w,spin*.08*sign,.35*spin*sign)
            if not done:
                words={'fill':acts[0]['value'],'down':'↓','enter':'Enter'}
                for j,act in enumerate(acts):
                    k=E(stamp,times[j]-.14,times[j]+.16)*(1-S(stamp,timing['duration']-1.4,timing['duration']-1.03))
                    x=960+(j-(len(acts)-1)*.5)*min(252,1360/len(acts))
                    label(words.get(act['op'],act['name']),x,915+50*(1-k),min(212,1270/len(acts)),99,accent if index==j+1 else ink,k)
            return
        tx=texture(region)
        # Preserve exact control geometry and all actual keystrokes, even if labels are not numeric.
        start=E(stamp,.06,.81)
        x=960-372*start
        w=min(974,868*tx.width/tx.height)*(1+.045*breath-.13*spin)
        h=w*tx.height/tx.width
        plate(tx,x,540,w,.095*spin*sign,.36*spin*sign)
        if not done:
            aim=min(len(acts)-1,bisect_right(times,stamp-.11))
            old=acts[aim-1] if aim else dict(x=region[2]/1440,y=region[3]/900)
            a=acts[aim];k=S(stamp,times[aim]-.47,times[aim]-.04)
            cx=x-w/2+(mix(old['x'],a['x'],k)*1440-region[0])*w/tx.width
            cy=540-h/2+(mix(old['y'],a['y'],k)*900-region[1])*h/tx.height
            press=arch(stamp,times[aim],.092);v=clamp((stamp-times[aim])/.42)
            if 0<v<1:draw(blank,cx,cy,72+165*v,72+165*v,.92*(1-v),accent,32)
            draw(self.hand,cx+27,cy+39,74-13*press,93-17*press,start*(1-S(stamp,times[-1]+.16,times[-1]+.45)),'ffffff',34)
        seq=[i for i,a in enumerate(acts) if a['name'] and (i>0 or len(a['name'])<2 or a.get('visible')!=acts[1].get('visible'))]
        for pos,j in enumerate(seq):
            k=E(stamp,times[j]-.04,times[j]+.18)
            width=min(162,794/len(seq));xx=1374+(pos-(len(seq)-1)*.5)*width
            label(acts[j]['name'],xx,540+74*(1-k)-151*landing,width*.85,115,accent if index==j+1 else ink,k)
        if landing>0:
            bx,by,bw,bh=asset['resultBox']
            x0,y0=bx*1440,by*900
            area=(max(region[0],int(x0-720*bw-22)),max(region[1],int(y0-450*bh-19)),min(region[2],int(x0+720*bw+8)),min(region[3],int(y0+450*bh+19)))
            if area[2]>area[0] and area[3]>area[1]:
                tx=texture(area)
                width=min(639,296*tx.width/tx.height)
                # An optical enlargement of the real output, never a generated replacement.
                plate(tx,1374,667,width*max(.02,landing))

    def scan(self,r,u,t,accent,ink):
        idx=next(k for k,s in enumerate(self.rows) if r is s)
        asset=self.library[r['a']];tx=self.assets[asset['name']]
        def linked(k):
            return 0<=k<len(self.rows) and self.rows[k]['op']=='scan' and self.rows[k]['a']==r['a']
        prev=linked(idx-1);nxt=linked(idx+1)
        live=bool(asset.get('footage'))
        if live:
            duration=self.shots[idx]['end']-self.shots[idx]['start']
            if self.plan['studio'].get('version')==3:
                duration=max(.01,asset['footage']['duration']-.015)
            seg=r.get('segment')
            span=duration
            offset=0.
            if seg:
                offset,span={'establish':(0,.5),'action':(.5,duration-1.5),'result':(duration-1.,1.),'reveal':(duration-.68,.65)}[seg]
            tx=self.footage(r['a'],u,span,offset)
            stamp=offset+u*span
            layout=composition(asset) if seg else None
            if layout:return self.detail(asset,layout,r,u,stamp,accent,ink)
        def aims(row):
            return [g for label in row['b'].split(',') for g in asset.get('regions',[]) if g['label']==label][:3]
        full=min(1810,985*tx.width/tx.height)
        rest=(.5,.5,full,.4,.24)
        def focus(g):
            # Prefer a legible macro while preserving neighbouring controls.
            return (g['x'],g['y'],max(full,min(5650,tx.width*4.1,1200/max(.11,g['w']),316/max(.03,g['h']))),g['w'],g['h'])
        def targets(row):
            nodes=[focus(g) for g in aims(row)] if not live else []
            if nodes:return nodes
            if live:return [rest]
            # Never pretend a click was captured. Traverse the image as a photograph.
            if tx.width/tx.height>2.55:
                return [(.24,.5,tx.width/tx.height*883,.4,.5),(.76,.5,tx.width/tx.height*883,.4,.5)]
            if tx.height/tx.width>1.24:
                return [(.5,.29,1340,.6,.3),(.5,.71,1340,.6,.3)]
            loc=asset.get('detail',[.5,.5,.54])
            return [(loc[0],loc[1],min(full*2.45,full/max(.34,loc[2])),.32,.2)]
        points=targets(r)
        head=targets(self.rows[idx-1])[-1] if prev else rest
        keys=[(0,head)]
        for j,p in enumerate(points):
            k=(.31 if len(points)<3 else .225)+.52*j/max(1,len(points)-1)
            keys.extend([(k,p),(min(.89,k+(.34 if len(points)==1 else .10)),p)])
        keys.append((1,points[-1] if nxt else rest))
        for (a,left),(b,right) in zip(keys,keys[1:]):
            if u<=b:break
        f=S(u,a,b);ease=f*f*(3-2*f)
        x,y,w,rw,rh=[mix(m,n,ease) for m,n in zip(left,right)]
        if not live:w*=1+.035*sin(pi*u)**2
        h=w*tx.height/tx.width
        cx=960+max(-max(0,w/2-945),min(max(0,w/2-945),(.5-x)*w))
        cy=540+max(-max(0,h/2-531),min(max(0,h/2-531),(.5-y)*h))
        far=(1-E(u,0,.32)) if not prev else 0
        if not nxt:far+=S(u,.91,1.)*.24
        if live:far=0
        if live and asset.get('actions') and seg:
            # A motion-tracked macro follows the real DOM controls, then settles on the changed area.
            actions=asset['actions']
            xx=[z['x'] for z in actions];yy=[z['y'] for z in actions]
            bx,by,bw,bh=asset.get('actionBox',[*asset.get('changeCenter',[.5,.5]),.12,.1])
            xx.extend([bx-bw*.5,bx+bw*.5]);yy.extend([by-bh*.5,by+bh*.5])
            mx=(max(xx)+min(xx))*.5;my=(max(yy)+min(yy))*.5
            scale=max(1.12,min(3.75,.91/(max(xx)-min(xx)+.145),.87/(max(yy)-min(yy)+.134)))
            fx=mx;fy=my
            gain=(.19+.81*S(u,.01,1)) if seg=='establish' else 1.
            w=full*(1+(scale-1)*gain)
            if seg in ('result','reveal'):
                dx,dy,dw,dh=asset.get('resultBox',[*asset.get('changeCenter',[mx,my]),.15,.12])
                f=S(u,0,.52) if seg=='result' else 1.
                # Keep the origin of edge-aligned input fields visible; zoom into the actual changed pixels.
                fx=mix(mx,dx,f);fy=mix(my,dy,f)
                close=min(4.25,.75/(dw+.09),.68/(dh+.095))
                w=full*mix(scale,max(1.14,close),f)*(1+.045*sin(u*pi))
                if seg=='reveal':w*=1+.16*(1-S(u,0,.85))
            h=w*tx.height/tx.width
            cx=960+max(-max(0,w/2-956),min(max(0,w/2-956),(.5-fx)*w))
            cy=540+max(-max(0,h/2-536),min(max(0,h/2-536),(.5-fy)*h))
        angle=far*(-1 if idx%2 else 1)
        draw(tx,960,540,1920,1080,.55,'ffffff',36)
        self.photo(tx,cx,cy,w,.073*angle,-.37*angle,.23*far)
        if live and asset.get('actions'):
            clicks=asset['actions']
            times=asset['footage']['times'][1::2]
            index=min(len(times)-1,bisect_right(times,stamp-.12))
            target=clicks[index]
            old=clicks[index-1] if index else dict(x=.79,y=.94)
            arrive=times[index]
            s=S(stamp,arrive-.52,arrive-.04)
            x=cx+(mix(old['x'],target['x'],s)-.5)*w
            y=cy+(mix(old['y'],target['y'],s)-.5)*h
            press=arch(stamp,arrive,.088)
            p=clamp((stamp-arrive)/.42)
            if 0<p<1 and target['op']=='click':draw(blank,x,y,58+175*p,58+175*p,.86*(1-p),accent,32)
            pointer=(1-S(stamp,duration-1.25,duration-.9))
            if target['op']!='click':pointer*=1-S(stamp,times[0],times[0]+.31)
            draw(self.hand,x+33,y+44,77-13*press,96-17*press,pointer,'ffffff',34)
        if r['b'] and not live:
            gain=(1 if prev else S(u,.12,.3))*(1 if nxt else 1-S(u,.83,.98))
            U['cropWindow'].value=(x,y,max(.17,rw+.18),max(.11,rh+.089))
            draw(tx,cx,cy,w,h,.70*gain,accent,42,.073*angle,-.37*angle,.23*far,phase=gain)
            xx=cx+(x-.5)*w;yy=cy+(y-.5)*h
            foot=yy+.5*rh*h+18
            if foot<975 and 78<xx<1840:
                rect(xx,foot,min(1060,rw*w+16)*gain,5,accent,gain,2.5)

    def perform(self,r,u,h,base,fg,ac,tone):
        mode=r['mode'];a,b=r['a'],r['b']
        reveal=S(u,h-.08,h+.18)
        # The subject is the actual example. Preserve whitespace and line breaks.
        if mode=='change' and max(len(a),len(b))<28 and '\n' not in a+b:
            transform(a,b,u,h,fg,ac,lambda *args:None,False)
            return
        if mode=='change' and any(sym in b for sym in '┌╭╔┏') and any(sym in b for sym in '┘╯╝┛'):
            # Terminal line-drawing characters share one grid; animating separate centered strings destroys columns.
            header=b.splitlines()[0]
            content=[s.strip(' │┃║') for s in b.splitlines()[1:-1] if s.strip(' │┃║')]
            if content:
                k=E(u,.01,h)
                mx=clamp((u-h+.08)/.41)
                w=max(525,min(1450,len(header)*78))*.5
                height=min(370,len(b.splitlines())*62)
                if mx<.34:label(a,960,540,1160,144,fg,k*(1-S(mx,0,.34)))
                for j,s in enumerate(content):
                    z=S(mx,.04,.52)
                    label(s,960,540+(j-(len(content)-1)*.5)*min(145,1.45*height/len(content)),w*1.62,min(128,1.28*height/len(content)),fg,z,mono=True)
                for side in (-1,1):
                    x=960+w*side
                    for sign in (-1,1):
                        y=540+height*sign
                        if mx>.001:stroke(960,y,960+w*side*E(mx,0,.54),y,9,ac)
                        if mx>.45:stroke(x,y,x,y-sign*height*E(mx,.45,1),9,ac)
                return
        if mode=='trace':
            steps=[v.strip() for v in a.split('|') if v.strip()][:4] or [a]
            cells=len(steps)
            for j,step in enumerate(steps):
                k=E(u,j*.52/cells,j*.52/cells+.22)
                x=222+(j+.5)*1476/cells
                if j:
                    dx=1476/cells
                    stroke(x-dx,470,x-dx+k*dx,470,5,ac,k*.82)
                disc(x,470,29*k,ac)
                dot(x,470,192,175,ac,.75*arch(u,j*.52/cells+.15,.12))
                label(step,x,354+55*(1-k),1400/cells,83,fg,k)
            self.title(b,clamp((u-.47)/.53),fg,ac,960,672,1320,133)
            return
        if mode in ('edit','list'):
            lhs=a.splitlines()[:6];rhs=b.splitlines()[:6]
            nr=max(len(lhs),len(rhs));line=min(160,744/nr)
            for i in range(nr):
                old=lhs[i] if i<len(lhs) else ''
                new=rhs[i] if i<len(rhs) else ''
                y=540+(i-(nr-1)/2)*line
                k=S(u,h-.21+.15*i/nr,h+.15+.15*i/nr)
                rect(960,y+line*.48,1400,2,fg,.14,1)
                if new and new in lhs and new!=old:
                    label(new,960,y+(lhs.index(new)-i)*line*(1-k),1310,line*.55,paint(fg,ac,k))
                elif old==new:label(new,960,y,1310,line*.55,fg)
                else:
                    if old and old not in rhs:label(old,960-94*k,y,1310,line*.55,fg,1-k)
                    label(new,960+188*(1-k),y,1310,line*.55,ac,k)
                    rect(280,y,7,line*.44,ac,sin(pi*k),3)
            return
        if mode=='chat':
            p=E(u,.02,.28)
            def bubble(s,x,y,right,color,k):
                limit=19 if not s.isascii() else 39
                lines=[s[i:i+limit] for i in range(0,len(s),limit)][:3]
                if not lines:return
                w=max(min(1130,word(t,family(t),False)[0].width*66/word(t,family(t),False)[0].height) for t in lines)+124
                x+=(-1 if right else 1)*w*.5
                y+=75*(1-k)
                rect(x,y,w,90*len(lines)+60,color,k,66)
                for m,line in enumerate(lines):
                    label(line,x,y+90*(m-(len(lines)-1)*.5),w-100,66,contrast(color),k)
            bubble(a,1660,475-147*reveal,True,ac,p)
            if reveal<.9:
                for j in range(3):disc(345+j*38,679+12*sin(40*u+j),22,fg,(1-reveal)*S(u,.18,.32))
            bubble(b,260,713,False,fg,reveal)
            label('对话示意' if self.job['request']['language']=='中文' else 'Illustration',960,961,330,37,fg,.69)
            return
        # Borderless terminal with a tracked caret and per-line output. Never flatten a table.
        def wrap(s):
            lines=[]
            for line in s.splitlines():
                limit=41 if line.isascii() else 21
                lines.extend([line[i:i+limit] for i in range(0,len(line),limit)] or [' '])
            return lines[:6]
        inp,out=wrap(a),wrap(b)
        pitch=min(133,765/(len(inp)+len(out)+.45))
        top=540-pitch*(len(inp)-1)*.5-reveal*pitch*(len(out)+.38)*.5
        for j,s in enumerate(inp):
            y=top+j*pitch
            glyphs=positions(s,960,y,1330,pitch*.76,True)
            f=clamp((E(u,.018,h)*len(inp))-j)
            count=round(f*len(glyphs))
            for n,g in enumerate(glyphs[:count]):putchar(g,fg)
            if j==0:
                stroke(186,y-17,204,y,8,ac)
                stroke(186,y+17,204,y,8,ac)
            if 0<f<1 and count:rect(glyphs[count-1][1]+pitch*.26,y,7,pitch*.66,ac,1,2)
        for j,s in enumerate(out):
            k=E(u,h-.01+.12*j/len(out),h+.17+.12*j/len(out))
            y=top+pitch*(len(inp)+.38+j)
            label(s,960,y+49*(1-k),1420,pitch*.66,ac,k,mono=s.isascii())
        rect(960,top+pitch*(len(inp)-.31),1310*reveal,2,fg,.2*reveal,1)
