"""One bounded in-memory canvas fixture; no browser, files, repository or network."""
import base64
import io
import unittest

from PIL import Image, ImageDraw
from tools import ink_surface as ink

VIEW=(1600,1000)
BOX=(310,145,960,640)
SIZE=BOX[2:]
KEY='canvas-0-960x640'
ROW=dict(id=KEY,inkKey=KEY,tag='canvas',type='canvas',i=20000,box=list(BOX))


def art(*paths,fill=False):
    image=Image.new('RGB',SIZE,'white')
    brush=ImageDraw.Draw(image)
    if fill:brush.rectangle((0,0,*SIZE),fill='#101828')
    for path in paths:
        brush.line([(round(x*SIZE[0]),round(y*SIZE[1])) for x,y in ink.PATHS[path]],fill='#15599a',width=11,joint='curve')
    return image


def record(canvas):
    b=canvas.resize((ink.RW,ink.RH),Image.Resampling.BILINEAR).tobytes()
    return dict(kind='ink-canvas',key=KEY,canvasIndex=0,box=list(BOX),size=list(SIZE),
                viewport=list(VIEW),grid=[ink.RW,ink.RH],raster=base64.b64encode(b).decode('ascii'))


def jpeg(canvas, *, elsewhere=False):
    screen=Image.new('RGB',VIEW,'#e6e9ed')
    screen.paste(canvas,BOX[:2])
    if elsewhere:ImageDraw.Draw(screen).rectangle((20,200,230,730),fill='#ff0080')
    stream=io.BytesIO()
    screen.save(stream,'JPEG',quality=92)
    return stream.getvalue()


def run(old,new,*,visible=None,elsewhere=False):
    if visible is None:visible=new
    oldframe=jpeg(old);frame=jpeg(visible,elsewhere=elsewhere)
    return dict(surfaces=[[record(old)],[record(new)],[record(new)]],
                frames=[(0,oldframe),(1,frame),(2,frame)])


def confirm(quiet,act,replay,path):
    return ink.verify(quiet,act,replay,[dict(row=ROW,op='ink',value=path)])


