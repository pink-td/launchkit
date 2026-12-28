from unittest import TestCase
from plates import layer_options, tracks


class Fallback(TestCase):
    def setUp(self):
        self.take=dict(raw="original")
        self.e=dict(id=4,at=1.1,until=2.2,changed=[12,16,440,120],op="click")
        self.request=[dict(event=4,kind="result",purpose="show change")]
        self.result=dict(objects=[],issues=[[4,"uncertain silhouette"]])

    def test_flattened_canvas_has_no_actor(self):
        info=layer_options(self.request,self.result,self.take,[self.e],[4])[0]
        self.assertEqual(info["level"],"recorded")
        self.assertEqual(info["source"],"original")
        self.assertEqual(info["range"],[1.1,2.2])
        self.assertEqual(info["region"],self.e["changed"])
        self.assertEqual(tracks(dict(events=[],scenes=[]),self.result,dict(carry=[dict(id="anchor-4-2")])),[])

    def test_blocked_event_and_other_object_cannot_substitute(self):
        self.result.update(source="original",objects=[dict(id="anchor-4-0",event=4)])
        def level(usable):
            return layer_options(self.request,self.result,self.take,[self.e],usable)[0]["level"]
        self.assertEqual(level([4]),"recorded")
        self.assertEqual(level([]),"unavailable")
        self.result["objects"][0]["id"]="anchor-4-2"
        self.assertEqual(level([4]),"independent")
        self.result["source"]="previous"
        self.assertNotEqual(level([4]),"independent")
