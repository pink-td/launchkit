import copy
import unittest
from PIL import Image,ImageDraw

from tools.committed_sort_import_proof import accepted_binding, identity
from tools.committed_sort_sample import BUILTIN_CLASS, builtin
from tools.native_table_sort_widgets import same_reflow_slot
from tools.native_table_sort_proof import _native_migrated


class CommittedSortLinkTests(unittest.TestCase):
    def test_only_same_native_chooser_and_unchanged_input_rows_bind(self):
        rows=[["Notebook","24"],["Shelf","5"],["Binder","58"]]
        sample=dict(archivePath="demo.csv",documentPath="README.md",sha256="1"*64,bindingSha256="2"*64,
                    headers=["Product","Quantity"],rows=rows)
        start=dict(stamp=100.25,header=(("Product",),("Quantity",)),matrix=tuple(map(tuple,rows)))
        receipt=dict(key=sample["bindingSha256"],sha256=sample["sha256"],stamp=start["stamp"],
                     sourceClass="committed-anonymous-example",sameDocument=True,control=False,fileDelivered=True)
        fixture=dict(committedSortSample=sample,committedSortImport=receipt)
        self.assertEqual("2"*64,accepted_binding(fixture,start))
        self.assertIsNone(accepted_binding(fixture,dict(start,stamp=100.40)))
        self.assertIsNone(accepted_binding(fixture,dict(start,matrix=tuple(reversed(start["matrix"])))))
        for delta in (dict(fileDelivered=False),dict(control=True),dict(sha256="3"*64),
                      dict(key="4"*64),dict(sameDocument=False),dict(sourceClass="unspecified")):
            wrong=copy.deepcopy(fixture);wrong["committedSortImport"].update(delta)
            self.assertIsNone(accepted_binding(wrong,start))

    def test_existing_anonymous_fixture_cannot_be_relabeled_as_author_data(self):
        fixture=builtin()
        proved=identity(fixture)
        self.assertEqual(BUILTIN_CLASS,proved["sourceClass"])
        self.assertIsNone(proved["archivePath"])
        self.assertEqual(4,len(proved["rows"]))
        self.assertIsNone(identity(dict(fixture,sourceClass="committed-anonymous-example")))
        self.assertIsNone(identity(dict(fixture,archivePath="sample.csv",documentPath="README.md")))
        changed=copy.deepcopy(fixture)
        changed["rows"][0][1]="200"
        self.assertIsNone(identity(changed))

    def test_header_reflow_stays_in_its_native_slot(self):
        before=[640,370,390,50]
        self.assertTrue(same_reflow_slot(before,[650,370,370,50]))
        self.assertFalse(same_reflow_slot(before,[733,370,370,50]))
        self.assertFalse(same_reflow_slot(before,[650,382,370,50]))
        self.assertFalse(same_reflow_slot(before,[655,370,318,50]))

    def test_small_glyph_registration_is_not_a_match_for_old_occupant(self):
        old=Image.new("L",(42,44),0)
        ImageDraw.Draw(old).rectangle((9,19,32,23),fill=255)
        moved=Image.new("L",(42,44),0)
        draw=ImageDraw.Draw(moved)
        draw.rectangle((14,10,18,35),fill=255)
        draw.rectangle((24,10,28,26),fill=255)
        shown=Image.new("L",(42,44),0)
        shown.paste(moved,(2,-1))
        self.assertTrue(_native_migrated(moved,old,[shown,shown,shown,shown],register=True))
        self.assertFalse(_native_migrated(moved,old,[old,old,old,old],register=True))
        self.assertFalse(_native_migrated(moved,old,[shown,old,shown,old],register=True))
