"""Product-level regression: stage boundaries, source pin, truthful claims, final pixels."""
import io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image,ImageDraw
from backend import github_trial as G
from backend.cinema.frame_check import compare
from backend.product_brief import brief,relate
from backend.core import DATA
class ProductCampaign(unittest.TestCase):
    def test_public_commit_only_and_no_private_credentials(self):
        sha='a'*40
        self.assertEqual(G.parse_input('https://github.com/octo/app/commit/'+sha),('octo/app',sha))
        self.assertEqual(G.parse_input('octo/app/'),('octo/app',None))
        for url in ('http://127.0.0.1/foo','https://github.com.x.invalid/a/b','https://user@github.com/a/b','https://github.com/a/b?token=x','https://github.com/a/b/tree/main','../escape','https://github.com/a/%62','ssh://git@github.com/a/b','https://github.com:443/a/b'):
            with self.subTest(url=url),self.assertRaises(G.GateError):G.parse_input(url)
    def test_no_redirect_even_between_public_endpoints(self):
        with self.assertRaisesRegex(G.GateError,'redirect_refused'):G.StopRedirect().redirect_request(None,None,None,None,None,None)
    def test_local_research_separates_readme_claim_from_observed_feature(self):
        with tempfile.TemporaryDirectory(dir=DATA/'tmp') as temp:
            p=Path(temp)/'src.zip';rev='d'*40;stem='sample-'+rev+'/'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr(stem+'README.md','# Sample\n\nCompare input amounts with a computed shipping total.\n')
                z.writestr(stem+'index.html','<title>Sample</title><meta name="description" content="A delivery cost estimator for packages.">')
            b=brief(p,'app/sample',rev);self.assertEqual(b['documentedPosition'],'A delivery cost estimator for packages.');self.assertFalse('verifiedWorkflow' in b)
            self.assertIsNone(b['customerSegment'])
            with self.assertRaises(ValueError):relate(b,[{'actions':[],'visibleResult':'12'}])
    def test_decoded_result_rejects_blank_or_wrong_pixels(self):
        raw=Image.new('RGB',(200,75),'white');d=ImageDraw.Draw(raw);d.text((10,15),'Result 0050 / 520 units',fill='black');d.rectangle((30,40,160,48),fill='navy')
        self.assertGreater(compare(raw,raw)['correlation'],.99)
        with self.assertRaises(ValueError):compare(Image.new('RGB',raw.size,'white'),raw)
        with self.assertRaises(ValueError):compare(raw,Image.new('RGB',raw.size,'white'))
    def test_failed_capture_reports_what_is_missing_and_preserved(self):
        d={'stage':'capture','archiveSha256':'abc'};G.recovery(d)
        self.assertTrue(d['recovery']['reusePinnedSnapshot']);self.assertTrue(d['recovery']['retainPriorEvidence']);self.assertTrue(d['recovery']['missing'])
