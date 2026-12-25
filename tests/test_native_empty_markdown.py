import copy
import io
import unittest

from PIL import Image, ImageDraw
from tools import native_empty_markdown as K


def snap(t,style):
    im=Image.new('RGB',(1600,1000),'white')
    p=ImageDraw.Draw(im)
    if style=='plain':
        p.rectangle((111,101,161,108),fill='#242424')
    elif style=='heading':
        p.rectangle((111,104,271,126),fill='#242424')
    elif style=='literal':
        p.rectangle((102,98,159,107),fill='#333333')
    stream=io.BytesIO()
    im.save(stream,'JPEG',quality=92)
    return t,stream.getvalue()


def model(t,kind):
    read=kind in ('heading','plain')
    text={'blank':'','literal':K.SOURCE,'input':K.SAMPLE,'heading':K.SAMPLE,'plain':K.SAMPLE}[kind]
    return dict(id='editor',modeId='format-mode',edit='edit',view='view',value='view' if read else 'edit',
                box=[100,80,1100,780],modeBox=[800,18,80,35],editable=not read,stamp=t,text=text,
                heading={'text':K.SAMPLE,'box':[108,100,170,33]} if kind=='heading' else None)


def run(stamp,negative=False):
    target='plain' if negative else 'heading'
    return dict(control=negative,original='https://preview.invalid/editor.html',before=model(stamp,'blank'),
                typed=model(stamp,'input' if negative else 'literal'),viewed=model(stamp,target),
                settled=model(stamp,target),typedAt=2,at=4,screenshots=[
                  snap(1,'blank'),snap(3,'plain' if negative else 'literal'),snap(5,target),snap(6,target)])


class TestMarkdown(unittest.TestCase):
    def test_bound_replays_and_pixel_proof(self):
        cases=(run(100,True),run(200),run(300))
        plan=[dict(op=K.OP,value=K.PROBE,row=dict(id='format-mode',markdownEditorId='editor',box=[800,18,80,35]))]
        check,px=K.verify(*cases,plan)
        self.assertGreater(px,90)
        self.assertEqual(check['matched'],[K.SAMPLE])
        self.assertIs(check['surface']['persistenceProved'],False)
        for mut in ('wrong_heading','same_document','new_widget','still_editable','control_formats','blank_picture',
                    'moved_heading','other_origin','wrong_initial','wrong_order','wrong_plan'):
            with self.subTest(mut=mut):
                n,a,b=copy.deepcopy(cases)
                job=copy.deepcopy(plan)
                if mut=='wrong_heading':
                    a['settled']['heading']['text']='Some other heading'
                elif mut=='same_document':
                    b=run(200)
                elif mut=='new_widget':
                    a['settled']['id']='another-editor'
                elif mut=='still_editable':
                    a['settled']['editable']=True
                elif mut=='control_formats':
                    n['settled']['heading']={'text':K.SAMPLE,'box':[108,100,170,33]}
                elif mut=='blank_picture':
                    b['screenshots']=[snap(1,'blank'),snap(3,'literal'),snap(5,'blank'),snap(6,'blank')]
                elif mut=='moved_heading':
                    b['settled']['heading']['box'][1]+=20
                elif mut=='other_origin':
                    b['original']='https://example.invalid/editor.html'
                elif mut=='wrong_initial':
                    n['before']['text']='previous work'
                elif mut=='wrong_order':
                    a['at']=8
                else:
                    job[0]['row']['markdownEditorId']='unrelated'
                self.assertEqual(K.verify(n,a,b,job),(None,0))


    def test_retained_raw_source_and_rerender_not_automatic_format_claim(self):
        cases=(run(100,True),run(200),run(300))
        controls=[]
        for i,ts in enumerate((450,550,650)):
            team=model(ts,'plain' if i==0 else 'heading')
            raw=dict(team,text=K.SAMPLE if i==0 else K.SOURCE,heading=None)
            controls.append(dict(reopened=team,retainedSource=raw,restoredView=team,shot=snap(8,'plain' if i==0 else 'heading')))
        self.assertEqual(K.verify_retained(*cases,controls),dict(sameOriginalSourceAfterReload=True,
                             explicitNativeRerenderAfterReload=True,independentPositiveReloads=2,
                             automaticHeadingPersistenceClaimed=False))
        for kind in ('missing_marker','same_stamp','different_name','fake_rerender','blank_replay'):
            with self.subTest(kind=kind):
                facts=copy.deepcopy(controls)
                if kind=='missing_marker':
                    facts[2]['retainedSource']['text']=K.SAMPLE
                elif kind=='same_stamp':
                    for key in ('reopened','retainedSource','restoredView'):
                        facts[2][key]['stamp']=200
                elif kind=='different_name':
                    facts[1]['retainedSource']['id']='wrong-owner'
                elif kind=='fake_rerender':
                    facts[2]['restoredView']=model(650,'plain')
                else:
                    facts[2]['shot']=snap(8,'blank')
                self.assertIsNone(K.verify_retained(*cases,facts))
