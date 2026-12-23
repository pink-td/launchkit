import unittest
from backend.github_trial import narrative_name,GateError,recovery
from tools.narrative_capture import next_plans

class GapTests(unittest.TestCase):
 def test_capture_selector_accepts_only_immutable_local_folder_names(self):
    self.assertEqual(narrative_name({}),'narrative')
    self.assertEqual(narrative_name({'narrativeDir':'narrative-attempt-123456789abc'}),'narrative-attempt-123456789abc')
    for v in ('../narrative','narrative-attempt-1122','D:/scratch','narrative/old','narrative-attempt-123456789ABC'):
        with self.assertRaises(GateError):narrative_name({'narrativeDir':v})
 def test_partial_message_names_missing_second_result(self):
    doc=dict(stage='result',capturedSteps=1,singleActionVerified=True,archiveSha256='a'*64)
    recovery(doc);self.assertTrue(doc['recovery']['reusePinnedSnapshot'])
    self.assertIn('第二个',doc['recovery']['missing'])
 def test_excluded_pair_not_repeated(self):
    from tests.test_offline_trial import control
    r=control();f=[{'specs':[{'op':'click','label':r['label'],'probe':''}],'surface':{'kind':'svg'}}]
    prior={('click',)};self.assertEqual(next_plans([r],f,[r],{(('click',),r['label'])}),[])
