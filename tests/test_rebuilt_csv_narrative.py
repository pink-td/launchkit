"""No invented initial state or substituted editor in the CSV rebuild route."""
from copy import deepcopy
import unittest
from tools import local_samples
from tools import rebuilt_csv_narrative as flow, replaced_csv_grid_probe as observe
from tools.seed_fallback import BoundSeed


class RebuiltCsvNarrative(unittest.TestCase):
    def setUp(self):
        rows=local_samples.dataset(observe.KEY)["rows"]
        self.opened=dict(kind="native-rebuilt-table-import",scope=observe.IMPORT_SCOPE,
              sameDocument=True,sameSection=False,originalEditorPreviouslyHidden=True,
              key="native-csv-editor:"+"a"*24,beforeSig="1"*64,afterSig="2"*64,
              originalTableAfter=[[str(i+1),*row] for i,row in enumerate(rows[1:])],
              originalHeaderAfter=["#",*rows[0]])
        self.filtered=dict(kind="native-rebuilt-table-filter",scope=observe.FILTER_SCOPE,
              sameDocument=True,sameOriginalEditRegion=True,tableRebuiltByOriginalApp=True,
              originalColumnCount=4,originalRowAfter=["1",*rows[1]])
        self.flow=dict(scope=flow.SCOPE,sameDocument=True,differentOriginalStartAndEditRegions=True,
                       sameOriginalEditRegionForFilter=True,allOriginalFieldsPreserved=4)

    def offered(self, surface):
        rule=dict(op="choose_sample",probe=observe.KEY)
        return BoundSeed(0,"index.html","3"*64,"4"*64,"5"*64,([], [rule], surface))

    def test_requires_original_empty_to_existing_editor_surface(self):
        self.assertTrue(flow.matches(self.offered(self.opened)))
        for changes in (dict(sameDocument=False),dict(sameSection=True),dict(originalEditorPreviouslyHidden=False),
                        dict(beforeSig=None),dict(afterSig=self.opened["beforeSig"]),dict(key="anything")):
            with self.subTest(changes=changes):
                self.assertFalse(flow.matches(self.offered(dict(self.opened,**changes))))

    def test_rebuild_cannot_replace_editor_identity_or_drop_a_real_column(self):
        before=dict(surface=self.opened)
        after=dict(surface=self.filtered,linkage=flow.LINK)
        self.assertTrue(flow.audit_link(self.flow,before,after))
        for changes in (dict(tableRebuiltByOriginalApp=False),dict(sameOriginalEditRegion=False),
                        dict(originalColumnCount=3),dict(originalRowAfter=self.filtered["originalRowAfter"][1:])):
            with self.subTest(changes=changes):
                self.assertFalse(flow.audit_link(self.flow,before,dict(after,surface=dict(self.filtered,**changes))))
        self.assertFalse(flow.audit_link(dict(self.flow,differentOriginalStartAndEditRegions=False),before,after))
        self.assertFalse(flow.audit_link(self.flow,before,dict(after,linkage="unrelated_result")))


if __name__=="__main__":
    unittest.main()
