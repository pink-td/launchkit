"""Composition from a verified operation, an observed result and the product brief.
No repository names, browser selectors, generated product UIs or marketing claims."""
from __future__ import annotations
import math,re
import numpy as np
from PIL import Image,ImageDraw,ImageFilter,ImageOps
from backend.cinema.reel_render import W,H,FPS,clamp,ease,mix,color,clean,font,fit,wrap

def thumbnail(im):return np.asarray(im.convert('L').resize((400,250),Image.Resampling.BOX),dtype='int16')
def native_evidence(clip):
    before=thumbnail(clip.get(0)[0]);after=thumbnail(clip.get(1)[0]);r=clip.row
    # Prioritise new high-contrast ink (both polarities), not blank regions,
    # cleared text, cursor/focus borders or incidental navigation changes.
    edge=lambda a:np.abs(a-np.roll(a,1,axis=0))+np.abs(a-np.roll(a,1,axis=1))
    changed=np.abs(after-before)>22
    mask=(changed & (edge(after)>edge(before)+18)).astype(float)
    mask[0,:]=0;mask[:,0]=0
    x0,y0,rw,rh=r['control'];x1,y1,tw,th=r['effect']
    is_input=r['op'] in ('fill','highlight')
    if not is_input and rw<.35 and rh<.15:
        x0,y0=int(x0*400),int(y0*250);hw,hh=int(rw*200)+2,int(rh*125)+2
        mask[max(0,y0-hh):y0+hh+1,max(0,x0-hw):x0+hw+1]*=.15
    # Search a line group rather than the union of every pixel changed on the page.
    integral=np.pad(mask,((1,0),(1,0))).cumsum(0).cumsum(1)
    bw=98 if is_input else 110;bh=22 if is_input else 35
    summ=integral[bh:,bw:]-integral[:-bh,bw:]-integral[bh:,:-bw]+integral[:-bh,:-bw]
    yy,xx=np.mgrid[:summ.shape[0],:summ.shape[1]]
    near=np.exp(-(((xx+bw/2-400*x1)/160)**2+((yy+bh/2-250*y1)/90)**2))
    ranked=summ*(.66+.34*near);y,x=np.unravel_index(np.argmax(ranked),ranked.shape)
    ys,xs=np.where(mask[y:y+bh,x:x+bw]>.7)
    if len(xs)<14:
        return [x1,y1,clamp(tw,.14,.65),clamp(th,.07,.42)],int(len(xs))
    l,h=np.quantile(xs,[.04,.96]);t,b=np.quantile(ys,[.03,.97])
    return [(x+(l+h)/2)/400,(y+(t+b)/2)/250,max(.085,(h-l)/400),max(.045,(b-t)/250)],int(len(xs))

def match_object(ref,roi,dest):
    """Look for a visually similar measured source patch; reject weak matches.
    Returns an actual-frame coordinate, never an invented action or rendered UI."""
    a,b=thumbnail(ref),thumbnail(dest)
    def edges(x):return (np.abs(x-np.roll(x,1,0))+np.abs(x-np.roll(x,1,1)))>42
    ae,be=edges(a),edges(b);cx,cy,w,h=roi
    halfw=int(clamp(w*175,21,48));halfh=int(clamp(h*115,4,12))
    x0,y0=int(clamp(cx*400,halfw+2,397-halfw)),int(clamp(cy*250,halfh+2,247-halfh))
    patch=ae[y0-halfh:y0+halfh+1,x0-halfw:x0+halfw+1]
    py,px=np.where(patch)
    if len(px)<10:return None,0.
    ids=np.linspace(0,len(px)-1,min(len(px),145)).astype(int);px,py=px[ids]-halfw,py[ids]-halfh
    candidates=[]
    # Keep horizontal position broadly stable, but do not assume a fixed sidebar.
    for yy in range(halfh+2,229-halfh,2):
        xs=np.arange(max(halfw+2,x0-82),min(398-halfw,x0+83),2)
        if not len(xs):continue
        corr=be[(yy+py)[None,:],xs[:,None]+px[None,:]].mean(axis=1)
        rank=corr-.018*np.abs(xs-x0)/82-.013*abs(yy-y0)/220
        k=int(np.argmax(rank));candidates.append((float(rank[k]),int(xs[k]),yy))
    if not candidates:return None,0.
    _,x,y=max(candidates)
    top=(0.,x,y)
    for yy in range(y-1,y+2):
        for xx in range(x-1,x+2):
            sc=float(be[yy+py,xx+px].mean())
            if sc>top[0]:top=sc,xx,yy
    if top[0]<.72:return None,round(top[0],3)
    return [top[1]/400,top[2]/250,roi[2],roi[3]],round(top[0],3)

