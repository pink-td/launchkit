
import unittest

from tools import native_fixed_lane_task as fixed


URL='https://preview.invalid/index.html'
BASE={'To Do': [('Retain first','Original detail'),('Retain second','No changes')],
      'In Progress': [('Keep ongoing','Original detail')],
      'Done': [('Keep completed','Original detail')]}


def record(source,clock):
    return dict(stamp=clock,opener='new-task',group=[
        dict(name=key,records=[dict(text=name,description=body) for name,body in entries])
        for key,entries in source.items()])


def trial(clock,after,*,reopened=None,control=False):
    return dict(url=URL,before=record(BASE,clock),after=record(after,clock),
                reopened=record(after if reopened is None else reopened,clock+1),control=control)


class FixedLaneRecords(unittest.TestCase):
    def test_builtin_probe_is_safe_for_the_native_policy(self):
        from tools.offline_trial import SECRET
        self.assertIsNone(SECRET.search(fixed.PROBE))

    def test_destination_is_inferred_from_two_real_results(self):
        for zone in BASE:
            changed={**BASE,zone:[fixed.SAMPLE,*BASE[zone]]}
            self.assertEqual(fixed.prove(trial(1,BASE,control=True),trial(3,changed),trial(5,changed)),zone)

    def test_wrong_zone_old_card_reorder_wrong_body_unretained_disallowed(self):
        changed={**BASE,'To Do':[*BASE['To Do'],fixed.SAMPLE]}
        bad=[
            trial(5,{**BASE,'Done':[*BASE['Done'],fixed.SAMPLE]}),
            trial(5,{**BASE,'To Do':[*reversed(BASE['To Do']),fixed.SAMPLE]}),
            trial(5,{**BASE,'To Do':[*BASE['To Do'],(fixed.SAMPLE[0],'Substituted detail')]}),
            trial(5,changed,reopened=BASE),
            trial(5,{**changed,'Done':[]}),
        ]
        for replay in bad:
            self.assertIsNone(fixed.prove(trial(1,BASE,control=True),trial(3,changed),replay))
        self.assertIsNone(fixed.prove(trial(1,changed,control=True),trial(3,changed),trial(5,changed)))
