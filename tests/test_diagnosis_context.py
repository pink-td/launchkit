"""No-I/O projection test: inflated and foreign evidence must not appear."""
from pathlib import Path
import unittest
from unittest.mock import patch

from backend import diagnosis_context as C


class Context(unittest.TestCase):
    def test_only_exact_archive_bound_gate_and_clip_count(self):
        did='diag-'+'1'*18
        repo='Owner/Repo'
        revision='9'*40
        archive='a'*64
        trial='b'*64
        runner='f'*64
        job=Path('virtual-job')
        source=dict(repo=repo,revision=revision,archiveSha256=archive)
        doc=dict(source,id=did,schema='studio/public-github-diagnosis/v1',stage='result',reason='needs_another_action',status='partial',
                 receiptSha256=trial,runnerSha256=runner,singleActionVerified=True,capturedSteps=99)
        gate=dict(source,runId=did,status='verified',schema='launchkit.offline_trial/v1',
                  runnerSha256=runner,evidence=[])
        narrative=dict(source,id=did,status='partial',schema='launchkit.narrative_capture/v1',
                       sameSession=True,trialSha256=trial,trialRunnerSha256=runner,
                       clip=dict(file='take00.clip',sha256='4'*64,times=[0.,.5,1.],seconds=[0.,.7,1.4]),
                       steps=[dict(id=0,beginFrameIndex=0,resultFrameIndex=2,endFrameIndex=2,
                                   beginSec=0.,resultSec=1.4,endSec=1.4,pixels=142,rawCDPFrames=1,
                                   proof=dict(independentReplays=2,negativeHoverFocusDidNotProduceResult=True))])
        def read(p):
            return {did+'.json':(doc,'d'*64),'trial.json':(gate,trial),
                    'narrative.json':(narrative,'c'*64)}[p.name]
        a=Path('immutable.zip')
        def matches(p,want,_limit):
            return (p,want) in ((a,archive),(job/'narrative'/'take00.clip','4'*64))
        with (patch.object(C,'_safe',side_effect=lambda base,*parts:base.joinpath(*parts)),
              patch.object(C,'_read',side_effect=read),patch.object(C,'_matches',side_effect=matches),
              patch.object(C,'archive_path',return_value=a),patch.object(C,'job_dir',return_value=job),
              patch.object(C,'is_separate',return_value=False),patch.object(C,'_frames',return_value=True)):
            val=C.context(did)
            self.assertTrue(val['archiveBound'])
            self.assertTrue(val['gateBound'])
            self.assertEqual(val['nativeSeedCount'],0)
            self.assertEqual(val['savedSegments'],1)
            self.assertEqual(val['resumeMode'],'replay-pinned-archive')
            narrative['trialSha256']='9'*64
            self.assertEqual(C.context(did)['savedSegments'],0)
            gate['revision']='8'*40
            val=C.context(did)
            self.assertFalse(val['gateBound'])
            self.assertEqual(val['nativeSeedCount'],0)
            self.assertEqual(val['savedSegments'],0)