def scene_type(r):
    value=clean(r.get('value',''))
    if r.get('op') in ('drag','ink','pixel_grid','merge_grid_step') or r.get('resultKind') in ('svg','canvas','ink-canvas','native-pixel-grid','native-palette'):return 'shape'
    if r.get("resultKind")=="markup-preview":return "paper"
    if r.get('resultKind') in ('list','inventory','native-interval-chart'):return 'collection'
    if len(value)>9 and ('#' in value or bool(re.search('[\u3400-\u9fff]{6}',value))) and not re.search('[{}<>]',value):return 'paper'
    return 'instrument'
def subject(r):
    value=clean(r.get('value',''),120)
    return re.split(r'\s+#|\n',value)[0].strip()[:46]
def crop(im,center,span,anchor=(.52,.43),draw_frame=True):
    sw,sh=im.size;size=sw*span;h=size/(W/H);cx,cy=center
    # Extend the stage only with a neutral matte outside the native pixels.
    # Preserve the source aspect ratio; never stretch text or redraw the app.
    x=clamp(cx*sw-size*anchor[0],-.20*size,sw-.74*size)
    y=clamp(cy*sh-h*anchor[1],-.38*h,sh-.72*h)
    fill=im.getpixel((sw-3,sh-3))
    return (im.transform((W,H),Image.Transform.EXTENT,(x,y,x+size,y+h),resample=Image.Resampling.BICUBIC,fillcolor=fill) if draw_frame else None),(x,y,size,h)
def vignette(color_,side):
    w,h=160,90;yy,xx=np.mgrid[0:h,0:w]/np.array([h-1,w-1])[:,None,None]
    if side=='left':a=.17+.77*(1-np.clip((xx-.12)/.80,0,1))**1.25+.04*(1-yy)
    else:a=.08+.87*np.clip((yy-.21)/.79,0,1)**1.8+.11*(1-xx)
    mask=Image.fromarray((np.clip(a,0,.95)*255).astype('uint8')).resize((W,H),Image.Resampling.BILINEAR)
    layer=Image.new('RGB',(W,H),color_);return layer,mask

