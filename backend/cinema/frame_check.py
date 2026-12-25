"""Check native product-result detail in decoded H.264, not a caption or container tag."""
import hashlib,math,subprocess,time
from concurrent.futures import ThreadPoolExecutor,TimeoutError as ReaderTimeout
from contextlib import closing
import numpy as np
from PIL import Image,ImageFilter
from backend.cinema.reel_render import W,H

def capture_reference(work,clip,lens,row,frame,scene,*,identity=False,referenceSlot=None,require_intact=False):
    position,(x,y,sw,sh)=lens
    src,idx=clip.get(position)
    roi=row['resultROI'];pw,ph=src.size
    cx,cy,rw,rh=roi
    l=(pw*(cx-rw*.5)-x)*W/sw;t=(ph*(cy-rh*.5)-y)*H/sh
    right=(pw*(cx+rw*.5)-x)*W/sw;bottom=(ph*(cy+rh*.5)-y)*H/sh
    if right-l<24 or bottom-t<14:raise ValueError('Native outcome region too small in the final edit')
    if require_intact and not (-1e-6<=l and -1e-6<=t and right<=W+1e-6 and bottom<=H+1e-6):
        raise ValueError('The protected heading area left the encoded action view')
    l0=max(0,l);t0=max(0,t);r0=min(W,right);b0=min(H,bottom)
    if (r0-l0)*(b0-t0)/max(1,(right-l)*(bottom-t))<.92:raise ValueError('Native outcome cropped out of the final edit')
    L,T=max(0,math.floor(l0)-4),max(0,math.floor(t0)-4)
    R,B=min(W,math.ceil(r0)+4),min(H,math.ceil(b0)+4)
    # Use the actual source frame as reference. The full-frame mapping matches
    # the editorial camera but has no overlays or composited text.
    ref=src.transform((W,H),Image.Transform.EXTENT,(x,y,x+sw,y+sh),
                      resample=Image.Resampling.BICUBIC,fillcolor=src.getpixel((pw-3,ph-3))).crop((L,T,R,B))
    if referenceSlot is not None and referenceSlot not in ("metric-characters-value","metric-characters-label",
                                                           "svg-reveal-name","svg-reveal-trace","linked-main","linked-label","linked-shape"):
        raise ValueError("Unsupported original camera witness slot")
    path=work/(f"{referenceSlot}-{frame}.png" if referenceSlot else
               f"identity-proof-{frame}.png" if identity else f"raw-proof-{frame}.png")
    ref.save(path)
    return dict(frame=frame,scene=scene,sourceIndex=idx,sourceFile=row['file'],sourceSha256=row['hash'],screenROI=[L,T,R-L,B-T],
                sourceROI=roi,nativeMedium=row.get('resultKind','native-text'),literalText=row.get('resultIsLiteralText',True),visibleResult=row.get('after','')[:150],ref=path.name)

