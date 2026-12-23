"""GPU paint pass over immutable compiled tracks."""
from stage import *
from motion import rect,stroke,cursor
from choreography import artwork
from backend.motion.tracks import span,camera,project,smooth
from PIL import ImageFilter
from studio import buffer
switch=ctx.program(vertex_shader="""#version 330
out vec2 uv;
void main(){uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(uv*2.-1.,0.,1.);}
""",fragment_shader="""#version 330
in vec2 uv; out vec4 col;uniform sampler2D old, fresh;uniform int style;uniform float f;
void main(){
 vec2 d=uv-.5;float pulse=sin(f*3.14159);
 float blend=f;
 vec2 a=uv,b=uv;
 if(style==1){blend=smoothstep(.97*uv.x-.1,.97*uv.x+.1,f*1.2-.1);a.x+=f*.31;b.x-=(1.-f)*.32;}
 if(style==2){blend=smoothstep(length(d)-.09,length(d)+.09,.91*f-.1);b=d*(.71+.29*f)+.5;}
 if(style==3){blend=smoothstep(.2,.84,f);a=d*(1.-f*.49)+.5;b=d*(.72+.28*f)+.5;}
 if(style==5){blend=smoothstep(uv.x-.03,uv.x+.03,1.08*f-.04);}
 if(style==7){blend=smoothstep(.18,.82,f);a=d*(1.+.42*f)+.5;b=d*(1.33-.33*f)+.5;}
 vec3 sum=vec3(0);
 for(int i=0;i<11;i++){
   float k=float(i)/10.-.5;
   vec2 offset=(style==6||style==5)?vec2(0.):(style==1?vec2(.12,0):.16*d)*pulse*k;
   sum+=mix(texture(old,a+offset).rgb,texture(fresh,b+offset).rgb,blend);
 }
 col=vec4(sum/11.+(style==4?.55:.04)*pulse,1.);
}""")
switch['old']=0;switch['fresh']=1
blendquad=ctx.vertex_array(switch,[])

import re
STYLE=['silk','paper','halo','beam','studio','night','mesh']
def painted(ops):
    im=Image.new('RGBA',(900,900));d=ImageDraw.Draw(im)
    for kind,c,*v in ops:
        p=[9*i for i in v]
        if kind=='polygon':d.polygon(p,'#'+c)
        elif kind=='line':
            radius=max(1,round(p.pop())) if len(p)%2 else 26
            d.line(p,'#'+c,width=radius,joint='curve')
            for x,y in (p[:2],p[-2:]):
                r=radius/2;d.ellipse((x-r,y-r,x+r,y+r),'#'+c)
        else:
            radius=p[4] if len(p)>4 else 48
            x,y,u,v=p[:4];p=(min(x,u),min(y,v),max(x,u),max(y,v))
            if kind=='round':d.rounded_rectangle(p,radius,'#'+c)
            elif kind=='ellipse':d.ellipse(p,'#'+c)
            else:d.rectangle(p,'#'+c)
    extent=im.getbbox()
    if extent:im=im.crop(extent)
    return make(im)
