from __future__ import annotations

import unittest

from tools import markup_proof
from tools import native_markup_workspace as m


def facts(phase="welcome", **overrides):
    base = {"phase": phase, "url": "https://preview.invalid/",
            "stamp": 17.0, "mainKey": "id:workspace", "newKey": "dom:0/0", "newBox": [30, 50, 140, 26]}
    if phase != "welcome":
        base.update(sourceKey="id:editor", sourceBox=[0, 50, 500, 600], splitKey="id:split",
                    sourceState="starter")
    if phase == "ready":
        base["previewKey"] = "id:preview"
    return {**base, **overrides}


class Element:
    def __init__(self, page, role):
        self.page = page
        self.role = role

    def as_element(self):
        return self

    def click(self, *, timeout):
        self.page.operations.append(self.role)
        self.page.data["phase"] = "edit" if self.role == "new" else "ready"

    def fill(self, text, *, timeout):
        state = next(k for k, content in markup_proof.SAMPLES.items() if content == text)
        self.page.operations.append("fill:" + state)
        self.page.data["sourceState"] = state

    def hover(self, *, timeout):
        self.page.operations.append("hover")

    def dispose(self):
        pass


class NullHandle:
    def as_element(self):
        return None

    def dispose(self):
        pass


class Page:
    def __init__(self, **overrides):
        self.data = dict(overrides)
        self.operations = []
        self.after_inspect = None

    def evaluate(self, script, cfg):
        if self.data.get("blocked"):
            return None
        return facts(**self.data)

    def evaluate_handle(self, script, cfg):
        if self.after_inspect:
            self.after_inspect(self)
        observed = self.evaluate(script, cfg)
        key = {"new": "newKey", "split": "splitKey", "source": "sourceKey"}[cfg["handle"]]
        if (observed is not None and cfg["expect"] == observed.get(key) and
                cfg["stamp"] == observed["stamp"] and cfg["url"] == observed["url"] and
                cfg["main"] == observed["mainKey"] and
                (not cfg.get("preview") or cfg["preview"] == observed.get("previewKey")) and
                (not cfg.get("sourceState") or cfg["sourceState"] == observed.get("sourceState"))):
            return Element(self, cfg["handle"])
        return NullHandle()

    def wait_for_timeout(self, _):
        self.operations.append("wait")


class WorkspaceLocatorContracts(unittest.TestCase):
    def test_route_shape_and_same_setup_for_positive_and_negative(self):
        positive, control = Page(), Page()
        pro, ctr = m.candidate_rows(positive)[0], m.candidate_rows(control)[0]
        self.assertEqual(pro, ctr)
        self.assertEqual((pro["i"], pro["tag"], pro["id"]), (71000, "native-markup-workspace", "workspace:id:workspace"))
        m.hover(control, ctr, "markup:heading")
        m.apply(positive, pro, "markup:heading")
        self.assertEqual(control.operations, ["new", "split", "hover"])
        self.assertEqual(positive.operations, ["new", "split", "fill:markup:heading"])
        self.assertEqual(m.binding(control), {"sourceKey": "id:editor", "previewKey": "id:preview", "stamp": 17.0})
        self.assertEqual(m.binding(control), m.prepare(positive, pro))
        self.assertEqual(m.candidate_rows(positive)[0]["id"], pro["id"])
        self.assertEqual(m.candidate_rows(positive)[0]["box"], [0, 50, 500, 600])

    def test_synthetic_only_and_no_reopening_between_two_steps(self):
        p = Page()
        row = m.candidate_rows(p)[0]
        with self.assertRaises(m.Rejected):
            m.apply(p, row, "paste actual private content")
        m.apply(p, row, "markup:heading")
        with self.assertRaises(m.Rejected):
            m.apply(p, row, "markup:heading")
        m.apply(p, row, "markup:list")
        self.assertEqual(p.operations, ["new", "split", "fill:markup:heading", "fill:markup:list"])

    def test_no_existing_editor_wrong_origin_or_bad_keys(self):
        for p in (Page(phase="ready"), Page(url="https://site.invalid/"),
                  Page(stamp=float("nan")), Page(mainKey="id:bad<"), Page(blocked=True)):
            self.assertEqual(m.candidate_rows(p), [])
        state = facts("ready", previewKey="id:editor")
        self.assertIsNone(m._normalize(state))

    def test_same_url_new_document_or_unexpected_text_invalidates(self):
        for changes in ({"stamp": 19.0, "phase": "welcome"},
                        {"sourceState": "markup:list"},
                        {"previewKey": "dom:4/2"}):
            p = Page()
            row = m.candidate_rows(p)[0]
            m.prepare(p, row)
            p.data.update(changes)
            self.assertIsNone(m.binding(p))
            with self.assertRaises(m.Rejected):
                m.apply(p, row, "markup:heading")
            self.assertEqual(p.operations, ["new", "split"])

    def test_verify_exact_native_target_just_before_fill(self):
        p = Page()
        row = m.candidate_rows(p)[0]
        m.prepare(p, row)
        p.after_inspect = lambda x: x.data.update(sourceState="markup:list")
        with self.assertRaisesRegex(m.Rejected, "workspace_target_changed"):
            m.apply(p, row, "markup:heading")
        self.assertEqual(p.operations, ["new", "split"])


if __name__ == "__main__":
    unittest.main()