def capture_layer(work,clip,layer,row,frame,scene,ordinal):
    """Independently reconstruct each final comparison lens from its actual original frame."""
    crop=layer.get('sourceCrop');dest=layer.get('targetRect');roi=row['resultROI']
    if not (isinstance(crop,(list,tuple)) and len(crop)==4 and isinstance(dest,(list,tuple)) and len(dest)==4 and layer.get('opacity')==1):
        raise ValueError('Missing opaque native comparison mapping')
    src,idx=clip.get(1)
    if idx!=layer.get('sourceFrame'):raise ValueError('Comparison used a different source frame')
    a,b,c,d=map(float,crop);x,y,w,h=map(int,dest);pw,ph=src.size
    if not(0<=a<c<=pw+.01 and 0<=b<d<=ph+.01 and 0<=x<x+w<=W and 0<=y<y+h<=H and abs(w/h/((c-a)/(d-b))-1)<.02):
        raise ValueError('Comparison lens offscreen or stretched')
    cx,cy,rw,rh=roi
    ll=(pw*(cx-rw*.5)-a)*w/(c-a);tt=(ph*(cy-rh*.5)-b)*h/(d-b)
    rr=(pw*(cx+rw*.5)-a)*w/(c-a);bb=(ph*(cy+rh*.5)-b)*h/(d-b)
    if not(0<=ll<rr<=w+.01 and 0<=tt<bb<=h+.01 and rr-ll>=24 and bb-tt>=14):
        raise ValueError('Comparison clipped or shrank the certified native result')
    l,t=max(0,math.floor(ll)-2),max(0,math.floor(tt)-2);r,z=min(w,math.ceil(rr)+2),min(h,math.ceil(bb)+2)
    actual=src.transform((w,h),Image.Transform.EXTENT,(a,b,c,d),resample=Image.Resampling.BICUBIC)
    path=work/f'compare-{frame}-{ordinal}.png';actual.crop((l,t,r,z)).save(path)
    check=dict(frame=frame,scene=scene,sourceIndex=idx,sourceFile=row['file'],sourceSha256=row['hash'],screenROI=[x+l,y+t,r-l,z-t],
               sourceROI=roi,nativeMedium=row.get('resultKind','native-text'),literalText=row.get('resultIsLiteralText',True),
               visibleResult=row.get('after','')[:150],verificationRole='comparison-original-'+str(ordinal+1),ref=path.name)
    extra=row.get('requiredNativeSubregions')
    if extra is not None:
        if not isinstance(extra,list) or not 3<=len(extra)<=12:
            raise ValueError('Missing exact swatch and label regions')
        patches=[]
        for region in extra:
            u,v,rw,rh=region['roi']
            sx=w/(c-a);sy=h/(d-b)
            px=round((pw*(u-rw/2)-a)*sx-l);pr=round((pw*(u+rw/2)-a)*sx-l)
            py=round((ph*(v-rh/2)-b)*sy-t);pb=round((ph*(v+rh/2)-b)*sy-t)
            if (region['kind'] not in ('label','color') or
                    not (0<=px<pr<=r-l and 0<=py<pb<=z-t and pr-px>=14 and pb-py>=12)):
                raise ValueError('An individual native swatch was lost or shrank')
            patches.append(dict(box=[px,py,pr,pb],kind=region['kind'],hex=region['hex']))
        check['nativeSubregions']=patches
    return check


def compare(a,b):
    x=np.asarray(a.convert('L'),dtype='float32');y=np.asarray(b.convert('L'),dtype='float32')
    if x.shape!=y.shape or min(x.shape)<12:raise ValueError('Decoded result region missing')
    high=np.abs(x-np.roll(x,1,axis=0))+np.abs(x-np.roll(x,1,axis=1))
    mask=high>18;mask[:1,:]=False;mask[:,:1]=False
    if int(mask.sum())<32 or float(x.std())<3:raise ValueError('Native result has insufficient legible detail')
    if float(y.std())<1:raise ValueError('Decoded product-result region is flat')
    err=np.abs(x-y); corr=float(np.corrcoef(x.ravel(),y.ravel())[0,1])
    edge_error=float(err[mask].mean());mae=float(err.mean())
    if not math.isfinite(corr) or corr<.85 or mae>12 or edge_error>19:raise ValueError('Decoded product-result pixels do not match the recorded application')
    return dict(correlation=round(corr,4),meanError=round(mae,3),edgeError=round(edge_error,3),edgePixels=int(mask.sum()))