class Director:
    def __init__(self,j,intent,clips,rows,primary,secondary,*,video_only=False):
        self.rows=rows;self.clips=clips;self.accent=primary;self.secondary=secondary
        self.native=bool(j.get('nativeProduction'))
        from backend.cinema.comparison_lens import select
        from backend.cinema.reading_lens import select as reading
        from backend.cinema.board_lens import select as board
        from backend.cinema.timer_lens import select as timer
        from backend.cinema.raster_lens import select as raster
        from backend.cinema.quiz_lens import select as quiz
        from backend.cinema.calendar_lens import select as calendar
        from backend.cinema.shadow_lens import select as shadow
        self.compare=(shadow(rows) or raster(rows) or quiz(rows) or calendar(rows) or timer(rows) or board(rows) or reading(rows) or select(rows)) if self.native else None
        from backend.cinema.launch_art import prepare
        self.art=prepare(j,intent,rows,clips) if self.native else None
        self.single_ending=None
        if self.native and j.get('completeWorkflow'):
            from backend.cinema.complete_workflow_lens import select as completion
            if len(rows)==1:self.single_ending=completion(rows[0],clips[0])
            if not self.single_ending:
                raise ValueError('The completed workflow lacks a readable original ending')
        self.multi_scope={}
        if self.native and (self.compare or {}).get('kind')=='native-imported-table-order':
            from backend.cinema.complete_workflow_lens import select as original_scope
            self.multi_scope={i:original_scope(row,clips[i]) for i,row in enumerate(rows)}
            if not all(self.multi_scope.values()):raise ValueError('Linked table scene lost full native action context')
        self.state_matte=None
        if self.single_ending or self.multi_scope:
            from backend.cinema.native_state_matte import prepare as prepare_matte
            self.state_matte=prepare_matte(clips[0].get(0)[0],clips[-1].get(1)[0],rows[-1])
        from backend.cinema.palette_lens import select as native_palette
        self.palette_design=native_palette(rows,clips) if self.native else None
        from backend.cinema.readout_lens import select as native_readout
        self.readout_design=native_readout(rows,clips) if self.native else None
        self.readout_question=None
        if self.readout_design:
            from backend.cinema.readout_question import select as question
            self.readout_question=question(clips[0],rows[0],self.readout_design["labelROIs"][0])
        if self.palette_design or self.readout_design:self.compare=None
        self.default_hook=None
        self.sparse_workflow_preview=None
        self.compact_opening_used=False
        if video_only and self.single_ending and not (self.palette_design or self.readout_design or self.compare):
            from backend.cinema.complete_workflow_lens import sparse_result_preview
            self.sparse_workflow_preview=sparse_result_preview(rows[0],clips[0],self.single_ending)
        if self.palette_design:
            self.art["openingStyle"]="native-palette-context-before-generation"
        elif self.readout_design:
            self.art["openingStyle"]="native-readout-causal-question" if self.readout_question else "native-readout-context-before-adjustment"
        elif self.single_ending:
            self.art["openingStyle"]="original-native-workspace-into-action"
        elif (self.compare or {}).get('kind')=='native-shadow-translation':
            self.art['openingStyle']='original-shadow-question-before-adjustment'
        elif self.native and not self.compare and not self.art.get('journey') and not self.art.get('ink'):
            from backend.cinema.default_native_hook import select as true_preview
            self.default_hook=true_preview(rows[0],clips[0])
            self.art["openingStyle"]="verified-native-result-preview" if self.default_hook else "original-native-baseline"
        self.map_overlay=None
        self.type=scene_type(rows[0]);self.product=clean(j.get('productTitle') or j['request']['repo'].split('/')[-1],40)
        self.product=self.product[:1].upper()+self.product[1:]
        self.problem=clean(j.get('brief',{}).get('problem',''),180)
        parts=[x.strip() for x in re.split(r'[，,。；;]|且|，?却',self.problem) if x.strip()]
        self.hook=parts[0] if parts and len(parts[0])<=27 else clean(intent.get('opening') or self.product)
        self.closing=clean(intent.get('ending') or j['finalPlan'].get('closing') or self.product)
        self.geom=[native_evidence(c) for c in clips]
        self.anchor=subject(rows[0]);self.tracked=None;self.match=0.
        if self.anchor and len(rows)>2 and self.anchor in str(rows[-1].get('after','')):
            prev=clips[-2].get(1)[0].copy();latest=clips[-1].get(1)[0]
            self.tracked,self.match=match_object(prev,self.geom[-2][0],latest)
        deep=color((12,16,20),self.accent,.035)
        self.left=vignette(deep,'left');self.bottom=vignette(deep,'bottom')
    def compact_opening_frames(self,s):
        if not self.sparse_workflow_preview or s.get('role')!='hook':
            return 0
        from backend.cinema.complete_workflow_lens import preview_window
        return preview_window(s['frames'],FPS)

    def frame(self,s,k):
        u=k/max(s['frames']-1,1);role=s['role'];idx=s['row'];r=self.rows[idx];clip=self.clips[idx]
        self.map_overlay=None
        full_plan=self.single_ending or self.multi_scope.get(idx)
        if full_plan and role not in ('hook','end') and s.get('actionClock'):
            from backend.cinema.action_clock import position
            from backend.cinema.complete_workflow_lens import full_state, rich_heading_state, scoped_action, native_result_reveal, record_reveal
            clock=s['actionClock']
            if self.single_ending and clock.get("sidebarKnots"):
                from backend.cinema.complete_workflow_lens import sidebar_action
                labels=clock["sidebarProofFrames"]
                source=self.rows[idx]["noteSidebarCamera"]["indices"]
                expected=next((source[i] for i,name in enumerate(labels) if labels[name]==k),None)
                visual,lens=sidebar_action(clip,r,full_plan,position(clock,k),expected=expected)
                self.last_map=lens
                self.map_overlay={"kind":"original-note-sidebar-workspace"}
                return visual
            if (self.single_ending and s.get("originalRecordInput") and
                    clock["recordInputFirstFrame"]<=k<=clock["recordCommitWitnessFrame"]):
                from backend.cinema.complete_workflow_lens import record_input_shot
                p=position(clock,k)
                phase="input" if k<=clock["recordInputUntilFrame"] else "submit"
                visual,lens,roi=record_input_shot(clip,r,full_plan,p,phase,matte=self.state_matte,progress=u)
                self.last_map=(p,lens)
                self.map_overlay={"kind":"record-original-input","phase":phase,"roi":roi}
                return visual
            if self.single_ending and native_result_reveal(r) and k>=clock["revealFrame"]:
                p=position(clock,k)
                confirm=k in (clock["revealFrame"],clock["revealFrame"]+round(1.2*FPS))
                visual,lens=record_reveal(clip,r,full_plan,p,verify=confirm,matte=self.state_matte,progress=u)
                self.last_map=(p,lens)
                self.map_overlay={"kind":"record-first-result","position":p}
                return visual
            if full_state(r) or rich_heading_state(r):
                clock=s['actionClock'];p=position(clock,k)
                phase=(k-clock['actionFrame'])/max(1,clock['revealFrame']-clock['actionFrame'])
                mix_native=clamp(phase,0.,1.)
                leading=.42 if idx else 0.
                balance=leading+(1.-leading if idx or not self.multi_scope else .42)*mix_native
                visual,lens=scoped_action(clip,r,full_plan,p,phase,matte=self.state_matte,
                                          progress=u,balance=balance)
                self.last_map=(p,lens)
                return visual
        if self.readout_design and role in ('hook','end'):
            from backend.cinema.readout_lens import opening,ending
            if role=='hook' and self.readout_question:
                from backend.cinema.readout_question import opening as question
                from backend.cinema.launch_cut import KINDS as LAUNCH_KINDS
                question_progress=u if s.get('visibleStoryPacing') in LAUNCH_KINDS else min(1.,k/59.)
                visual,self.map_overlay=question(self.clips[0],self.rows[0],self.readout_question,question_progress)
            elif role=='hook':
                visual,self.map_overlay=opening(self.clips,self.rows,self.readout_design,u)
            else:
                visual,self.map_overlay=ending(self.clips,self.rows,self.readout_design,u,product=self.product)
            return visual
        if self.palette_design and role in ('hook','end'):
            from backend.cinema.palette_lens import opening,ending
            if role=='hook':
                visual,self.map_overlay=opening(self.clips,self.rows,self.palette_design,u)
            else:
                visual,self.map_overlay=ending(self.clips,self.rows,self.palette_design,u,product=self.product)
            return visual
        if self.single_ending and role in ('hook','end'):
            from backend.cinema.complete_workflow_lens import opening,frame as completion
            if role=='hook':
                preview_frames=self.compact_opening_frames(s)
                if k<preview_frames:
                    from backend.cinema.default_native_hook import frame as preview_picture
                    self.compact_opening_used=True
                    self.art['openingStyle']='sparse-workflow-result-preview-before-original'
                    visual,self.map_overlay=preview_picture(clip,r,self.sparse_workflow_preview,k/max(1,preview_frames-1))
                    return visual
                if preview_frames:
                    u=(k-preview_frames)/max(1,s['frames']-preview_frames-1)
                visual,self.map_overlay=opening(clip,r,self.single_ending,u,matte=self.state_matte)
                return visual
            hold=int(s.get('nativeHoldFrames',s['frames']))
            title='';alpha=0.
            if k>=hold:
                # Preserve native terminal evidence; place the name only in the exterior matte.
                title=re.split(r'\s+[—–|]\s+',self.product,maxsplit=1)[0]
                u_tail=min(1.,(k-hold)/max(1,s['frames']-hold-1))
                alpha=u_tail*u_tail*(3.-2.*u_tail)
            visual,self.map_overlay=completion(clip,r,self.single_ending,min(1.,k/max(1,hold-1)),
                                                product=title,signoff_alpha=alpha,matte=self.state_matte,
                                                matte_progress=u)
            return visual
        if self.native and self.art.get('ink') and role in ('hook','end'):
            from backend.cinema.launch_art import drawing_frame
            visual,self.map_overlay=drawing_frame(self.art,self.clips[-1],self.rows,u,role)
            return visual
        if self.native and role in ('hook','end') and (self.compare or {}).get('kind')=='native-shadow-translation':
            from backend.cinema import shadow_lens as SL
            if role=='hook':
                visual,self.map_overlay=SL.opening(self.clips,self.rows,self.compare,u)
            else:
                visual,self.map_overlay=SL.ending(self.clips,self.rows,self.compare,u,self.product)
            return visual
        if self.native and role in ('hook','end') and (self.compare or {}).get('kind')=='native-calendar-day':
            from backend.cinema import calendar_lens
            method=calendar_lens.opening if role=='hook' else calendar_lens.closing
            visual,self.map_overlay=method(self.art,self.clips,self.rows,self.compare,u)
            return visual
        if self.native and role in ('hook','end') and (self.compare or {}).get('kind')=='native-quiz-progression':
            from backend.cinema import quiz_lens
            method=quiz_lens.opening if role=='hook' else quiz_lens.closing
            visual,self.map_overlay=method(self.art,self.clips,self.rows,self.compare,u)
            return visual
        if self.native and role in ('hook','end') and (self.compare or {}).get('kind') in ('native-raster-grayscale','native-raster-brightness'):
            from backend.cinema import raster_lens
            method=raster_lens.opening if role=='hook' else raster_lens.closing
            visual,self.map_overlay=method(self.art,self.clips,self.rows,self.compare,u)
            return visual
        if self.native and role in ('hook','end') and (self.compare or {}).get('kind')=='native-timer-transport':
            from backend.cinema import timer_lens
            method=timer_lens.opening if role=='hook' else timer_lens.closing
            visual,self.map_overlay=method(self.art,self.clips,self.rows,self.compare,u)
            return visual
        if self.native and role in ('hook','end') and (self.compare or {}).get('kind')=='native-board-turn':
            from backend.cinema import board_lens
            method=board_lens.opening if role=='hook' else board_lens.closing
            visual,self.map_overlay=method(self.art,self.clips,self.rows,self.compare,u)
            return visual
        if self.native and role=="hook" and s.get("linkedNativeReveal")=="native-interval-chart" and self.art:
            from backend.cinema.launch_art import opening
            self.art["openingStyle"]="linked-native-before-action"
            self.default_hook=None
            original=self.rows[0]
            setup=(original["sourceClock"].get("setup") or [])
            control=setup[0]["roi"] if setup and setup[0]["op"]=="click" else original["control"]
            visual,self.map_overlay=opening(self.art,self.clips[0],dict(original,control=control),u)
            return visual
        if self.native and role=='hook' and (self.compare or {}).get('kind')=='native-markdown-layouts':
            from backend.cinema.reading_lens import opening as document_teaser
            visual,self.map_overlay=document_teaser(self.art,self.clips[0],self.rows[0],u)
            return visual
        if self.native and role=='hook':
            if self.art.get('journey') or self.compare:
                from backend.cinema.launch_art import opening
                visual,self.map_overlay=opening(self.art,self.clips[0],self.rows[0],u)
                return visual
            if self.default_hook and k<round(1.55*FPS):
                from backend.cinema.default_native_hook import frame as true_preview
                visual,self.map_overlay=true_preview(self.clips[0],self.rows[0],self.default_hook,u)
                return visual
            # The fallback is the same real, original pre-action page; it is
            # not a title card or a guess at an outcome that did not qualify.
            base=Image.new('RGB',(W,H),(22,25,27))
            original,_=self.clips[0].get(0)
            fitted=ImageOps.contain(original,(W-86,H-74),Image.Resampling.LANCZOS)
            base.paste(fitted,((W-fitted.width)//2,(H-fitted.height)//2))
            return base
        if self.native and self.art.get('journey') and role=='end':
            from backend.cinema.launch_art import object_closing
            visual,self.map_overlay=object_closing(self.art,self.clips[-1],self.rows[-1],u)
            return visual
        if self.compare and role=='end':
            from backend.cinema.comparison_lens import comparison_frame
            visual,self.map_overlay=comparison_frame(self.clips,self.rows,self.compare,u,self.product,(self.accent,self.secondary),matte=self.state_matte)
            return visual
        box=self.geom[idx][0];goal=list(box[:2]);src=self.tracked if role in ('result','end','hook') else None
        if src:goal=list(src[:2])
        identity=None;counter=False
        if self.native and role=="result" and idx==len(self.rows)-1:
            journey=self.art.get("journey") or {}
            identity=journey.get("identityROI")
            counter=journey.get("variant")=="native-inventory-counter"
        readout=self.readout_design['jointROIs'][idx] if self.readout_design else None
        if r.get("resultROI"):
            src=identity or readout or r["resultROI"];goal=list(src[:2])
        gwidth=(src or box)[2]
        if self.type=='shape':
            goal=r['effect'][:2];gwidth=clamp(r['effect'][2],.44,.7)
        if role=='hook':
            im,_=clip.get(1)
            span=mix(.54,.47,ease(u)) if self.type=='paper' else mix(.78,.69,ease(u))
            visual,_=crop(im,goal,span,(.73,.37))
            visual.paste(self.left[0],(0,0),self.left[1])
            d=ImageDraw.Draw(visual);d.text((108,126),self.product,font=font(34,True),fill=(238,241,235),anchor='lm')
            lead=self.hook
            f=font(121 if len(lead)<=8 else 92,True)
            lines=wrap(d,lead,980,f,2)
            for i,t in enumerate(lines):
                n=round(mix(24,0,ease((u-.02-i*.045)/.23)))
                d.text((100,499+i*(f.size+14)+n),t,font=f,fill=(248,245,233),anchor='lm')
            if self.anchor and self.type=='paper':
                quote='「'+self.anchor+'」'
                f=fit(d,quote,1160,38,26)
                d.text((110,798),quote,font=f,fill=(220,225,212),anchor='lm')
            return visual
        if role=='end':
            im,_=clip.get(1);span=mix(.45,.57,ease(u))
            visual,_=crop(im,goal,span,(.59,.28))
            visual.paste(self.bottom[0],(0,0),self.bottom[1]);d=ImageDraw.Draw(visual)
            f=fit(d,self.closing,1550,83,42,True)
            d.text((104,744+round((1-ease(u/.22))*15)),self.closing,font=f,fill=(248,246,237),anchor='lm')
            d.text((109,898),self.product,font=font(61,True),fill=self.secondary,anchor='lm')
            return visual
        # The action and feedback have distinct lenses. Settle on the actual
        # result for well over a second before cutting, rather than panning past it.
        start=r['point'][:]
        if r['op']=='fill':
            start[0]=clamp(start[0]+.12,0,1)
        elif r['op']=='drag' and r.get('gesture'):
            start=r['gesture'][0]
        clock=s.get('actionClock')
        if clock:
            from backend.cinema.action_clock import position
            p=position(clock,k)
        else:p=ease((u-.19)/.40)
        im,_=clip.get(p)
        from backend.cinema.launch_cut import KINDS as LAUNCH_KINDS
        launch=clock and s.get('visibleStoryPacing') in LAUNCH_KINDS
        shift_after=max(0,clock['actionFrame']+2) if launch else 0
        switch=(ease((k-shift_after)/max(6,clock['revealFrame']+3-shift_after)) if launch else
                ease((u-.38)/(.25 if idx else .37)))
        light=ease((k-clock['revealFrame'])/(.60*FPS)) if launch else None
        visible_first=s.get("firstVerifiedEncodedFrame")
        if visible_first is not None:
            move_at=min(visible_first-1,clock["actionFrame"]+3)
            switch=ease((k-move_at)/max(1,visible_first-move_at))
            light=switch
        first_setup=next((v for v in (clock or {}).get("nativeSetupCues",[]) if v.get("op")=="fill"),None)
        lead_span=0.
        if first_setup:
            x,y,rw,rh=first_setup["roi"];xx,yy,ww,hh=r["control"]
            a0=min(x-rw/2,xx-ww/2);b0=max(x+rw/2,xx+ww/2)
            t0=min(y-rh/2,yy-hh/2);d0=max(y+rh/2,yy+hh/2)
            lead_span=min(.90,max(.51,(b0-a0)*1.17,(d0-t0)*1.35)+.055)
            # Keep the original controls in one lens while the user types
            # and clicks, then move once toward the verified outcome.
            start=[(a0+b0)/2,(t0+d0)/2]
        elif identity:
            start=list(identity[:2]) if counter else [mix(start[0],identity[0],.65),mix(start[1],identity[1],.65)]
        at=[mix(a,b,switch) for a,b in zip(start,goal)]
        s0=max(lead_span,.73 if r['op'] in ('drag','ink') else .47)
        s1=clamp(gwidth+.21,.39,.61) if self.type!='shape' else clamp(gwidth+.16,.58,.92)
        if r['op']=='pixel_grid' and (r.get('surface') or {}).get('kind')=='native-pixel-grid':
            # Tighten only the real pixel canvas; the existing native ROI
            # projection/decode gate still decides the minimum valid crop.
            s0,s1=.38,.32
        if r.get("resultROI"):
            rw,rh=(identity or readout or r["resultROI"])[2:];sw,sh=im.size
            # Wide result grids or tall drawings need a real wider lens, not a cropped proof.
            s1=max(s1,min(1.25,max(rw*1.17,rh*(sh/sw)*(W/H)*1.23)+.045))
        span=mix(s0,s1,switch)*(1.035-.026*ease(u))
        ax=mix(.46,.49,switch);ay=mix(.46,.45,switch)
        if self.type=='shape':ay=.49
        visual,vbox=crop(im,at,span,(ax,ay),draw_frame=not bool(self.art))
        if self.art:
            from backend.cinema.launch_art import bound_extent,compose_action
            x,y,w,h=vbox
            protected=dict(r,resultROI=identity or readout) if identity or readout else r
            if counter:
                protected=dict(protected,control=identity)
                h0=h;h=mix(h*.68,h*.58,ease(u));y+=(h0-h)*.39
            if identity and not counter and u>=.45:
                h0=h;h=mix(h,h*.61,ease((u-.45)/.24));y+=(h0-h)*.43
            required_phase=1. if visible_first is not None and k>=visible_first else u
            bounds=bound_extent(im,(x,y,x+w,y+h),protected,required_phase)
            visual,dest=compose_action(self.art,im,bounds,r,idx,u,role,light_progress=light)
            x,y,x1,y1=bounds;dx,dy,dw,dh=dest;px=(x1-x)/dw;py=(y1-y)/dh
            vbox=(x-dx*px,y-dy*py,W*px,H*py)
        self.last_map=(p,vbox)
        d=ImageDraw.Draw(visual)
        ring=(k-(clock['actionFrame']-2))/(.21*FPS) if clock else (u-.14)/.20
        if 0<ring<1 and r['op'] not in ('ink','drop_markup','pixel_grid','shadow_step','merge_grid_step') and r.get('mediaSource')!='operator_recording_matched_to_verified_step':
            a=ring;sw,sh=im.size
            cx=(r['point'][0]*sw-vbox[0])*W/vbox[2];cy=(r['point'][1]*sh-vbox[1])*H/vbox[3]
            if 20<cx<W-20 and 20<cy<H-20:
                rad=6+24*ease(a)
                d.ellipse((cx-rad,cy-rad,cx+rad,cy+rad),outline=color(self.accent,(112,114,113),a),width=round(4-2*a))
        return visual
    def evidence(self):
        from backend.cinema.launch_art import evidence as art_evidence
        return dict(artDirection=art_evidence(self.art) if self.art else None,style=self.type,openingSource='native_verified_result_preview' if self.compact_opening_used else 'original_native_readout_baseline' if self.readout_design else 'original_native_palette_baseline' if self.palette_design else 'original_native_complete_workflow_baseline' if self.single_ending else 'finished_canvas_actual_result_teaser' if self.native and self.art.get('ink') else 'native_document_first_outcome_teaser' if (self.compare or {}).get('kind')=='native-markdown-layouts' else 'recorded_native_imported_color_teaser' if (self.compare or {}).get('kind') in ('native-raster-grayscale','native-raster-brightness') else 'marked_calendar_date_original_baseline' if (self.compare or {}).get('kind')=='native-calendar-day' else 'native_quiz_invitation_before_start' if (self.compare or {}).get('kind')=='native-quiz-progression' else 'original_unstarted_timer' if (self.compare or {}).get('kind')=='native-timer-transport' else 'original_unrevealed_board_tile' if (self.compare or {}).get('kind')=='native-board-turn' else 'original_shadow_workspace' if (self.compare or {}).get('kind')=='native-shadow-translation' else 'native_verified_result_preview' if self.default_hook else 'native_before_action' if self.native else 'archived_result_teaser',comparison=self.compare,readoutOpening=(self.readout_question or {}).get("mode"),
           metricSecondary=bool((self.readout_design or {}).get("secondary")),hookFromBrief=self.hook,inputExcerpt=self.anchor,matchConfidence=self.match,matchedNativeRegion=self.tracked,
           actualAddedPixelGroups=[dict(region=[round(float(x),5) for x in r],changedSamples=n) for r,n in self.geom],
           note='Visual matching uses only source frames. Not a claim that cuts were one uninterrupted session.')
