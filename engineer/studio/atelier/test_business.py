import unittest
from copy import deepcopy
from location_unit import state_proof


def trace():
    def read(ts, value):
        return dict(ts=ts, method="GET", status=200, path="/list", result=dict(
            rows=[dict(itemId=0, live=value), dict(itemId=4, live=True)]))
    return [read(1, False), dict(ts=2, method="PATCH", path="/edit", status=200,
            body=dict(itemId=0, live=True), result=dict(success=True)), read(3, True)]


class Business(unittest.TestCase):
    def test_filtered_baseline(self):
        rows = trace()
        filtered = deepcopy(rows[0])
        filtered["result"]["rows"].pop()
        rows.insert(1, dict(filtered, ts=1.5))
        hit, = state_proof(rows)["transitions"]
        self.assertEqual((hit["id"], hit["prior"], hit["control"]), (0, 1.5, 4))
        filtered["result"]["rows"][0]["live"] = True
        self.assertFalse(state_proof(rows)["readWriteRead"])

    def test_reject_unproven_mutation(self):
        for edit in [
            lambda r: r.pop(), lambda r: r.pop(1),
            lambda r: r[2].update(status=500), lambda r: r[0].update(status=403),
            lambda r: r[1].update(result={"success": False}),
            lambda r: r[1].update(result={"code": 409}),
            lambda r: r[2].update(ts=1), lambda r: r[2].update(path="/other"),
            lambda r: r[2]["result"]["rows"].pop(),
            lambda r: r[2]["result"]["rows"].append(dict(itemId=0, live=False)),
            lambda r: r[2]["result"]["rows"][0].update(live=False),
            lambda r: r[2]["result"]["rows"][0].update(live=1),
            lambda r: r[2]["result"]["rows"][0].update(itemId=False),
            lambda r: r[2]["result"]["rows"][1].update(live=False),
            lambda r: r.append(dict(r[0], ts=4)),
            lambda r: r.insert(2, dict(r[1], ts=2.5)),
        ]:
            rows = trace()
            edit(rows)
            self.assertFalse(state_proof(rows)["readWriteRead"], rows)


class Recovery(unittest.TestCase):
    def test_replay_bindings(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from state_replay import environment, restore, sha
        from record import save
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/"raw-x"
            folder.mkdir()
            source = dict(repo="owner/name", web="owner/name", sub=".",
                          source=dict(hash="original"), client=dict(hash="web"))
            save(root/"source.json", source)
            for file in ("lock.json", "app.tgz", "service.py", "contract.md"):
                (root/file).write_bytes(b"first")
            save(root/"build.json", dict(source, lock=sha(root/"lock.json"),
                                         digest=sha(root/"app.tgz")))
            env = environment(root)
            steps = [dict(op="reload")]
            assertions = [dict(id=5)]
            save(folder/"recipe.json", dict(environment=env, actions=steps,
                briefHash="goal", assertions=assertions))
            take = dict(folder=folder.name, mode="stateful", sourceHash="original",
                        briefHash="goal", route=dict(proof=dict(transitions=assertions)))
            with patch("writers.valid_media", return_value=True):
                def replay():
                    return restore(root, take, "original", "goal")
                self.assertEqual(replay()["actions"], steps)
                take["module"] = "unrelated"
                self.assertIsNone(replay())
                take["module"] = env["module"]
                self.assertIsNone(restore(root, take, "other", "goal"))
                self.assertIsNone(restore(root, take, "original", "other"))
                for file in ("contract.md", "service.py"):
                    (root/file).write_bytes(b"changed")
                    self.assertIsNone(replay())
                    (root/file).write_bytes(b"first")
                for file in ("app.tgz", "lock.json"):
                    (root/file).write_bytes(b"changed")
                    with self.assertRaises(ValueError):
                        replay()
                    (root/file).write_bytes(b"first")
                assertions[0]["id"] = 6
                self.assertIsNone(replay())

    def test_duplicate_identity_in_one_row_is_ambiguous(self):
        from state_replay import detail
        row = [["DIV","7",100,60,50,24],["DIV","7",300,60,50,24]]
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            detail(None,[dict(nodes=row)],dict(id=7))