def compare_painted_gradient(source,decoded):
    """Compare a genuinely smooth horizontal painted band in RGB, not text edges."""
    a=np.asarray(source.convert('RGB'),dtype='float32')
    b=np.asarray(decoded.convert('RGB'),dtype='float32')
    if a.shape!=b.shape or a.shape[0]<14 or a.shape[1]<80:
        raise ValueError('Decoded native gradient band is missing or too small')
    h,w=a.shape[:2]
    a,b=(x[h//4:h-h//4,w//20:w-w//20] for x in (a,b))
    first,second=([np.median(tile,axis=(0,1)) for tile in np.array_split(x,8,axis=1)] for x in (a,b))
    first,second=np.asarray(first),np.asarray(second)
    if (float(np.ptp(first,axis=0).max())<40 or float(np.ptp(second,axis=0).max())<30 or
            sum(float(abs(x-y).max())>=12 for x,y in zip(first,first[1:]))<3):
        raise ValueError('The original or decoded paint does not show a changing gradient')
    errors=np.abs(first-second)
    mean=float(np.abs(a-b).mean())
    if float(errors.max())>17 or float(errors.mean())>8 or mean>9:
        raise ValueError('Decoded gradient band does not match the original RGB distribution')
    return dict(verifiedGradientBands=8,meanRGBError=round(mean,3),
                maxBandChannelError=round(float(errors.max()),3))


def decoded_native_frames(ff,film,indices,*,timeout=95):
    """Decode ordered unique evidence frames once, bounding pipe memory and time."""
    requested=tuple(indices)
    if (not 1<=len(requested)<=160 or any(type(n) is not int or not 0<=n<=5400 for n in requested)):
        raise ValueError('Invalid or oversized native evidence frame request')
    ordered=sorted(set(requested))
    select='select='+'+'.join('eq(n'+chr(92)+','+str(n)+')' for n in ordered)+',format=rgb24'
    cmd=[ff,'-hide_banner','-nostdin','-loglevel','error','-i',str(film),'-an','-sn','-dn','-vf',select,
         '-fps_mode','passthrough','-frames:v',str(len(ordered)),'-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    stop=time.monotonic()+timeout
    remaining=lambda:max(.001,stop-time.monotonic())
    size=W*H*3
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='native-proof-read') as reader:
            try:
                for frame in ordered:
                    raw=reader.submit(proc.stdout.read,size).result(timeout=remaining())
                    if len(raw)!=size:raise ValueError('Failed to decode an authored evidence frame')
                    yield frame,Image.frombytes('RGB',(W,H),raw)
                if reader.submit(proc.stdout.read,1).result(timeout=remaining()) or proc.wait(timeout=remaining())!=0:
                    raise ValueError('Native decoder returned unexpected output')
            except (ReaderTimeout,subprocess.TimeoutExpired):
                raise ValueError('Native frame screening decoder timed out') from None
            finally:
                if proc.poll() is None:proc.kill()


def _verified_patch(work,r,image):
    raw=image.tobytes()
    with Image.open(work/r['ref']) as expected:
        patches=r.get('nativeSubregions',[])
        if r.get('verificationRole')=='single-native-original-painted-gradient' and r.get('nativeMedium')=='native-original-painted-gradient' and r.get('literalText') is False and not patches:
            metrics=compare_painted_gradient(expected,image)
        elif patches and all(q['kind']=='color' for q in patches):
            metrics={'verifiedColorPatches':len(patches)}
        else:
            metrics=compare(expected,image)
        for q in patches:
            e=expected.crop(q['box']);d=image.crop(q['box'])
            if q['kind']=='label':
                compare(e,d)
            else:
                # Edgeless color patches are judged in RGB, not greyscale.
                a=np.asarray(e.convert('RGB'),dtype='float32');b=np.asarray(d.convert('RGB'),dtype='float32')
                expected_rgb=np.asarray([int(q['hex'][n:n+2],16) for n in (1,3,5)],dtype='float32')
                h,w=a.shape[:2];center=np.s_[h//5:h-h//5,w//5:w-w//5]
                if (abs(np.median(a[center],axis=(0,1))-expected_rgb).max()>25 or
                        abs(np.median(b[center],axis=(0,1))-expected_rgb).max()>29 or
                        float(np.abs(a[center]-b[center]).mean())>9):
                    raise ValueError('A decoded native swatch does not match its original color')
    return {**{k:v for k,v in r.items() if k!='ref'},'seconds':round(r['frame']/30,3),
            'decodedPatchSha256':hashlib.sha256(raw).hexdigest(),**metrics}


def verify_encoded(ff,work,samples):
    if not samples:return []
    if len(samples)>160:raise ValueError('Too many native evidence patches')
    ready=[None]*len(samples)
    by_frame={}
    for i,r in enumerate(samples):
        frame=r.get('frame');area=r.get('screenROI')
        if (type(frame) is not int or not 0<=frame<=5400 or not isinstance(area,(list,tuple)) or
                len(area)!=4 or any(type(n) is not int for n in area)):
            raise ValueError('Invalid authored native evidence coordinates')
        x,y,w,h=area
        if not (0<=x<x+w<=W and 0<=y<y+h<=H):
            raise ValueError('Authored native evidence region is outside the finished film')
        by_frame.setdefault(frame,[]).append((i,r))
    with closing(decoded_native_frames(ff,work/'film.mp4',by_frame)) as decoded:
        for frame,image in decoded:
            for i,r in by_frame.pop(frame):
                x,y,w,h=r['screenROI']
                ready[i]=_verified_patch(work,r,image.crop((x,y,x+w,y+h)))
    if by_frame or any(row is None for row in ready):raise ValueError('Native decoded proof incomplete')
    return ready
