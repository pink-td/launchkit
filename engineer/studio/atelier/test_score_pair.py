from unittest import TestCase
from score_pair import contrast, validate_pair, check_ruling


def events(track, beats, tempo=90, shift=0, cycle=4):
    return dict(bpm=tempo,parts=[dict(cycle=cycle,tracks={
        track:[[beat,60+shift,.25,.5] for beat in beats]})])


class ScorePair(TestCase):
    def test_cosmetic_variants_fail(self):
        a=events("felt",[0,1,2,3])
        for b in (events("felt",[0,1,2,3],130),
                  events("sub",[0,1,2,3],shift=12),
                  events("sub",[0,1],cycle=2)):
            with self.assertRaisesRegex(ValueError,"near-identical"):
                contrast(a,b)
        with self.assertRaisesRegex(ValueError,"same licensed"):
            contrast({"licensed":"x"},{"licensed":"x"})

    def test_same_cut_and_distinct_music_required(self):
        a=events("felt",[0,1,2,3])
        b=events("felt",[0,1.5])
        first=dict(clock="c",frames=80,stems=dict(music="first"),hash="a")
        second=dict(first,hash="b",stems=dict(music="second"))
        for bad in (dict(second,clock="older"),dict(second,stems=first["stems"]),dict(second,hash="a")):
            with self.assertRaises(ValueError):
                validate_pair([a,b],[first,bad])
        result=validate_pair([a,b],[first,second])
        self.assertGreater(result["scenes"][0]["rhythmChange"],0)
        self.assertTrue(result["requiresListening"])

    def test_second_draft_retries_in_either_order_and_after_restart(self):
        from score_pair import Drafts
        a=events("felt",[0,1,2,3])
        b=events("felt",[0,1.5])
        for first,second in ("AB","BA"):
            drafts=Drafts()
            drafts.offer(first,"cut",a)
            with self.assertRaisesRegex(ValueError,"near-identical"):
                drafts.offer(second,"cut",a)
            drafts.offer(second,"cut",b)
            drafts.offer(second,"new-cut",a)
            with self.assertRaisesRegex(ValueError,"near-identical"):
                Drafts().offer(second,"cut",a,saved_peer=a)

    def test_requires_limitations_for_both(self):
        data={t+k:t+k for t in "AB" for k in ("opening","turn","ending","limit")}
        check_ruling(data)
        with self.assertRaises(ValueError):
            check_ruling(dict(data,Blimit=data["Alimit"]))
        del data["Alimit"]
        with self.assertRaises(ValueError):
            check_ruling(data)
