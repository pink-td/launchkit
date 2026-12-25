"""Expose only an already enforced capability restriction to author scripts."""
from __future__ import annotations

_INIT = r"""
(() => {
    "use strict";
    if (window !== window.top || location.origin !== "https://preview.invalid") return;
    // A CSP-blocked Worker constructor may still return an unusable object.
    // An absent constructor selects an application's own non-worker fallback.
    Object.defineProperty(window, "Worker", {
        value: undefined, writable: false, configurable: false
    });
})();
"""

def install_disabled_capabilities(page, csp):
    """Install before navigation. Call only with the CSP actually applied to this page."""
    if not isinstance(csp,str) or not csp.isascii() or len(csp)>8192 or "," in csp:
        return False
    directives=[part.split() for part in csp.split(";") if part.strip()]
    workers=[part[1:] for part in directives if part[0].lower()=="worker-src"]
    if workers != [["'none'"]]:
        return False
    page.add_init_script(script=_INIT)
    return True