@functools.lru_cache(52)
def model(k,label,c):
    w=630;h={'parcel':900,'sheet':815,'folder':466,'key':505,'arrow':420}[k]
    im=Image.new('RGBA',(w,h));d=ImageDraw.Draw(im)
    ink='#'+c
    bright=sum(rgb(c))>1.75
    dark='#152332' if bright else '#fffbee'
    if k=='arrow':
        d.line([42,206,580,206],ink,58)
        d.line([393,31,576,209,390,387],ink,58,joint='curve')
        return make(im)
    if k=='folder':
        d.rounded_rectangle([0,0,337,222],49,ink)
        d.rounded_rectangle([0,65,w,h],42,ink)
        d.rounded_rectangle([31,83,w-42,h-106],17,'#efece5')
        d.rounded_rectangle([0,126,w,h],47,ink)
        d.line([37,135,590,135],'#ffffff',6)
    if k=='key':
        d.rounded_rectangle([0,16,629,h-1],93,'#555566')
        d.rounded_rectangle([0,0,629,h-34],89,ink)
        d.rounded_rectangle([12,11,617,h-45],77,outline=dark,width=3)
    if k=='sheet':
        d.rounded_rectangle([0,0,w-1,h-1],34,'#fffef9')
        d.rounded_rectangle([32,29,596,269],25,ink)
        for j,b in enumerate([408,481,284,456,360,269]):
            d.rounded_rectangle([50,342+j*56,b,363+j*56],9,'#bcc3c5')
        d.line([52,730,573,730],ink,9)
    if k=='parcel':
        d.rectangle([0,0,w,h],ink)
        d.rectangle([0,0,w,69],dark)
        d.ellipse([70,391,560,881],dark)
        d.ellipse([167,482,465,782],ink)
        for i in range(5):d.line([22,870-i*12,w,824-i*18],dark,3)
    if label!='-':
        ft=font('e' if label.isascii() else 'n',min(175,int(526/max(1,len(label)*(.64 if label.isascii() else 1)))))
        d.text((315,{'folder':290,'parcel':224,'sheet':141,'key':229}[k]),label,font=ft,anchor='mm',fill=dark)
    return make(im)
