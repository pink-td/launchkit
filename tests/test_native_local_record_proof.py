import unittest
from dataclasses import replace

from tools.native_local_record_proof import Replay, State, prove

ITEM = ('Cedar Ridge field notes', 'work')
BASE = (('records', (('Existing note', 'study'), ('Other note', 'work'))),
        ('other', (('Retain this',),)))
NEXT = (('records', (ITEM, *BASE[0][1])), BASE[1])
URL = 'https://preview.invalid/index.html'


def replay(n, out):
    return Replay(State(URL, n, BASE), State(URL, n, out), State(URL, n+1, out))


class RecordProofTest(unittest.TestCase):
    def test_independent_local_add(self):
        self.assertTrue(prove(replay(1, BASE), [replay(3, NEXT), replay(5, NEXT)],
                              zone='records', item=ITEM))

    def test_reject_loss_reorder_wrong_category_and_wrong_scope(self):
        for rows in (('records', (ITEM, BASE[0][1][1])),
                     ('records', (ITEM, *reversed(BASE[0][1]))),
                     ('records', ((ITEM[0], 'study'), *BASE[0][1])),
                     ('other', (ITEM, *BASE[0][1]))):
            self.assertFalse(prove(replay(1, BASE), [replay(3, NEXT), replay(5, (rows, BASE[1]))],
                                   zone='records', item=ITEM))

    def test_reject_flawed_control_stale_reload_and_gated_navigation(self):
        valid = replay(5, NEXT)
        for positive in (replace(valid, reopened=State(URL, 5, NEXT)),
                         replace(valid, reopened=State(URL, 6, BASE)),
                         replace(valid, reopened=State(URL+'#changed', 6, NEXT)),
                         replay(3, NEXT)):
            self.assertFalse(prove(replay(1, BASE), [replay(3, NEXT), positive],
                                   zone='records', item=ITEM))
        self.assertFalse(prove(replay(1, NEXT), [replay(3, NEXT), valid], zone='records', item=ITEM))
