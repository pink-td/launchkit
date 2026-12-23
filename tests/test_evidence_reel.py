"""Offline deterministic tests, never touching source jobs, account credentials or Docker."""
import hashlib, json, os, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from backend import evidence_reel as E
from backend.core import ROOT,DATA,cfg,BRANCH_ID

class EvidenceReel(unittest.TestCase):
    def sample(self,i,op,**kwargs):
        return dict(id=i,op=op,hash=str(i),before='a',after='b',pixels=75,label='Run',value='',change='',**{})|kwargs
    def test_select_preserves_intermediate_output_and_order(self):
        rows=[self.sample(0,'fill',value='blue card'),self.sample(1,'click',change='Options'),self.sample(2,'click',change='Saved blue card'),self.sample(3,'click',change='Filtered results')]
        self.assertEqual([r['id'] for r in E.select({'verified':{'resultId':3}},rows)],[0,2,3])
    def test_reject_nonobserved_or_repeated_result(self):
        rows=[self.sample(0,'fill'),self.sample(1,'click',before='x',after='x')]
        with self.assertRaisesRegex(ValueError,'outcome'):E.select({'verified':{'resultId':1}},rows)
        rows[1].update(before='y',hash=rows[0]['hash'])
        with self.assertRaisesRegex(ValueError,'Repeated'):E.select({'verified':{'resultId':1}},rows)
    def test_missing_source_rejects_traversal(self):
        for bad in ('..','../foo',str(ROOT.parent),'a/b'):
            with self.assertRaises(ValueError):E.source(bad)
            if bad!='a/b':
                with self.assertRaises(ValueError):E.secure(ROOT/'workbench',bad)
    def test_media_archive_checksum_and_members(self):
        with tempfile.TemporaryDirectory(dir=DATA/'tmp') as temp:
            b=Path(temp);p=b/'take00.clip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('0.jpg',b'a');z.writestr('1.jpg',b'b')
            r=dict(id=0,file=p.name,times=[0,1],point=[.2,.3],effect=[.3,.4,.5,.2],control=[.2,.2,.2,.2],hash=E.sha(p))
            self.assertIs(E.valid_row(b,r),r)
            with self.assertRaisesRegex(ValueError,'checksum'):E.valid_row(b,r|{'hash':'0'*64})
            with self.assertRaisesRegex(ValueError,'timestamps'):E.valid_row(b,r|{'times':[0,1,.8]})
            with zipfile.ZipFile(p,'a') as z:z.writestr('unexpected',b'x')
            with self.assertRaisesRegex(ValueError,'archive'):E.valid_row(b,r|{'hash':E.sha(p)})
    def test_model_credentials_not_inherited(self):
        with patch.dict(os.environ,{'PRODUCT_API_KEY':'fake','VISION_BASE_URL':'unused'}):
            self.assertNotIn('PRODUCT_API_KEY',cfg());self.assertNotIn('VISION_BASE_URL',cfg())
        self.assertEqual(DATA,ROOT/'workbench')
        self.assertEqual(BRANCH_ID,hashlib.sha256(('dot-studio-v1:'+str(ROOT)).encode()).hexdigest()[:24])
    def test_review_candidates_distinct_from_holdouts(self):
        ids=[r['id'] for r in E.sources()]
        self.assertEqual(len(ids),len(set(ids)))
        for sid in ids:
            base,j,intent,rows=E.source(sid)
            self.assertEqual(base.parent,ROOT/'library')
            self.assertTrue(j['builder']['verified'] and j['screening']['passed'])
    def test_configured_scratch_owned_or_copy_local(self):
        p=E.scratch_root()
        if p!=DATA/'tmp':
            self.assertEqual(p.parent,Path('D:/'))
            self.assertEqual(json.loads((p/'.studio-dot-owner.json').read_text())['instance'],BRANCH_ID)
