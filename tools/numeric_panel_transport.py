"""Play real input/click events on a precisely bound isolated calculator."""

import json
import re
import time

from tools import native_numeric_panel as panel


class Rejected(RuntimeError):
    pass


def rows(page):
    return [p[0]["row"] for p in panel.plans(page.evaluate(panel.OBSERVE_JS))[:1]]


def _locator(page, key):
    if not isinstance(key, str):
        raise Rejected("numeric_panel_target_identity_changed")
    if re.fullmatch(r"id:[A-Za-z][A-Za-z0-9_.:-]{0,63}", key):
        selector = "[id=" + json.dumps(key[3:]) + "]"
    elif re.fullmatch(r"dom:\d{1,3}(?:/\d{1,3}){0,8}", key):
        selector = "body" + "".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))
    else:
        raise Rejected("numeric_panel_target_identity_changed")
    locator = page.locator(selector)
    if locator.count() != 1:
        raise Rejected("numeric_panel_target_identity_changed")
    return locator


def _identity(record):
    b = record["button"]
    fields = ("key", "label", "min", "max", "step", "placeholder", "required")
    return record["key"], record["owner"], b["key"], b["label"], tuple(
        tuple(f.get(k) for k in fields) for f in record["fields"]
    )


def _geometry(record):
    return [record["button"]["box"], *(f["box"] for f in record["fields"])]


def perform(page, row, probe, *, control=False):
    """Same fixture filling in all runs; the negative only hovers on Calculate."""
    if probe not in panel.PROBES:
        raise Rejected("numeric_panel_probe_not_permitted")
    document = page.url, page.evaluate("() => performance.timeOrigin")
    if not re.fullmatch(r"https://preview\.invalid/(?!/)[^?#]{1,500}", document[0]):
        raise Rejected("numeric_panel_not_in_offline_preview")
    base = panel.binding(page.evaluate(panel.OBSERVE_JS), row)
    if not base:
        raise Rejected("numeric_panel_structure_changed")
    values = panel.values(base, probe)
    if not values or len(values) != len(base["fields"]):
        raise Rejected("numeric_panel_no_distinct_valid_sample")
    original = _identity(base)
    reference = _geometry(base)

    def current():
        if (page.url, page.evaluate("() => performance.timeOrigin")) != document:
            raise Rejected("numeric_panel_left_original_document")
        now = panel.binding(page.evaluate(panel.OBSERVE_JS), row)
        if (not now or _identity(now) != original or
                any(max(abs(a-b) for a,b in zip(old,new)) > 3
                    for old,new in zip(reference,_geometry(now)))):
            raise Rejected("numeric_panel_structure_changed")
        return now

    setup = []
    for field in base["fields"]:
        fresh = next(f for f in current()["fields"] if f["key"] == field["key"])
        el = _locator(page, fresh["key"])
        sample = values[fresh["key"]]
        at = time.monotonic()
        el.fill(sample, timeout=1600)
        if not el.evaluate("(e,v)=>e instanceof HTMLInputElement && e.type==='number' && "
                           "!e.readOnly && !e.matches(':disabled') && e.validity.valid && e.value===v", sample):
            raise Rejected("numeric_panel_native_value_rejected")
        setup.append({"label":fresh["label"],"probe":sample,"at":at,
                      "box":fresh["box"]})
        page.wait_for_timeout(105)

    ready = current()
    if not ready["button"]["enabled"]:
        raise Rejected("numeric_panel_calculate_not_enabled")
    for field in ready["fields"]:
        if not _locator(page, field["key"]).evaluate(
            "(e,v)=>e.validity.valid && e.value===v", values[field["key"]]
        ):
            raise Rejected("numeric_panel_inputs_did_not_persist_to_commit")
    button = _locator(page, ready["button"]["key"])
    at = time.monotonic()
    if control:
        button.hover(timeout=1450)
    else:
        button.click(timeout=1600)
    if (page.url, page.evaluate("() => performance.timeOrigin")) != document:
        raise Rejected("numeric_panel_left_original_document")
    return {"key": base["key"], "probe": probe, "sameDocument":True, "control": control,
            "inputs":list(values.values()), "fieldBoxes":[f["box"] for f in base["fields"]],
            "setup": setup, "at":at}
