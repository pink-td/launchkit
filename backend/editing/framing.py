"""Cut around recorded pixels, not product names. Coordinates are source-space."""
def compose(media):
    acts=media.get('actions',[])
    if not acts or 'actionBox' not in media or not all('box' in a for a in acts):return
    W,H=1440,900
    bx,by,bw,bh=media['actionBox']
    x0,y0,x1,y1=[round(v) for v in ((bx-bw/2)*W,(by-bh/2)*H,(bx+bw/2)*W,(by+bh/2)*H)]
    def roi(l,t,r,b):
        return max(0,l),max(0,t),min(W,r),min(H,b)
    if len({a['i'] for a in acts})==1 and acts[0]['op']=='fill':
        x,y,w,h=acts[0]['box']
        if w>W*.48 and x1-x0>48 and y0>=y+h and y1-y0>48:
            # Two independent macro lenses for a wide input and a compact graphic result.
            return ('split',roi(x,y,x+min(w,446),y+h),roi(x0-6,y0-6,x1+7,y1+7))
        if w<=W*.45 and y0>=y-12 and y1<=y+340 and x0>=x-30 and x1<=x+w+70:
            return ('field',roi(min(x,x0)-2,y-2,max(x+w,x1)+2,max(y+h,y1)+3),roi(x-2,y-2,x+w+2,y+h+2))
    # Reframe a group of compact controls with its own output area.
    if len(acts)>2 and all(a['op']=='click' and len(a['name'])<=5 for a in acts):
        controls=[a['box'] for a in acts]
        left=min(x0,*[q[0] for q in controls])
        right=max(x1,*[q[0]+q[2] for q in controls])
        top=min(y0,*[q[1] for q in controls])
        bottom=max(y1,*[q[1]+q[3] for q in controls])
        if right-left<700 and bottom-top<770:
            return ('keys',roi(left-28,top-30,right+28,bottom+27),None)
    return None