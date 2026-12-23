from dataclasses import replace
import unittest

from tools.seed_fallback import BoundSeed, Probe, choose


class SeedFallbackTest(unittest.TestCase):
    def test_bounded_choice(self):
        first = BoundSeed(0, "index.html", "a" * 64, "b" * 64, "c" * 64)
        second = replace(first, take_id=1, clip_sha256="d" * 64)
        a = Probe(first, "partial", ["first"], (
            ("result", "new_state_not_linked_to_previous_visible_outcome"),
        ), True, True)
        b = Probe(second, "linked", ["second only"], routing_clean=True, finished=True)
        scenarios = [
            (first, second, a, b, 0, (0, 1), b),
            (first, second, a, replace(b, state="partial"), 0, (0, 1), a),
            (first, second, a, replace(b, state="partial", proof=None,
             failures=(("result", "step_has_no_repeatable_non_echo_result_23"),)), 0, (0, 1), a),
            (first, second, a, replace(b, state="partial", proof=None), 0, (0, 1), None),
            (first, second, a, replace(b, routing_clean=False), 0, (0, 1), None),
            (first, second, a, replace(b, seed=replace(second)), 0, (0, 1), None),
            (first, second, replace(a, state="blocked"), b, 0, (0,), None),
            (first, second, replace(a, proof=None), b, 0, (0,), None),
            (first, second, replace(a, finished=False), b, 0, (0,), None),
            (first, second, replace(a, failures=(("action", "authentication_or_sensitive_surface"),)),
             b, 0, (0,), None),
            (first, replace(second, entry="other.html"), a, b, 0, (0,), a),
            (first, replace(second, trial_sha256="e" * 64), a, b, 0, (0,), a),
            (first, replace(second, archive_sha256="e" * 64), a, b, 0, (0,), a),
            (first, second, a, b, 60, (0,), a),
        ]
        for i, (seed, other, one, two, now, expected_calls, selected) in enumerate(scenarios):
            with self.subTest(i=i):
                calls = []

                def probe(candidate, *, exploration_deadline, followup_limit):
                    calls.append(candidate.take_id)
                    self.assertEqual(exploration_deadline, 65)
                    self.assertEqual(followup_limit, None if candidate is seed else 1)
                    return one if candidate is seed else two

                result = choose(seed, other, probe, deadline=90, final_reserve=25,
                                min_probe_budget=12, clock=lambda: now)
                self.assertEqual(tuple(calls), expected_calls)
                self.assertIs(result.selected, selected)


if __name__ == "__main__":
    unittest.main()
