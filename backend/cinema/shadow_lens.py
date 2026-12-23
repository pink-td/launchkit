"""Compare two verified original CSS-shadow states without replacing their artwork or text."""
from __future__ import annotations

import re
from PIL import Image, ImageDraw, ImageStat

from backend.cinema.comparison_lens import (
    H,W,NATIVE,_bbox_px,_record,_roi,_union_roi,_view,_ease
)

KIND='native-shadow-translation'
SOURCE='native-box-shadow'
NUMBER=re.compile(r'-?(?:0|[1-9][0-9]{0,2})\Z')
HASH=re.compile(r'[0-9a-f]{64}\Z')


def select(rows):
    if not isinstance(rows,(list,tuple)) or len(rows)!=2:return None
    a,b=rows
    if any(not isinstance(r,dict) or r.get('proved') is not True or r.get('op')!='shadow_step' or
           r.get('mediaSource','') not in NATIVE or r.get('resultKind')!=SOURCE for r in rows):return None
    file=a.get('file');sha=a.get('hash')
    if not isinstance(file,str) or not file.endswith('.clip') or not isinstance(sha,str) or not HASH.fullmatch(sha):return None
    if b.get('file')!=file or b.get('hash')!=sha:return None
    s,t=(r.get('surface') or {} for r in rows)
    fields=('kind','key','scope','rangeKey','targetKey','resultKey')
    if s.get('kind')!=SOURCE or s.get('scope')!='native-box-shadow/v1' or any(not s.get(x) or s[x]!=t.get(x) for x in fields):return None
    if (s.get('probe')!='shadow:first' or t.get('probe')!='shadow:contrast' or
        s.get('afterSig')!=t.get('beforeSig') or t.get('afterSig')==s.get('afterSig')):return None
    for q in (s,t):
        if q.get('horizontalTranslationProved') is not True:return None
        if not all(isinstance(q.get(k),str) and NUMBER.fullmatch(q[k]) for k in ('oldX','newX')):return None
    if s['newX']!=t['oldX'] or int(s['newX'])==int(t['newX']):return None
    i,j=(r.get('sourceFrames') for r in rows)
    if any(not isinstance(x,(list,tuple)) or len(x)!=2 or any(type(v) is not int for v in x) for x in (i,j)):return None
    if not 0<=i[0]<i[1]<=j[0]<j[1]:return None
    from tools.native_shadow_proof import _css
    views=[]
    for q,r in zip((s,t),rows):
        css,paint=(_roi(q.get(k)) for k in ('cssROI','paintROI'))
        content=_css(q.get('value'))
        if (not css or not paint or not content or int(content[0])!=int(q['newX']) or
            _roi(r.get('resultROI'))!=_roi(q.get('resultROI'))):return None
        if abs(css[1]-paint[1])<(css[3]+paint[3])/2:return None
        views.append(dict(nativePaint=list(paint),nativeCSS=list(css),css=q['value']))
    if _css(views[0]['css'])[1:]!=_css(views[1]['css'])[1:]:return None
    return dict(kind=KIND,sourceFile=file,sourceSha256=sha,views=views,sourceResultFrames=[i[1],j[1]])


def artwork(im,canvas,rect,roi,row,i,n,minimum_height,*,padding):
    sw,sh=im.size
    x,y,r,b=_bbox_px(roi,im.size)
    px,py,pw,ph=padding
    box=(max(0,x-px),max(0,y-py),min(sw,r+pw),min(sh,b+ph))
    width,height=box[2]-box[0],box[3]-box[1]
    rx,ry,rw,rh=rect;scale=min(rw/width,rh/height)
    w,h=max(1,round(width*scale)),max(1,round(height*scale))
    placed=(rx+(rw-w)//2,ry+(rh-h)//2,w,h)
    canvas.paste(_view(im,box,placed),placed[:2])
    record=_record(im,i,row,n,box,placed,1,result=roi)
    if not record['resultROI'] or record['resultROI'][3]<minimum_height:
        raise ValueError('Original shadow and original CSS must fit legibly')
    return record


def _matte(images):
    colors=[]
    for im in images:
        w,h=im.size
        med=ImageStat.Stat(im.convert('RGB').crop((w//8,h//15,7*w//8,2*h//15))).median
        colors.append(tuple(int(max(15,min(59,.17*(c+4)))) for c in med))
    low=Image.new('RGB',(24,9));pix=low.load()
    for x in range(low.width):
        for y in range(low.height):
            z=x/(low.width-1)
            pix[x,y]=tuple(round((u*(1-z)+v*z)*(1-.28*y/(low.height-1))) for u,v in zip(*colors))
    return low.resize((W,H),Image.Resampling.BICUBIC)


def _font(n):
    from backend.cinema.reel_render import font
    return font(n,False,True)


def opening(clips,rows,cut,u):
    img,n=clips[0].get(0)
    if n!=rows[0]['sourceFrames'][0]:raise ValueError('Incorrect native shadow baseline')
    base=_matte([img,img])
    draw=ImageDraw.Draw(base)
    draw.text((110,138),'Where should',font=_font(62),fill=(237,240,232),anchor='lt')
    draw.text((110,215),'the shadow fall?',font=_font(62),fill=(237,240,232),anchor='lt')
    control=_roi(rows[0].get('control'))
    pane=_union_roi(cut['views'][0]['nativePaint'],control)
    record=artwork(img,base,(600,110,1245,855),pane,rows[0],0,n,350,padding=(35,38,35,38))
    record['role']='before-shadow-native-workspace'
    return base,dict(kind='original-shadow-workspace',layers=[record],qualifiedForDecode=True)


def ending(clips,rows,cut,u,product):
    pictures=[c.get(1) for c in clips]
    if [n for _,n in pictures]!=cut['sourceResultFrames']:
        raise ValueError('Shadow comparison must use the original two results')
    base=_matte([im for im,_ in pictures])
    dd=ImageDraw.Draw(base)
    a=_ease(min(1.,u/.32))
    fg=tuple(round(120+(245-120)*a) for _ in range(3))
    dd.text((92,100),'One object. Two directions.',font=_font(57),fill=fg,anchor='lt')
    if isinstance(product,str) and 0<len(product)<=40:
        dd.text((1828,100),product,font=_font(26),fill=(164,182,183),anchor='rt')
    out=[]
    for i,((im,n),row,v) in enumerate(zip(pictures,rows,cut['views'])):
        x=92+i*881
        p=artwork(im,base,(x,231,850,532),v['nativePaint'],row,i,n,200,padding=(21,19,21,19))
        p.update(role='shadow-preview',literalText=False,value='')
        c=artwork(im,base,(x,805,850,110),v['nativeCSS'],row,i,n,23,padding=(20,11,20,11))
        c.update(role='shadow-css',literalText=True,value=v['css'])
        out.extend((p,c))
    return base,dict(kind='original-shadow-results-pair',layers=out,qualifiedForDecode=True)
