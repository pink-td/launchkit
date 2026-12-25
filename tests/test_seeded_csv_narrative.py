"""Contract-level tests for the conservative one-table CSV continuation."""
from dataclasses import replace
from copy import deepcopy
import unittest

from tools import local_samples
from tools.seed_fallback import BoundSeed
from tools import seeded_csv_filter as filtering, native_csv_empty_baseline as opening
from tools import seeded_csv_narrative as flow


class LinkedSeededTable(unittest.TestCase):
    def setUp(self):
        self.key="list:4"
        self.identity=local_samples.dataset(opening.KEY)["identity"]
        self.original=dict(kind="list",id=self.key,key=self.key,scope="in_session",
                           before={"matchingRows":0},after={"matchingRows":4},beforeSig=None,
                           afterSig="2"*64,evidence="known_synthetic_rows_with_native_cell_pixels")
        spec=dict(op="choose_sample",probe=opening.KEY)
        self.take=BoundSeed(0,"index.html","0"*64,"1"*64,"3"*64,(["4 rows"],[spec],self.original))
        self.seed=dict(syntheticInput=self.identity,surface=self.original)
        self.import_proof=dict(surface={**self.original,"beforeSig":"4"*64,
                             "beforeBaselineKind":opening.SCOPE,"originalWorkspaceTransition":True})
        self.filter_proof=dict(filterContinuationScope=filtering.SCOPE,previousSeed=dict(
                             knownInputSha256=self.identity["sha256"],surfaceKey=self.key,afterSig="2"*64),
                             surface=dict(key=self.key,beforeSig="2"*64,afterSig="5"*64,after={"matchingRows":1}))

    def test_only_the_existing_verified_builtin_csv_picker_is_a_seed(self):
        self.assertTrue(flow.matches(self.take))
        self.assertFalse(flow.matches(replace(self.take,payload=(["4 rows"],[{"op":"choose_sample","probe":"sample:json"}],self.original))))
        self.assertFalse(flow.matches(replace(self.take,payload=(["4 rows"],[{"op":"choose_sample","probe":opening.KEY}],dict(self.original,after={"matchingRows":2})))))

    def test_different_table_query_input_or_lineage_are_never_linked(self):
        self.assertTrue(flow.joined(self.import_proof,self.filter_proof,self.seed))
        entries=[("surface","key","list:other"),("surface","beforeSig","8"*64),
                 ("surface","afterSig","2"*64),("surface","after",{"matchingRows":4}),
                 ("previousSeed","knownInputSha256","9"*64)]
        for part,key,val in entries:
            change=deepcopy(self.filter_proof);change[part][key]=val
            with self.subTest(key=key):self.assertFalse(flow.joined(self.import_proof,change,self.seed))
        naive=deepcopy(self.import_proof);naive["surface"]["beforeSig"]=None
        self.assertFalse(flow.joined(naive,self.filter_proof,self.seed))


if __name__=="__main__":
    unittest.main()
