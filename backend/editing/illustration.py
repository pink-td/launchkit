"""Render director-authored vector pieces in a layered, lit scene."""
from stage import *
from motion import stroke

@functools.lru_cache(1)
def marks():return json.loads(Path('lucide.json').read_text('utf8'))

def medallion(dr,size,name,ink,style):
    # Use clean source silhouettes instead of asking a model to approximate curves.
    col=np.array(list(bytes.fromhex(ink)),dtype=float)
    chrome=style=='chrome'
    white=style=='disc'
    if white:
        if col.mean()>193:col*=.77
        for k in range(0,size//2):
            u=1-k/(size/2)
            f=.67+.33*(1-u*u)+.25*exp(-((u-.94)*53)**2)
            spec=78*exp(-((u-.981)*64)**2)+50*exp(-((u-.83)*19)**2)
            dr.ellipse((k,k,size-k-1,size-k-1),outline=tuple(np.clip(f*col+spec,0,255).astype(int)),width=3)
    glyph=Image.new('L',(size,size))
    artist=ImageDraw.Draw(glyph)
    b=.685 if white else 1.
    thickness=int(size*b*(.077 if white else .093))
    for coords in marks()[name]:
        points=[((x/240-.5)*size*b+size*.5,(y/240-.5)*size*b+size*.5) for x,y in zip(coords[::2],coords[1::2])]
        if not points:continue
        if len(points)>1:artist.line(points,fill=255,width=thickness,joint='curve')
        d=thickness*.5
        for x,y in (points[0],points[-1]):artist.ellipse((x-d,y-d,x+d,y+d),fill=255)
    y,x=np.mgrid[0:size,0:size]/size
    q=y+.26*x+.06*np.sin(x*7)
    shade=.69+.32*(1-y)+.32*np.exp(-((q-.35)*6)**2)
    shine=74*np.exp(-((q-.47)*16)**2)+40*np.exp(-((q-.88)*15)**2)
    if white:col=np.array([250,251,255])
    if chrome:
        col=np.array([198,211,235])
        shade+=.34*np.sin(q*19)-.33*np.exp(-((q-.64)*14)**2)
    layer=Image.fromarray(np.clip(shade[:,:,None]*col+shine[:,:,None],0,255).astype('uint8'))
    if white:dr.bitmap((1,6),glyph,fill='#191e3499')
    return layer,glyph

def render_piece(layers,colors):
    inks=[*colors,'fafbff','151927']
    N=768
    base=Image.new('RGBA',(N,N))
    dr=ImageDraw.Draw(base)
    for typ,ink,*v in layers:
        c='#'+(inks[int(ink)] if len(ink)==1 else ink)
        if typ=='mark':
            layer,mask=medallion(dr,N,v[0],c[1:],v[1])
            base.paste(layer,(0,0),mask)
            break
        p=[int(round(z*N/100)) for z in v]
        if typ in ('rect','oval'):
            x,y,w,h=p[:4]
            if w<=0 or h<=0:continue
            if typ=='rect':dr.rounded_rectangle((x,y,x+w,y+h),max(0,min(w//2,h//2,p[4])),fill=c)
            else:dr.ellipse((x,y,x+w,y+h),fill=c)
        elif typ=='circle':
            x,y,r=p
            if r>0:dr.ellipse((x-r,y-r,x+r,y+r),fill=c)
        elif typ=='ring':
            w,x,y,r=p
            if r>0:dr.ellipse((x-r,y-r,x+r,y+r),outline=c,width=max(1,min(w,r)))
        elif typ=='line':
            d=max(1,min(N//4,p[0]));r=d//2
            dr.line(p[1:],fill=c,width=d,joint='curve')
            for x,y in zip(p[1::2],p[2::2]):dr.ellipse((x-r,y-r,x+r,y+r),fill=c)
        else:dr.polygon(p,fill=c)
    bb=base.getbbox()
    if not bb:raise ValueError('插画轮廓为空')
    base=base.crop(bb)
    base.thumbnail((790,790))
    if min(base.size)<12:base=base.resize(tuple(max(12,n) for n in base.size))
    # Extruded, satin finish. Keep marks inside the alpha silhouette.
    rgba=np.asarray(base,dtype=np.float32)
    a=np.pad(rgba[:,:,3]>100,1)
    d=distance_transform_edt(a)[1:-1,1:-1].astype('f')
    r=max(4,min(base.size)*.049)
    height=gaussian_filter(np.sqrt(np.clip(d/r,0,1)),2.4)
    dy,dx=np.gradient(height)
    y,x=np.mgrid[0:base.height,0:base.width].astype('f')
    x/=base.width;y/=base.height
    light=np.clip((dy+.78*dx)*r,-1.,1.)
    glaze=np.exp(-((y+.42*x-.31)*3.1)**2)
    spec=np.maximum(0,light)**2
    rgba[:,:,:3]=np.clip(rgba[:,:,:3]*(.79+.22*(1-y)+.09*glaze+.17*light)[:,:,None]+(10*glaze+93*spec+17*np.exp(-d/4))[:,:,None],0,255)
    return make(Image.fromarray(rgba.astype('uint8')))

def pose(keys,t):
    if t<=keys[0][0]:return keys[0][1:]
    for a,b in zip(keys,keys[1:]):
        if t<=b[0]:
            v=(t-a[0])/(b[0]-a[0])
            u=v*v*(3-2*v)
            return [x+(y-x)*u for x,y in zip(a[1:],b[1:])]
    return keys[-1][1:]

def block(poses):
    # Separate competing silhouettes smoothly. Tiny details can still ride on the parent.
    settled=[]
    for i,(x,y,w,rot) in enumerate(poses):
        pressure=0;offset=0
        for k,(X,Y,W,_) in enumerate(poses):
            if i==k:continue
            a=min(w,W)
            mixin=S(a,23,51)
            d=hypot((x-X)*1.778,y-Y)
            overlap=max(0,.45*(w+W)-d)*mixin
            pressure+=overlap
            offset+=overlap*tanh(((x-X)+(.75 if i>k else -.75))/10)*.16
        damp=1-.35*tanh(pressure/32)
        settled.append((x+offset,y,w*damp,rot))
    return settled

def ballet(stage,r,u,t,ac,draw_object):
    cast=r['cast'];art=stage.pieces
    impact=r['event']
    pulse=exp(-((u-impact)*11)**2)
    poses=[pose(e['keys'],100*u) for e in cast]
    poses=block(poses)
    weights=[sz*sz*exp(-((x-50)/59)**4-((y-50)/66)**4) for x,y,sz,_ in poses]
    X,Y=[sum(p[d]*v for p,v in zip(poses,weights))/max(.01,sum(weights)) for d in (0,1)]
    for i,p in enumerate(cast):
        tx=art[p['id']]
        keys=p['keys'];rep=p['repeat']
        for j in reversed(range(rep)):
            stamp=100*u-j*min(10,36/rep)
            if stamp<0:continue
            x,y,size,rot=poses[i] if j==0 else pose(keys,stamp)
            if size<.2:continue
            x*=19.2;y*=10.8
            # Dolly in on the moving subject. Blend back to the authored pose at cuts.

            intensity={'lock':.04,'pull':.23,'track':.21,'arc':.14,'dive':.31}.get(r['camera'],.14)
            focus=sin(pi*u)**2
            zoom=1+intensity*focus
            x=960+(x-960)*zoom-max(-300,min(300,(X-50)*19.2))*.52*focus
            y=540+(y-540)*zoom-max(-195,min(195,(Y-50)*10.8))*.52*focus
            size*=zoom
            if size>=45:
                # Preserve readable silhouettes on the settled beat, allow oversize crops in motion.
                margin=S(size,45,70)*(1-S(size,95,142))
                pad=min(476,size*5.36)
                x+=margin*S(x,-290,50)*(1-S(x,1870,2210))*(min(1920-pad,max(pad,x))-x)
                y+=margin*S(y,-300,50)*(1-S(y,1030,1380))*(min(1080-pad,max(pad,y))-y)
            # Relative motion and small lens breathing keep the group connected.
            s=size*10.8*(1+.021*pulse)*(1-.55*j/rep)
            turn=radians(rot)
            yaw=.19*sin(4.2*u+.62*i)+.16*sin(turn)
            if p['trail'] and j==0:
                last=x,y
                for k in range(1,18):
                    px,py,_,_=pose(keys,stamp-k*1.12)
                    pt=960+(px*19.2-960)*zoom-max(-300,min(300,(X-50)*19.2))*.52*focus,540+(py*10.8-540)*zoom-max(-195,min(195,(Y-50)*10.8))*.52*focus
                    if hypot(pt[0]-last[0],pt[1]-last[1])>1.2:
                        stroke(*last,*pt,46-2*k,ac,.23*(1-k/18))
                        stroke(*last,*pt,10-.5*k,'ffffff',.74*(1-k/18))
                    last=pt
            if u>=impact and u<impact+.32 and i==len(cast)-1 and not j:
                q=(u-impact)/.32
                for k in range(15):
                    ang=k*2.4
                    d=(.39+q*.48)*s
                    xx,yy=x+d*cos(ang),y+d*sin(ang)
                    stroke(xx,yy,xx+cos(ang)*36,yy+sin(ang)*36,5,stage.colors[k%3],.72*(1-q)**2)
            draw_object(tx,x,y,s,turn,yaw,1-j/rep*.46,.78,.72)
