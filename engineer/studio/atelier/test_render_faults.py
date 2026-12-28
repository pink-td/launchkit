from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from choreography import animatic


class Repair(IsolatedAsyncioTestCase):
    async def test_only_failed_shot_is_rewritten(self):
        t = Mock()
        t.complete = AsyncMock(side_effect=[None, ValueError("SCENE=1 invalid color"), None])
        t.execute = AsyncMock()
        t.snapshot.return_value = {"program":"repaired.js"}
        with patch("choreography.shots",return_value=["scene.0","scene.1","scene.2"]):
            self.assertEqual(await animatic(t), t.snapshot.return_value)
        t.execute.assert_awaited_once()
        self.assertEqual(t.execute.await_args.args[0], "scene.1")
        self.assertIn("invalid color", t.execute.await_args.args[2])
        self.assertTrue(t.execute.await_args.kwargs["fresh"])

    async def test_undetermined_failure_stops(self):
        t = Mock()
        t.complete = AsyncMock(side_effect=[None, ValueError("no source")])
        with patch("choreography.shots",return_value=["scene.0"]):
            with self.assertRaisesRegex(ValueError,"no source"):
                await animatic(t)
        t.execute.assert_not_called()
