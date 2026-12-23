from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import api,recording_review as rr

class RecordingRouteTests(TestCase):
    def setUp(self):
        self.c=TestClient(api.app,base_url='http://127.0.0.1:44328')
        self.p='/api/diagnosis/diag-'+'1'*18+'/recording/'+'c'*16+'/assessment'
        self.headers={'x-session':api.token}
    def test_wrong_mode_or_missing_explicit_review_rejected(self):
        for body in ({'mode':'cut'},{'mode':'cut','reviewed':False},{'mode':'other'},{'mode':'compare','url':'https://not-a-source.invalid'}):
            self.assertEqual(self.c.post(self.p,headers=self.headers,json=body).status_code,400)
    def test_no_source_or_no_match_does_not_produce_assisted_cut(self):
        with patch.object(rr,'status',side_effect=ValueError('no local evidence')):
            self.assertEqual(self.c.get(self.p).status_code,404)
        with patch.object(rr,'status',return_value={'state':'reviewed','match':{'status':'unmatched'}}):
            self.assertEqual(self.c.post(self.p,headers=self.headers,json={'mode':'cut','reviewed':True}).status_code,409)
    def test_session_check_still_required(self):
        self.assertNotEqual(self.c.post(self.p,json={'mode':'compare'}).status_code,202)
    def test_successful_queue_is_not_a_rendered_film(self):
        with patch.object(rr,'status',return_value={'state':'not_checked'}),patch.object(rr,'save_state'),patch.object(rr,'run',return_value={'state':'reviewed'}):
            try:
                reply=self.c.post(self.p,headers=self.headers,json={'mode':'compare'})
                self.assertEqual(reply.status_code,202);self.assertNotIn('filmPass',reply.json())
            finally:
                with api.lock:api.reel_task['busy']=False
