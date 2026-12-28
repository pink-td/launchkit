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
