import unittest
from copy import deepcopy
from tools.replaced_csv_grid_probe import exact,_glyph_frame,start_signature,editor_signature,filter_signature,IMPORT_SCOPE
from tools.local_samples import dataset
class ReplacedGrid(unittest.TestCase):
    def test_exact_four_columns_including_native_ordinal(self):
        h,*r=dataset('sample:csv')['rows']
        f=dict(columns=['#',*h],rows=[['1',*r[0]]],cells=[[[3+30*i,65,18,18] for i in range(4)]])
        self.assertTrue(exact(f,(0,)))
        for row in (r[0],('2',*r[0]),('1','Amber','12','East'),('1','Amber','12','North','extra')):
            self.assertFalse(exact(dict(f,rows=[list(row)]),(0,)))

    def test_narrow_glyph_never_claims_pixels_from_neighboring_cell(self):
        from unittest.mock import patch
        with patch("tools.replaced_csv_grid_probe.D._visible_cell",return_value="verified-original") as take:
            self.assertIsNone(_glyph_frame(b"screen",(10,10,6,12),(10,8,12,16)))
            take.assert_not_called()
            self.assertEqual(_glyph_frame(b"screen",(10,10,6,12),(7,8,16,16)),"verified-original")
            take.assert_called_once_with(b"screen",(8.5,10,9.0,12))

    def test_start_and_edit_require_observed_separate_transition(self):
        before=dict(scope=IMPORT_SCOPE,regionRole='main',startTableCount=0,nativeCsvInput=True,
                    openerRole='button',visibleOpener='Open a CSV file',
                    visibleAuthorPrompt='Drop a CSV file here',
                    promptBox=[10,120,150,20],buttonBox=[10,95,180,80])
        c=start_signature(before);self.assertRegex(c,r'^[a-f0-9]{64}$')
        h,*r=dataset('sample:csv')['rows']
        grid=dict(columns=['#',*h],rows=[[str(i+1),*row] for i,row in enumerate(r)],
                  cells=[[[15+35*i,65+j*22,20,18] for i in range(4)] for j in range(4)])
        self.assertRegex(editor_signature(grid),r'^[a-f0-9]{64}$')
        self.assertNotEqual(c,editor_signature(grid))
        modified=deepcopy(grid);modified['rows'][0][0]='99'
        self.assertIsNone(editor_signature(modified))
        for k,v in (('startTableCount',1),('nativeCsvInput',False),('visibleAuthorPrompt','Start now'),
                    ('regionRole','section'),('visibleOpener','Open an Excel file')):
            self.assertIsNone(start_signature(dict(before,**{k:v})),k)

    def test_filter_signature_links_exact_original_import_and_keeps_ordinal(self):
        h,*r=dataset('sample:csv')['rows']
        start=dict(columns=['#',*h],rows=[[str(i+1),*row] for i,row in enumerate(r)],
                   cells=[[[15+35*i,65+j*22,20,18] for i in range(4)] for j in range(4)])
        result=dict(columns=['#',*h],rows=start['rows'][:1],cells=start['cells'][:1])
        prior=editor_signature(start)
        self.assertIsNone(filter_signature(start,'x'*64,control=True))
        self.assertEqual(filter_signature(start,prior,control=True),prior)
        self.assertNotEqual(filter_signature(result,prior),prior)
        self.assertNotEqual(filter_signature(result,prior),filter_signature(result,'a'*64))
        self.assertIsNone(filter_signature(result,prior,control=True))
        self.assertIsNone(filter_signature(dict(result,rows=[['2',*r[0]]]),prior))