class Compositor:
    def __init__(self,job,assets,line,lines):
        p=job['plan'];self.ir=p['motion'];self.tex=assets;self.meta={a['name'].split('.')[0]:a for a in job['repo']['media']}
        self.matte=buffer(),buffer()
        self.ink={k:painted(v) for k,v in self.ir['ink'].items()}
        self.sym=artwork(p['symbol'])[0] if p.get('symbol') else None
        self.shapes={};self.l=line
        self.guides={};self.ordinals={};self.clauses=' '.join(s['headline'] for s in p['shots'])+' '+job.get('brief',{}).get('promise','')
        # Brief-independent text for renderer jobs that only carry the plan.
        self.clauses+=' '+p.get('promise','')
        self.sections=[c[0] for c in self.ir.get('cuts',[])]+[self.ir['duration']]
        for node in self.ir['nodes']:
            k=node['kind'];val=node['label'];tx=None;focus=None
            if k in ('photo','focus','prism'):
                name,_,r=val.partition('@');tx=assets[name+'.img']
                focus=next((i for i in self.meta[name]['regions'] if i['label']==r),None)
                if k!='prism' and self.ir.get('cuts'):
                    times=self.ordinals.get(name,0);self.ordinals[name]=times+1
                    regions=self.meta[name]['regions']
                    def rating(reg):
                        text=re.sub(r'[^a-zA-Z一-鿿]','',reg.get('text','')).lower()
                        source=self.clauses.lower()
                        if len(text)<2:return 0
                        return int(text in source)*6+sum(1 for i in range(len(text)-1) if text[i:i+2] in source)
                    ranked=sorted([g for g in regions if rating(g)],key=rating,reverse=True)
                    if focus:ranked=[focus]+[r for r in ranked if r!=focus]
                    if ranked:
                        pivot=(times*2)%len(ranked)
                        marks=(ranked[pivot:]+ranked[:pivot])[:2]
                        self.guides[node['id']]=(times,marks)
            if k=='ink':tx=self.ink[val]
            if k in ('sheet','folder','key','arrow','parcel'):tx=model(k,val,node['color'])
            if k=='mark':tx=self.ink.get(val,self.sym)
            if k=='pin':tx=cursor()
            self.shapes[node['id']]=(tx,focus)
        self.paths=[]
        for key,c,w,s,e,until,*member in self.ir.get('trails',[]):
            obj=next(n for n in self.ir['nodes'] if n['id']==key)
            path=[]
            for j in range(65):
                u=mix(s,e,j/64)
                points=list(project(u,obj,camera(u,self.ir),obj.get('aspect',1)))
                pt=points[member[0] if member else 0] if len(points)==obj['n'] else None
                if pt:path.append((u,pt[0],pt[1]))
            self.paths.append((s,until,c,w,path))
    def environment(self,t,cam):
        world=self.ir['world'];a,b,_=span(t,world)
        prev=world[max(0,world.index(a)-1)]
        p=1 if self.ir.get('cuts') and any(c[0]==a[0] for c in self.ir['cuts']) else S(t,a[0],a[0]+.42)
        fade=lambda i:tuple(mix(x,y,p) for x,y in zip(rgb(prev[i]),rgb(a[i])))
        U['beat'].value=t;U['weather'].value=STYLE.index(a[3]);U['skyTone'].value=fade(2)
        self.ground=fade(1)
        U['drift'].value=((cam[0]-960)/3200,(cam[1]-540)/3200)
        U['phase'].value=(t-a[0])
        U['energy'].value=max((max(0,1-abs(t-e['time'])/.35)**2 for e in self.ir['sounds']),default=0.)
        # No per-frame RGB cache for interpolated gradients.
        U['box'].value=960,540,W,H;U['pose'].value=0,0,0;U['tint'].value=fade(1)
        U['mode'].value=30;U['alpha'].value=1;blank.use();quad.render(vertices=3)
    def paint(self,t,node,pos,tx,r):
        x,y,w,rot,a,z,yaw=pos;rot=radians(rot);yaw=radians(yaw)
        k=node['kind'];s=node['label'];c=node['color']
        if k in ('type','mono','count'):
            if k=='count':
                keys=node['keys'];val,end=map(int,s.split(':'))
                s=str(round(mix(val,end,E(t,keys[0][0],keys[-1][0]))))
            s=re.sub('[\u200b-\u200f\ufe0f]','',s) or '·'
            f='m' if k=='mono' and s.isascii() else 'e' if s.isascii() else 'n'
            txt,N=word(s,f,False)
            if node.get('typography','').startswith('subtitle'):w=min(w,txt.width*73/N)
            if node.get('typography')=='brand':w=min(w,txt.width*210/N)
            h=min(780,w*txt.height/txt.width);w=h*txt.width/txt.height
            first=node['keys'][0][0]
            typography=node.get('typography','')
            if typography=='brand':
                u=clamp((t-first)/(node['keys'][-1][0]-first))
                w*=1.0+.33*(1.-E(u,0,.36))+.12*S(u,.48,1)
                y+=154*(1-S(u,.05,.29))
            if typography.startswith('subtitle') and typography[-1:].isdigit():
                first+=(node['keys'][-1][0]-first)*(.22+.17*int(typography[-1]))
                if t<first:return
                y+=52*(1-E(t,first,first+.61))
            if k=='type' and first>0:
                reveal=E(t,first,first+.36)
                y+=min(76,h*.37)*(1.-reveal)
                yaw+=.27*(1.-reveal)
                a*=.22+.78*reveal
            # Avoid cutting settled copy on camera moves. Respect intentionally offstage entrances.
            if -50<x<1970 and -50<y<1130 and w>25:
                fit=min(1.,1720/w,858/h)
                w*=fit;h*=fit
                x=max(84+w/2,min(1836-w/2,x));y=max(60+h/2,min(1020-h/2,y))
            lum=lambda v:.2126*v[0]+.7152*v[1]+.0722*v[2]
            if abs(lum(rgb(c))-lum(self.ground))<.415:
                c='fffaf1' if lum(self.ground)<.52 else '0e1422'
            dark=sum(rgb(c))<1.62
            # Soft edge contrast when the label travels over a photo.
            if k=='count':
                for dx,dy in ((0,3),(3,0),(-3,0),(0,-3)):
                    draw(txt,x+dx,y+dy,w,h,a*.86,'ffffff' if dark else '14232a',1,rot,yaw)
            if node['id'] in self.onphoto and not node.get('typography'):
                c='fcfdfc' if dark else '12191e'
                dot(x,y,w*2.2,h*3.1,'111724' if dark else 'faffff',.92*a,rot)
                dark=not dark
                for dx,dy in ((0,2),(2,0),(-2,0),(0,-2)):
                    draw(txt,x+dx,y+dy,w,h,a*.42,'ffffff' if dark else '14232a',1,rot,yaw)
            if first>0 and k in ('type','mono') and len(s)>2 and not node.get('typography'):
                life=node['keys'][-1][0]-first
                span=min(.55 if k=='type' else .42,life*.28)
                if t<first+span:
                    draw(txt,x,y,w,h,a,c,25,rot,yaw,phase=clamp((t-first)/span))
                    return
            draw(txt,x,y+4,w,h,a*.12,'0c1019',1,rot,yaw)
            if node.get('typography') and len(s)>2:
                # A single moving light sweeps the outline, timed to the entrance.
                advance=E(t,first-.055,first+.54)
                draw(txt,x,y,w,h,a,c,23,rot,yaw,phase=advance*1.04)
            else:draw(txt,x,y,w,h,a,c,1,rot,yaw)
            return
        if k=='bar':rect(x,y,w,max(3,w*.016),c,a,w*.008,rot);return
        if k=='disc':rect(x,y,w,w,c,a,w/2);return
        if k=='ring':draw(blank,x,y,w,w,a,c,32,rot,yaw);return
        if k in ('orb','gem') or tx is None:
            dot(x+w*.08,y+w*.39,1.6*w,.64*w,'071328',a*.46)
            draw(blank,x,y,w,w,a,c,31,rot,yaw,phase=int(k=='gem'));return
        h=w*tx.height/tx.width
        if k in ('ink','sheet','folder','key','mark') and node.get('n',1)==1 and h>800 and tx.height>tx.width:
            fit=min(1,800/max(1,h))
            h*=fit;w*=fit
        if k in ('photo','focus'):
            if self.ir.get('cuts') and node['id'] in self.guides:
                return self.detail(t,node,tx,x,y,w,rot,a,yaw)
            if r:
                dx=(.5-r['x'])*w;dy=(.5-r['y'])*h
                x+=max(-max(0,w/2-873),min(max(0,w/2-873),dx))
                y+=max(-max(0,h/2-463),min(max(0,h/2-463),dy))
            panel_color='293040'
            dot(x,y+52,w*1.56,h*1.62,'060911',a*.39)
            draw(tx,x,y,w,h,a,panel_color,13,rot,yaw,phase=min(40,w*.022))
            if r and abs(rot)<.03 and abs(yaw)<.13:
                fx=x+(r['x']-.5)*w;fy=y+(r['y']-.5)*h
                length=min(804,max(46,w*r.get('w',.05)+20))
                g=E(t,node['keys'][0][0],node['keys'][0][0]+.6)
                rect(fx,fy+h*r.get('h',.022)*.68+7,length*g,6,'1671ef' if c=='FFFFFF' else c,a*g,3)
            return
        if x+w<0 or y+h<0 or x-w>1920 or y-h>1080:return
        if k in ('prism','parcel'):
            dot(x+w*.02,y+h*.439,w*1.62,w*.56,'070819',a*.38)
            draw(tx,x,y,w,h,a,c,33,rot,yaw,phase=x*.002)
        else:
            if w>95:
                dot(x+w*.028,y+h*.4,1.32*w,.72*h,'0b101b',.43*a,rot)
                for dist in (10,7,4):
                    draw(tx,x+sin(yaw)*dist*1.8,y+dist,w,h,.52*a,'181e26',1,rot,yaw)
            draw(tx,x+min(11,w*.023),y+min(18,h*.047),w,h,.23*a,'0b0a0a',1,rot,yaw)
            draw(tx,x,y,w,h,a,c,34,rot,yaw,phase=x*.001)
    def detail(self,t,n,tx,x,y,w,rot,a,yaw):
        keys=n['keys'];u=clamp((t-keys[0][0])/(keys[-1][0]-keys[0][0]))
        ordinal,marks=self.guides[n['id']]
        j=S(u,.42,.67)
        into=S(u,.09,.30) if ordinal==0 else 1
        if ordinal:into*=1-S(u,.79,1)
        factor=mix(1.,2.78+.24*sin(3.14*u),into)
        vw=min(1730,max(1240,w)+410*into);vh=707
        base=min(1.,vw/vh*tx.height/tx.width)
        uw=base/factor;uh=min(1.,vh/vw*tx.width/tx.height)*1./factor
        def get(name,length):
            f=mix(marks[0][name],marks[-1][name],j)
            return max(0,min(1-length,mix(.5,f,into)-length*.5))
        ux=get('x',uw);uy=get('y',uh)
        cx=960;cy=653
        dot(cx,cy+46,1.58*vw,1.69*vh,'040917',.49*a)
        U['cropWindow'].value=ux,uy,uw,uh
        draw(tx,cx,cy,vw,vh,a,I,35)
        for m,power in [(marks[0],1-j),(marks[-1],j)]:
            g=a*power*into
            if g<.05:continue
            X=cx+((m['x']-ux)/uw-.5)*vw;Y=cy+((m['y']-uy)/uh-.5)*vh
            width=min(810,m.get('w',.09)*vw/uw+34)
            if abs(X-cx)<vw*.47 and abs(Y-cy)<vh*.44:
                rect(X,Y+.69*m.get('h',.02)*vh/uh+12,width*g,6,'1484ef',g,3)
    def frame(self,t):
        cuts=self.ir.get('cuts',[])
        for at,kind in cuts:
            if kind!='cut' and at>.02 and at-.15<t<at+.15:
                f=S(t,at-.15,at+.15)
                for target,sample in zip(self.matte,[min(t,at-.002),max(t,at+.002)]):
                    target.use();self.paint_scene(sample)
                fb.use()
                for slot,buf in enumerate(self.matte):buf.color_attachments[0].use(slot)
                switch['style'].value={'whip':1,'iris':2,'push':3,'flash':4,'wipe':5,'match':6,'pull':7}[kind]
                switch['f'].value=f;blendquad.render(vertices=3)
                return
        fb.use();self.paint_scene(t)
    def paint_scene(self,t):
        cam=camera(t,self.ir);self.environment(t,cam)
        paint=[];pos={};self.onphoto=set();photos=[]
        for n in self.ir['nodes']:
            if self.ir.get('cuts') and n['keys'][-1][0]<=t:continue
            tx,r=self.shapes[n['id']]
            ratio=tx.height/tx.width if tx else 1
            parts=list(project(t,n,cam,ratio))
            for i,q in enumerate(parts):pos[n['id']+'_'+str(i)]=q
            parts.sort(key=lambda x:-x[5])
            if parts:
                pos[n['id']]=parts[0]
                x,y,w,_,a,*_=parts[0]
                if n['kind'] in ('photo','focus') and a>.18:photos.append((x,y,w,w*ratio))
                if n['kind'] in ('type','mono','count') and any(abs(x-X)<(w+W)/2 and abs(y-Y)<H/2+50 for X,Y,W,H in photos):self.onphoto.add(n['id'])
                paint.extend((n,q,tx,r) for q in parts)
        for s,end,c,w,path in self.paths:
            if not s<=t<end:continue
            for (a,x,y),(b,X,Y) in zip(path,path[1:]):
                if t<=a:break
                k=clamp((t-a)/(b-a))
                stroke(x,y,mix(x,X,k),mix(y,Y,k),w,c,1.)
        for left,right,c,s,e,weight in self.ir['links']:
            if s<=t<e and left in pos and right in pos:
                x,y=pos[left][:2];u,v=pos[right][:2]
                g=E(t,s,min(s+.56,e));stroke(x,y,mix(x,u,g),mix(y,v,g),weight,c,g)
        for n,q,tx,r in paint:
            self.paint(t,n,q,tx,r)
            if n.get('attached'):
                x,y,w,rot,a,*_=q
                self.l(n['attached'],x,y,w*.11,w*.82,n['color'],a,rot=radians(rot))
