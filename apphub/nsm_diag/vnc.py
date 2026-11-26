"""Helpers for KasmVNC-based hubs (t4-hub, 3dslicerhub)."""
from __future__ import annotations

import base64
import os

KASM_WWW = "/usr/share/kasmvnc/www"


def overlay_js() -> str:
    with open(os.path.join(os.path.dirname(__file__), "static", "vnc_overlay.js"), encoding="utf-8") as f:
        return f.read()


def kasm_patch(www: str = KASM_WWW) -> str:
    """Shell command (for the session container's postStart, chained with &&) that writes the
    overlay script next to KasmVNC's index.html and loads it from there. Idempotent; never fails
    (a missing index.html just leaves the page without the overlay). Only [A-Za-z0-9+/=], spaces,
    | > < ; and single quotes: safe inside the hubs' YAML double-quoted postStart scalar."""
    b64 = base64.b64encode(overlay_js().encode()).decode()
    return (f"{{ echo {b64} | base64 -d > {www}/nsm-diag.js; "
            f"grep -q nsm-diag.js {www}/index.html || echo '<script src=nsm-diag.js></script>' >> {www}/index.html; "
            f"true; }}")