class AuthoredRibbonBrowser(unittest.TestCase):
    def test_adjacent_active_ribbon_and_visible_sheet_are_bound_to_original_canvas(self):
        from playwright.sync_api import sync_playwright
        def document(label,pressed,second=False):
            buttons=('<button type="button" aria-pressed="'+pressed+'">Pen</button>'+
                     ('<button type="button" aria-pressed="true">Brush</button>' if second else ''))
            return ('''<!doctype html><html><head><title>Drawing editor</title>
            <style>body{margin:0}header{height:90px;background:#eee;padding-left:40px}button{width:52px;height:34px;margin-top:11px}
            canvas{display:block;cursor:crosshair;width:1200px;height:770px;margin:20px 0 0 180px}
            </style></head><body><div><header><div>''' + buttons + '''</div></header>
            <main><canvas width="1200" height="770" aria-label="''' + label + '''"></canvas></main></div>
            <script>const c=document.querySelector("canvas").getContext("2d");
            c.fillStyle="#deddd8";c.fillRect(0,0,1200,770);c.fillStyle="#fff";c.fillRect(325,62,535,650);
            </script></body></html>''')
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,
                args=['--disable-background-networking','--disable-sync','--disable-extensions',
                      '--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND',
                      '--proxy-server=http://preview-deny.invalid:9','--proxy-bypass-list=<-loopback>'])
            try:
                for label,pressed,double in (('Whiteboard canvas','true',False),
                                             ('Whiteboard canvas','false',False),
                                             ('Media canvas','true',False),
                                             ('Whiteboard canvas','true',True)):
                    with self.subTest(label=label,pressed=pressed,double=double):
                        ctx=browser.new_context(viewport=dict(width=1600,height=1000),
                                                accept_downloads=False,permissions=[],service_workers='block')
                        try:
                            ctx.route('**/*',lambda route:route.fulfill(body=document(label,pressed,double),
                                      content_type='text/html',headers={'content-security-policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'"})
                                      if route.request.url=='https://preview.invalid/scene.html' else route.abort())
                            page=ctx.new_page()
                            page.goto('https://preview.invalid/scene.html',wait_until='domcontentloaded')
                            facts=ink.candidate_rows(page)
                            if label=='Whiteboard canvas' and pressed=='true' and not double:
                                self.assertEqual(len(facts),1)
                                self.assertEqual(facts[0]['cameraBasis'],'isolated-editor-sheet')
                                self.assertEqual(facts[0]['physicalBox'],[180,110,1200,770])
                                a,b,w,h=facts[0]['box']
                                self.assertTrue(495<a<545 and 160<b<205 and 480<w<535 and 605<h<650)
                            else:
                                self.assertEqual(facts,[])
                        finally:
                            ctx.close()
            finally:
                browser.close()


    def test_separate_brush_size_and_color_can_bind_a_plain_sketchpad(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,
                args=['--disable-background-networking','--disable-sync','--disable-extensions',
                      '--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND',
                      '--proxy-server=http://preview-deny.invalid:9','--proxy-bypass-list=<-loopback>'])
            try:
                cases=[('Sketchpad','brushSize',True,'crosshair',True),
                       ('Dashboard','brushSize',True,'crosshair',False),
                       ('Sketchpad','speed',True,'crosshair',False),
                       ('Sketchpad','brushSize',False,'crosshair',False),
                       ('Sketchpad','brushSize',True,'auto',False)]
                for name,field,color,cursor,wanted in cases:
                    with self.subTest(title=name,field=field,color=color,cursor=cursor):
                        doc=('<!doctype html><html><head><title>'+name+'</title><style>'
                             'body{margin:0;display:flex}.rail{width:90px;height:700px}'
                             'canvas{width:1200px;height:720px;cursor:'+cursor+'}'
                             'input{width:64px;margin:6px}input[type=color]{height:25px}'
                             '</style></head><body><div class="rail">'
                             '<input type="range" min="1" max="30" value="4" id="'+field+'">'
                             +('<input type="color">' if color else '')+
                             '</div><div><canvas width="1200" height="720"></canvas></div></body></html>')
                        ctx=browser.new_context(viewport=dict(width=1600,height=1000),accept_downloads=False,
                                                permissions=[],service_workers='block')
                        try:
                            ctx.route('**/*',lambda route:route.fulfill(body=doc,content_type='text/html',
                                headers={'content-security-policy':"default-src 'none'; style-src 'unsafe-inline'"})
                                if route.request.url=='https://preview.invalid/scene.html' else route.abort())
                            page=ctx.new_page()
                            page.goto('https://preview.invalid/scene.html',wait_until='domcontentloaded')
                            result=ink.candidate_rows(page)
                            self.assertEqual(bool(result),wanted)
                            if wanted:
                                self.assertNotIn('cameraBasis',result[0])
                                self.assertEqual(result[0]['box'],[90,0,1200,720])
                        finally:
                            ctx.close()
            finally:
                browser.close()


class InkFixture(unittest.TestCase):
    def test_two_real_paths_and_reject_nonlocal_pretence(self):
        empty=art();a=art('ink-a');both=art('ink-a','ink-b')
        first,count=confirm(run(empty,empty),run(empty,a),run(empty,a),'ink-a')
        self.assertGreater(count,10)
        self.assertIsNotNone(first)
        second,_=confirm(run(a,a),run(a,both),run(a,both),'ink-b')
        self.assertIsNotNone(second)
        self.assertNotEqual(first['resultROI'],second['resultROI'])
        self.assertEqual(first['surface']['afterSig'],second['surface']['beforeSig'])
        self.assertEqual(ink.mark_at([record(both)],first['surface']),first['surface']['markAfterSig'])
        self.assertEqual(ink.state_at([record(both)],second['surface']),second['surface']['afterSig'])
        # The screenshot must show each native action, never an invisible buffer,
        # background-only illustration, repaint, fake hover, or wrong path replay.
        for negative,good,replay in (
            (run(empty,a),run(empty,a),run(empty,a)),
            (run(empty,empty),run(empty,a,visible=empty),run(empty,a,visible=empty)),
            (run(empty,empty),run(empty,empty,visible=a),run(empty,empty,visible=a)),
            (run(empty,empty),run(empty,a,elsewhere=True),run(empty,a,elsewhere=True)),
            (run(empty,empty),run(empty,a),run(empty,both)),
            (run(empty,empty),run(empty,art(fill=True)),run(empty,art(fill=True))),
        ): self.assertEqual(confirm(negative,good,replay,'ink-a')[0],None)

    def test_verified_sheet_and_only_repeatable_original_ribbon_enablement(self):
        from copy import deepcopy
        empty=art()
        a=art('ink-a')
        physical=[50,120,1450,830]
        own=dict(ROW,cameraBasis='isolated-editor-sheet',physicalBox=physical)
        undo=dict(name='Undo',key='undo',box=[80,65,34,34],disabled=True)
        select=dict(name='Select all',key='select',box=[135,65,34,34],disabled=True)

        def specimen(after,enable):
            clip=run(empty,after)
            for i,frames in enumerate(clip['surfaces']):
                frames[0]['cameraBasis']='isolated-editor-sheet'
                frames[0]['physicalBox']=physical[:]
                frames[0]['ribbonStatus']=[dict(btn,disabled=not (i and enable)) for btn in (undo,select)]
                if i and enable:
                    t,buf=clip['frames'][i]
                    with Image.open(io.BytesIO(buf)) as before:
                        out=before.convert('RGB')
                    d=ImageDraw.Draw(out)
                    for x in (89,144):
                        d.rectangle((x,74,x+7,81),fill='#484848')
                    s=io.BytesIO();out.save(s,'JPEG',quality=92)
                    clip['frames'][i]=(t,s.getvalue())
            return clip

        cases=[specimen(empty,False),specimen(a,True),specimen(a,True)]
        plan=[dict(row=own,op='ink',value='ink-a')]
        good,px=ink.verify(*cases,plan)
        self.assertIsNotNone(good)
        self.assertGreater(px,24)
        self.assertEqual(good['surface']['physicalBox'],physical)
        self.assertEqual(ink.state_matches(cases[1]['surfaces'][-1],good['surface']),True)
        for which in ('other_button','no_hover_negative','changed_paper','different_key'):
            c,native,replay=deepcopy(cases)
            if which=='other_button':
                native["surfaces"][1][0]['ribbonStatus'][0]['name']='Delete'
            elif which=='no_hover_negative':
                c["surfaces"][1][0]['ribbonStatus'][0]['disabled']=False
            elif which=='changed_paper':
                native["surfaces"][1][0]['physicalBox'][1]-=5
            else:
                replay["surfaces"][1][0]['ribbonStatus'][0]['key']='unrelated'
            self.assertIsNone(ink.verify(c,native,replay,plan)[0],which)

    def test_viewport_edge_canvas_with_real_path_but_not_a_crop_or_repaint(self):
        whole=[0,52,1600,948]
        key='canvas-0-1600x948'
        blank=Image.new('RGB',(1600,948),'white')
        paint=blank.copy()
        ImageDraw.Draw(paint).line([(round(x*1600),round(y*948)) for x,y in ink.PATHS['ink-a']],fill='#123655',width=19)
        old=record(blank);new=record(paint)
        for obj in old,new:obj.update(key=key,box=whole,size=whole[2:])
        def capture(t0,t1,image):
            screen=Image.new('RGB',VIEW,'#e6e9ed')
            screen.paste(image,tuple(whole[:2]))
            def encode(im):
                b=io.BytesIO();im.save(b,'JPEG',quality=92);return b.getvalue()
            before=screen.copy();before.paste(blank,tuple(whole[:2]))
            a,b=encode(before),encode(screen)
            return dict(surfaces=[[t0],[t1],[t1]],frames=[(0,a),(1,b),(2,b)])
        still=capture(old,old,blank); drawn=capture(old,new,paint)
        plan=[dict(row={**ROW,'inkKey':key,'id':key,'box':whole},op='ink',value='ink-a')]
        self.assertIsNotNone(ink.verify(still,drawn,drawn,plan)[0])
        cropped={**new,'box':[-.1,52,1600,948]}
        self.assertIsNone(ink.verify(still,capture(old,cropped,paint),drawn,plan)[0])
        gray=paint.copy();ImageDraw.Draw(gray).rectangle((800,150,1240,500),fill='#83949c')
        repainted=capture(old,new,gray)
        self.assertIsNone(ink.verify(still,repainted,repainted,plan)[0])

    def test_only_a_compact_observed_hover_status_is_ignored(self):
        empty=art();drawn=art('ink-a')
        def status(im, x=785, y=608, color='#286a75'):
            out=im.copy()
            ImageDraw.Draw(out).rectangle((x,y,x+135,y+10),fill=color)
            return out
        control=run(empty,status(empty))
        actual=run(empty,status(drawn))
        checked,count=confirm(control,actual,actual,'ink-a')
        self.assertIsNotNone(checked)
        blank_proof,blank_count=confirm(run(empty,empty),run(empty,drawn),run(empty,drawn),'ink-a')
        self.assertEqual(checked['surface']['afterSig'],blank_proof['surface']['afterSig'])
        self.assertEqual(checked['surface']['markAfterSig'],blank_proof['surface']['markAfterSig'])
        self.assertEqual(checked['resultROI'],blank_proof['resultROI'])
        self.assertEqual(count,blank_count)
        ghost=empty.copy()
        ImageDraw.Draw(ghost).ellipse((278,203,310,231),fill='#143b55')
        self.assertIsNone(confirm(run(empty,ghost),actual,actual,'ink-a')[0])
        moved=run(empty,status(drawn,x=625))
        self.assertIsNone(confirm(control,moved,moved,'ink-a')[0])
        discolored=run(empty,status(drawn,color='#d31072'))
        self.assertIsNone(confirm(control,discolored,discolored,'ink-a')[0])
        # Same location and direction but a different phase is not the proved hover.
        early_only={k:list(v) for k,v in control.items()}
        early_only['surfaces'][2]=early_only['surfaces'][0]
        early_only['frames'][2]=(2,early_only['frames'][0][1])
        self.assertIsNone(confirm(early_only,actual,actual,'ink-a')[0])

    def test_antialias_fits_the_witness_but_not_a_different_stroke(self):
        empty=Image.new('RGB',SIZE,'#999999')
        def draw(base,path='ink-a',width=14,dx=0,dy=0,color='#164268',limit=None):
            paper=base.copy()
            points=[(round(x*SIZE[0])+dx,round(y*SIZE[1])+dy) for x,y in ink.PATHS[path]]
            ImageDraw.Draw(paper).line(points[:limit],fill=color,width=width,joint='curve')
            return paper
        p=draw(empty)
        q=draw(empty,width=15,dx=2,dy=-1,color='#174b6f')
        seed,count=confirm(run(empty,empty),run(empty,p),run(empty,q),'ink-a')
        self.assertIsNotNone(seed)
        self.assertGreaterEqual(seed['nativeStrokeJaccard'],.57)
        self.assertGreater(count,10)
        surface=seed['surface']
        self.assertTrue(ink.state_matches([record(q)],surface))
        self.assertNotEqual(ink.mark_at([record(q)],surface),surface['markAfterSig'])
        self.assertTrue(ink.compatible(surface,confirm(run(empty,empty),run(empty,q),run(empty,p),'ink-a')[0]['surface']))
        for other in (draw(empty,dx=55,dy=27),draw(empty,limit=2),
                      draw(empty,color='#e4e8ee'),draw(empty,width=54),draw(empty,path='ink-b')):
            self.assertIsNone(confirm(run(empty,empty),run(empty,p),run(empty,other),'ink-a')[0])
            self.assertFalse(ink.state_matches([record(other)],surface))
        self.assertIsNone(confirm(run(empty,p),run(empty,p),run(empty,q),'ink-a')[0])
        # The already-proved first line may rasterize differently in each cold
        # session; its bytes must not change within any of those sessions.
        pq=draw(p,'ink-b')
        qq=draw(q,'ink-b',width=15,dx=1,dy=1)
        plan=[dict(row=ROW,op='ink',value='ink-b')]
        self.assertIsNone(ink.verify(run(p,p),run(p,pq),run(q,qq),plan)[0])
        later,_=ink.verify(run(p,p),run(p,pq),run(q,qq),plan,prior=surface)
        self.assertIsNotNone(later)
        self.assertTrue(ink.state_matches([record(qq)],later['surface']))
        self.assertEqual(ink.mark_at([record(q)],surface),ink.mark_at([record(qq)],surface))
        self.assertIsNone(ink.verify(run(p,p),run(p,pq),run(q,pq),plan,prior=surface)[0])

    def test_thin_native_stroke_uses_new_grid_not_an_old_receipt(self):
        whole=[0,52,1600,948];key='canvas-0-1600x948'
        blank=Image.new('RGB',(1600,948),'white')
        narrow=blank.copy()
        ImageDraw.Draw(narrow).line(
            [(round(x*1600),round(y*948)) for x,y in ink.PATHS['ink-a']],fill='#122545',width=3)
        prev=record(blank);after=record(narrow)
        for r in (prev,after):r.update(key=key,box=whole,size=[1600,948])
        def screen(img):
            board=Image.new('RGB',VIEW,'#e6e9ed');board.paste(img,(0,52))
            b=io.BytesIO();board.save(b,'JPEG',quality=92);return b.getvalue()
        raw0,raw1=map(screen,(blank,narrow))
        ready=dict(surfaces=[[prev],[after],[after]],frames=[(0,raw0),(1,raw1),(2,raw1)])
        hover=dict(surfaces=[[prev]]*3,frames=[(0,raw0),(1,raw0),(2,raw0)])
        plan=[dict(row={**ROW,'id':key,'inkKey':key,'box':whole},op='ink',value='ink-a')]
        final,count=ink.verify(hover,ready,ready,plan)
        self.assertIsNotNone(final)
        self.assertGreater(count,11)
        self.assertTrue(ink.state_matches([after],final['surface']))
        historical={**final['surface'],'scope':'two-fixed-stroke-tubes'}
        self.assertFalse(ink.state_matches([after],historical))
        self.assertFalse(ink.compatible(final['surface'],historical))
        self.assertIsNone(ink.mark_at([after],historical))


if __name__=='__main__':
    unittest.main()
