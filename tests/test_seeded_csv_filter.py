import copy
import unittest
from tools import seeded_csv_filter as F
from tools.local_samples import dataset

class SeededCsv(unittest.TestCase):
    def test_query_chooses_first_unique_label_not_dataset_specific(self):
        self.assertEqual(F.choice(dataset(F.KEY)['rows'][1:]),'Amber')
        self.assertEqual(F.choice([('River',),('Riverside',),('Harbor 22',),('Ridge',)]),'Riverside')
        self.assertIsNone(F.choice([('A',),('xx',),('abcdef',),('abcdef',)]))

    def test_seed_requires_actual_import_receipt_and_known_payload(self):
        seed={'syntheticInput':dataset(F.KEY)['identity'],'surface':dict(
            id='list:2',key='list:2',kind='list',scope='in_session',
            evidence='known_synthetic_rows_with_native_cell_pixels',before={'matchingRows':0},
            after={'matchingRows':4},afterSig='e'*64)}
        self.assertTrue(F.seed_data(seed))
        for mutation in ('file','unverified','fake_count','unidentified_table'):
            bad=copy.deepcopy(seed)
            if mutation=='file':bad['syntheticInput']={'source':'user-import'}
            elif mutation=='unverified':bad['surface']['evidence']='text-echo'
            elif mutation=='fake_count':bad['surface']['after']={'matchingRows':1}
            else:bad['surface']['id']='wrong'
            self.assertIsNone(F.seed_data(bad))

    def test_only_explicit_original_table_ownership_can_scope_observed_words(self):
        from unittest.mock import Mock
        vis=[('1',[12,30,8,14]),('Amber',[48,30,28,14]),('12',[90,30,20,14]),('9',[132,30,10,14])]
        grid=Mock()
        grid.evaluate.return_value=[1,2,3]
        # Both genuine numeric data cells remain; no lexical exclusion.
        self.assertEqual(F._table_owned_words(grid,vis),vis[1:])
        grid.evaluate.assert_called_once_with(F._OWNED_CELLS,vis)
        for ids in ([1,1],[1,3,2],[-1],[False],[4],None):
            grid.evaluate.return_value=ids
            self.assertEqual(F._table_owned_words(grid,vis),[])
