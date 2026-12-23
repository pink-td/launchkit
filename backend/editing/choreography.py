"""Animate director-authored vector layers and camera tracks over a real image."""
from stage import *
from motion import rect,disc
from PIL import ImageFilter,ImageChops
from backend.direction.objects import Symbol

def artwork(data):
    spec=Symbol.model_validate(data)
    im=Image.new('RGBA',(1200,1200))
    pen=ImageDraw.Draw(im)
    for op,x,y,a,b,c in spec.layers:
        x,y,a,b=[12*v for v in (x,y,a,b)]
        bounds=(x-a/2,y-b/2,x+a/2,y+b/2)
        if op=='ellipse':pen.ellipse(bounds,c)
        elif op=='round':pen.rounded_rectangle(bounds,min(a,b)*.19,c)
        elif op=='rect':pen.rectangle(bounds,c)
        else:
            pen.line((x,y,a,b),fill=c,width=37)
            for u,v in [(x,y),(a,b)]:pen.ellipse((u-17,v-17,u+17,v+17),c)
    im=im.crop(im.getbbox())
    im.thumbnail((1050,1050),Image.Resampling.LANCZOS)
    layer=Image.new('RGBA',(1200,1200))
    layer.paste(im,((1200-im.width)//2,(1200-im.height)//2))
    alpha=layer.getchannel('A')
    d=alpha.filter(ImageFilter.GaussianBlur(10))
    # A paper cut edge and soft contact shadow, both derived from the actual drawing.
    rim=ImageChops.subtract(alpha,ImageChops.offset(d,2,10))
    layer.paste((255,255,255),mask=rim.point(lambda x:round(x*.33)))
    layer.putalpha(alpha)
    shadow=Image.new('RGBA',layer.size,'white');shadow.putalpha(alpha.filter(ImageFilter.GaussianBlur(29)))
    return make(layer),make(shadow)

def prop(self,x,y,w,a=1,rot=0,yaw=0):
    if w<2 or a<=0 or not self.art:return
    shape,shadow=self.art
    draw(shadow,x+w*.038,y+w*.074,w,w,a*.26,'130e0c',1,rot,yaw)
    draw(shape,x,y+w*.014,w,w,.69*a,'161719',1,rot,yaw)
    draw(shape,x,y,w,w,a,I,4,rot,yaw)

def kinetic(self,s,u,cover=False,backdrop=False):
    f=s.get('formation','off');a=s['items']
    t=self.t;k=E(u,-.08,.36);ease=S(u,.12,.74)
    if backdrop:
        # Keep the reading axis clear, move the same drawing behind the subject.
        if f=='off':return
        for i in range(1 if f=='solo' else 8):
            r=t*.34+i*2.4
            x,y=960+cos(r)*1010,540+sin(r)*585
            w=143+48*sin(i+t)
            if f=='field':x,y=(i%2)*1750+85,((i//2)*315+53*t)%1260-90
            if f=='stream':x,y=((i*267+t*342)%2340)-210,531+455*cos(i)
            if f=='collect':x,y=960+(x-960)*(1-ease),540+(y-540)*(1-ease)
            prop(self,x,y,w,k*.35*(1-ease if f=='collect' else 1),sin(r)*.29)
        return
    if cover:
        k=E(u,-.06,.53)
        for i in range(8):
            r=i*pi/4+t*.32
            prop(self,1330+cos(r)*564,505+sin(r)*530,155+64*sin(i+u),.54*k,.43*sin(r),.29)
        prop(self,960+371*k,520,1870-1190*k,1,-.56+.72*k,.58*(1-k))
        self.l(self.name,550,253,62,770,self.hot,E(u,.08,.32),f='m')
        hook=self.p['hook']
        if len(hook)>8:
            import re
            p=re.split('，|, |。|！|？',hook,maxsplit=1)
            if len(p)<2 or not p[1]:
                split=min(range(1,len(hook)),key=lambda i:abs(i-len(hook)*.5)+20*int(hook[i].isascii() and hook[i-1].isascii() and hook[i]!=' '))
                p=[hook[:split],hook[split:]]
        else:p=[hook]
        for j,st in enumerate(p):
            g=E(u,.08+j*.075,.45+j*.075)
            self.l(st,554,546+172*j+90*(1-g),145,875,self.ink if not j else self.hot,g,22,pitch=.6*(1-g))
        return
    if f=='mask':
        # Tile the actual object through a distance-independent text aperture.
        mask=a[0][:24];tx,_=word(mask,'e' if mask.isascii() else 'n',False)
        w=min(1620,553*tx.width/tx.height);h=w*tx.height/tx.width
        shape=self.art[0]
        shape.use(1);U['pattern'].value=1
        draw(tx,960,546,w*(1+.53*(1-k)),h*(1+.53*(1-k)),k,self.ink,24,phase=S(u,.21,.72))
    else:
        left=s['layout'] in ('split','duet','column','ledger','steps','cascade')
        cx=601 if left else 960
        cy=557 if left else 461
        if f in ('solo','off'):
            prop(self,cx,cy+42*sin(t*1.7),642*k,1,-.25+.36*ease,.72*(1-k))
        for i in range({'orbit':13,'field':24,'stream':16,'collect':20}.get(f,0)):
            j=i%6;z=i//6
            if f=='field':
                g=E(u,-.1+i*.014,.19+i*.014)
                sz=135 if left else 170
                x=cx+(j-2.5)*sz*1.11
                y=cy+(z-1.5)*sz*.96-751*(1-g)
                prop(self,x,y,sz*g,g,.09*sin(i+t*2))
            elif f=='orbit':
                r=t*.73+i*2*pi/13
                prop(self,cx+cos(r)*(357 if left else 531),cy+sin(r)*189,175+78*sin(r),k,r*.19,sin(r))
            elif f=='collect':
                r=i*2.4+u*1.8
                h=S(u,.06+.013*i,.54+.009*i)
                prop(self,cx+cos(r)*943*(1-h),cy+sin(r)*682*(1-h),138*(1-h),1-h,r)
            elif f=='stream':
                r=((i*.237+u*.88)%1)
                prop(self,cx+(r-.5)*(898 if left else 1860),cy+sin(r*6.28+i)*153,114+95*r,sin(r*pi)**.5,.52*cos(r*5))
        if f in ('collect','orbit'):prop(self,cx,cy,431*(ease if f=='collect' else k),1,.11*sin(t*3))
        self.l(a[0],1427 if left else 960,514 if left else 881,140 if left else 96,708 if left else 1550,self.hot,E(u,.074,.32),22)
    if s.get('caption','title')!='none':
        self.l(s['headline'],960,145,73,1520,self.ink,k)
    if len(a)>1 and f=='mask':self.l(a[1],960,916,66,1530,self.hot,E(u,.43,.63))

def evidence(self,s,u,i):
    tx=self.assets[s['asset']]
    region=next((r for r in self.meta.get(s['asset'],{}).get('regions',[]) if r['label']==s['target']),None)
    # Follow a detected landmark; never infer a click or a new UI state.
    v=1-E(u,-.01,.23)
    focus=S(u,.14,.59)*(1-.35*S(u,.86,1.))
    if s['motion']=='pull':focus=1-S(u,.11,.85)
    if s['motion']=='still':focus=.46
    if not region:focus*=.24
    fx=region['x'] if region else .5;fy=region['y'] if region else .5
    ar=tx.width/tx.height
    if ar>1.25:
        base=min(1730,883*ar)
    else:base=869*ar
    w=base*(1-.21*v+focus*1.82);h=w/ar
    x=960+max(-max(0,w/2-924),min(max(0,w/2-924),(0.5-fx)*w))*focus
    y=536+max(-max(0,h/2-483),min(max(0,h/2-483),(.48-fy)*h))*focus
    dx=x+(fx-.5)*w;dy=y+(fy-.5)*h
    rot=-.065*v;yaw=.43*v
    dot(x+20,y+53,1.33*w,1.6*h,'090712',.42)
    draw(tx,x,y,w,h,1,I,13,rot,yaw,0,phase=26)
    if region:
        curve=S(u,.4,.62)
        linew=min(718,max(86,w*region.get('w',.047)+23))
        rect(dx,dy+h*region.get('h',.02)*.77+7,linew*curve,6,self.hot,curve,3)
    if s.get('caption','title')!='none':
        g=E(u,.015,.22)
        low=s.get('caption','title')!='title'
        if region and .37<u and (dy>805 if low else dy<250):low=not low
        yy=924 if low else 158
        tw=min(1440,max(531,112+sum(38 if c.isascii() else 68 for c in s['headline'])))
        rect(960,yy+36*(1-g),tw,112,'101315',g*.945,57)
        self.l(s['headline'],960,yy+36*(1-g),62,tw-91,'ffffff',g)
    if s.get('formation','off')!='off':
        g=E(u,-.03,.22)*(1-S(u,.48,.82))
        right=not region or fx<.5
        prop(self,(1615 if right else 311)+(1-g)*(497 if right else -497),685-139*S(u,.17,.61),375*g,g,.28*sin(u*5))

