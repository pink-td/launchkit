"""A pickup may reuse verified inputs, but never assume the new result."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from explorer import Expedition
from writers import pickup_recipe, save, sha


class Pickup(IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        f = self.root / "raw-old"
        f.mkdir()
        self.recipe = dict(commands=[], actions=[dict(op="open", url="local"),
                            dict(op="click", x=42, y=54), dict(op="key", text="Enter", modifiers=0)])
        self.state = dict(url="local", title="form", text="before", error=[], nodes=[], controls="")
        save(f / "recipe.json", self.recipe)
        save(f / "evidence.json", [self.state]*3)
        for name in ("video.bin","time.json","operation.mp4"):
            (f / name).write_bytes(b"fixture")
        save(f/"time.json",dict(events=[]))
        self.take = dict(folder=f.name, mode="component", sourceHash="src",
                         recipeHash=sha(f/"recipe.json"), viewHash=sha(f/"evidence.json"),
                         raw=sha(f/"video.bin"), events=sha(f/"time.json"),
                         measure=dict(digest=sha(f/"operation.mp4")))

    def test_no_cross_revision_or_modified_recipe(self):
        read = lambda **changes: pickup_recipe(self.root, dict(self.take, **changes), "component", "src")
        self.assertTrue(read())
        for change in [dict(sourceHash="other"), dict(mode="stateful"), dict(raw="x"),
                       dict(folder="../raw-old"), dict(viewHash=None)]:
            self.assertIsNone(read(**change))
        save(self.root/"raw-old"/"recipe.json", dict(self.recipe,commands=[{}]))
        self.assertIsNone(read())

    async def test_divergence_stops_before_next_input(self):
        t = SimpleNamespace(path=self.root, note=Mock())
        cam = Expedition(t, None, "raw-new")
        cam.pickup = pickup_recipe(self.root, self.take, "component", "src")
        def step(v, name, actions):
            return dict(actions=actions, state=dict(self.state, text="changed" if len(cam.steps)>=1 else "before"))
        with patch("explorer.op", side_effect=step):
            await cam.resume_pickup()
        self.assertEqual([a["op"] for a in cam.steps], ["open","click"])
        self.assertTrue(t.note.call_args.args[-1]["issue"])
        self.assertFalse((cam.f/"recipe.json").exists())

    async def test_complete_prefix_needs_no_model_or_new_recipe(self):
        t = SimpleNamespace(path=self.root, note=Mock())
        cam = Expedition(t, None, "raw-new")
        cam.pickup = pickup_recipe(self.root, self.take, "component", "src")
        def step(v, name, actions):
            return dict(actions=actions, state=self.state)
        with patch("explorer.op", side_effect=step) as guest:
            await cam.resume_pickup()
        self.assertEqual(guest.call_count, 3)
        self.assertEqual(cam.steps, self.recipe["actions"])
        self.assertFalse(t.note.call_args.args[-1]["issue"])
        self.assertFalse((cam.f/"recipe.json").exists())
