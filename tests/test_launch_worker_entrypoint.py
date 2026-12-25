"""The package launches a fresh -ISB process before inserting .runtime."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
GUARD="""import runpy,sys
class BundledLater:
 def find_spec(self,fullname,path=None,target=None):
  if fullname.split('.')[0] in {'PIL','playwright','cv2','numpy'}:
   raise ModuleNotFoundError('worker imported a bundled dependency before argument parsing: '+fullname)
sys.meta_path.insert(0,BundledLater())
program=sys.argv[1]
sys.argv=[program,'--help']
runpy.run_path(program,run_name='__main__')
"""


class WorkerEntrypointTests(unittest.TestCase):
    def test_trial_and_capture_start_before_loading_bundled_dependencies(self):
        for worker in ('offline_trial.py','narrative_capture.py'):
            with self.subTest(worker=worker):
                p=subprocess.run([sys.executable,'-ISB','-c',GUARD,str(ROOT/'tools'/worker)],cwd=ROOT,
                                 stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
                self.assertEqual(p.returncode,0,p.stderr.decode('utf-8','replace'))
                self.assertIn(b'usage:',p.stdout.lower())


if __name__=='__main__':
    unittest.main()
