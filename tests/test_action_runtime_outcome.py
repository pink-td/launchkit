import unittest
from tools.offline_trial import rejection_after_replay


class ActionRuntimeOutcomeTest(unittest.TestCase):
    def test_use_only_increment_repeated_in_both_treatments(self):
        def run(n):
            return {"errors":{"page_error":n}}
        reason='action_raised_repeatable_preview_error'
        self.assertEqual(rejection_after_replay(run(0),run(3),run(4)),reason)
        self.assertEqual(rejection_after_replay(run(2),run(3),run(3)),reason)
        self.assertIsNone(rejection_after_replay(run(0),run(1),run(0)))
        self.assertIsNone(rejection_after_replay(run(2),run(3),run(2)))
        self.assertIsNone(rejection_after_replay(run(0),run(True),run(True)))
