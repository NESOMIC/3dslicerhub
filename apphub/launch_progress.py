"""
Start-up progress of a session (t4-hub and 3dslicerhub keep identical copies of this file).

Creating a session can take minutes: when no node has room (always, for a GPU session after a quiet period) the
cluster autoscaler starts a machine (~1.5 min), its storage is attached, the desktop image is downloaded (~1 min
on a new machine) and the desktop starts. The OAuth callback used to wait for all of it before answering, so the
browser sat on a blank page. Now the launch runs in the background (see main.py) and the browser gets
starting_page(), which polls /launch/<id>/status; that status is read here from the session pod and its events.

Kubernetes reports no download progress in bytes, so the download bar is time-based (DOWNLOAD_ESTIMATE_S) and
says so; every other step is reported as it happens.
"""
from __future__ import annotations

import datetime
import html
import json
import os
import subprocess

# Typical durations, for the time-based bars only (observed on EKS, 2026-12-18)
MACHINE_ESTIMATE_S = int(os.getenv("MACHINE_ESTIMATE_S", "100"))
DOWNLOAD_ESTIMATE_S = int(os.getenv("DOWNLOAD_ESTIMATE_S", "70"))

STAGES = ["queued", "machine", "storage", "download", "starting", "ready"]


def _kubectl_json(args):
    try:
        p = subprocess.run(["kubectl", *args, "-o", "json"], capture_output=True, text=True, timeout=15)
        return json.loads(p.stdout) if p.returncode == 0 and p.stdout else None
    except (subprocess.SubprocessError, ValueError, OSError):
        return None


def _ts(s):
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
    except ValueError:
        return None


def _seconds_since(t):
    return max(0, int((datetime.datetime.now(datetime.timezone.utc) - t).total_seconds())) if t else 0


def pod_progress(container_name: str) -> dict:
    """{"stage": one of STAGES, "since": seconds in that stage, "estimate": seconds or None, "detail": text}."""
    pods = _kubectl_json(["get", "pods", "-l", f"app-user={container_name}"])
    items = [p for p in (pods or {}).get("items", []) if not p["metadata"].get("deletionTimestamp")]
    if not items:
        return {"stage": "queued", "since": 0, "estimate": None, "detail": ""}
    pod = sorted(items, key=lambda p: p["metadata"]["creationTimestamp"])[-1]
    name = pod["metadata"]["name"]
    created = _ts(pod["metadata"]["creationTimestamp"])
    status = pod.get("status", {})
    conds = {c["type"]: c for c in status.get("conditions", [])}
    ev = _kubectl_json(["get", "events", "--field-selector", f"involvedObject.kind=Pod,involvedObject.name={name}"])
    events = sorted((ev or {}).get("items", []),
                    key=lambda e: e.get("lastTimestamp") or e.get("eventTime") or e["metadata"]["creationTimestamp"])

    def last(reason):
        found = [e for e in events if e.get("reason") == reason]
        if not found:
            return None
        e = found[-1]
        return _ts(e.get("firstTimestamp") or e.get("eventTime") or e["metadata"]["creationTimestamp"])

    cstat = (status.get("containerStatuses") or [{}])[0]
    if "running" in cstat.get("state", {}):
        return {"stage": "starting", "since": _seconds_since(_ts(cstat["state"]["running"].get("startedAt"))),
                "estimate": 20, "detail": ""}
    waiting = cstat.get("state", {}).get("waiting", {})
    if waiting.get("reason") in ("ErrImagePull", "ImagePullBackOff", "CrashLoopBackOff", "CreateContainerError"):
        return {"stage": "error", "since": 0, "estimate": None, "detail": waiting.get("reason")}

    if conds.get("PodScheduled", {}).get("status") != "True":
        scale_up = last("TriggeredScaleUp")
        if scale_up:
            return {"stage": "machine", "since": _seconds_since(scale_up), "estimate": MACHINE_ESTIMATE_S,
                    "detail": ""}
        return {"stage": "queued", "since": _seconds_since(created), "estimate": None, "detail": "waiting for room"}

    pulled, pulling = last("Pulled"), last("Pulling")
    if pulled:
        return {"stage": "starting", "since": _seconds_since(pulled), "estimate": 20, "detail": ""}
    if pulling:
        return {"stage": "download", "since": _seconds_since(pulling), "estimate": DOWNLOAD_ESTIMATE_S, "detail": ""}
    scheduled = _ts(conds.get("PodScheduled", {}).get("lastTransitionTime"))
    return {"stage": "storage", "since": _seconds_since(scheduled), "estimate": 15, "detail": ""}


def starting_page(launch_id: str, app_name: str, logo: str, gpu: bool) -> str:
    """Page shown while the session starts; polls /launch/<id>/status, then goes to /launch/<id>/open."""
    lid = html.escape(launch_id, quote=True)
    app = html.escape(app_name)
    machine = "Starting a GPU machine" if gpu else "Starting a machine"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Starting {app}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body {{ font-family: system-ui, sans-serif; margin: 0; color: #222; background: #f6f7f8; }}
header {{ background: #016959; color: #fff; padding: .7em 1.2em; display: flex; align-items: center; gap: .8em; }}
main {{ max-width: 36em; margin: 3em auto; background: #fff; padding: 1.5em 2em; border-radius: 8px;
       box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
ol {{ list-style: none; padding: 0; }}
li {{ padding: .45em 0; color: #999; display: flex; gap: .6em; align-items: baseline; }}
li.done {{ color: #2b7a3d; }} li.now {{ color: #222; font-weight: 600; }}
li .t {{ margin-left: auto; font-weight: normal; color: #777; font-size: .9em; }}
.bar {{ height: 6px; background: #e6e9ec; border-radius: 3px; overflow: hidden; margin: .2em 0 1em; }}
.bar div {{ height: 100%; width: 0; background: #016959; transition: width 1s linear; }}
.note {{ color: #666; font-size: .9em; }} .err {{ color: #b3261e; }}
</style></head><body>
<header><img src="{html.escape(logo, quote=True)}" alt="" width="32"><strong>Starting {app}</strong></header>
<main>
<ol id="steps">
<li data-s="queued"><span class="m">&#9675;</span>Preparing the session<span class="t"></span></li>
<li data-s="machine"><span class="m">&#9675;</span>{machine} <span class="note">(only when none is free, ~2 min)</span><span class="t"></span></li>
<li data-s="storage"><span class="m">&#9675;</span>Attaching your storage<span class="t"></span></li>
<li data-s="download"><span class="m">&#9675;</span>Downloading the desktop <span class="note">(new machine only, ~1 min)</span><span class="t"></span></li>
<li data-s="starting"><span class="m">&#9675;</span>Starting the desktop<span class="t"></span></li>
</ol>
<div class="bar"><div id="bar"></div></div>
<p class="note" id="msg">The desktop opens by itself when it is ready. Times are estimates.</p>
</main>
<script>
(function () {{
  var order = {json.dumps(STAGES)}, id = "{lid}";
  function mmss(s) {{ return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }}
  function show(st) {{
    var k = order.indexOf(st.stage);
    document.querySelectorAll("#steps li").forEach(function (li) {{
      var i = order.indexOf(li.dataset.s), m = li.querySelector(".m"), t = li.querySelector(".t");
      li.className = i < k ? "done" : (i === k ? "now" : "");
      m.innerHTML = i < k ? "&#10003;" : (i === k ? "&#9679;" : "&#9675;");
      t.textContent = i === k && st.since ? mmss(st.since) : "";
    }});
    // overall bar: finished steps + share of the current one (time-based where an estimate exists)
    var part = st.estimate ? Math.min(0.95, st.since / st.estimate) : 0.3;
    document.getElementById("bar").style.width = Math.round(100 * Math.min(1, (k + part) / (order.length - 1))) + "%";
  }}
  function poll() {{
    fetch("/launch/" + id + "/status", {{ cache: "no-store", credentials: "same-origin" }})
      .then(function (r) {{ return r.json(); }})
      .then(function (st) {{
        if (st.state === "ready") {{ show({{ stage: "ready" }}); location.replace("/launch/" + id + "/open"); return; }}
        if (st.state === "error") {{
          var m = document.getElementById("msg"); m.className = "err";
          m.textContent = "The session could not start: " + (st.error || "unknown error") + ". Please try again.";
          return;
        }}
        show(st); setTimeout(poll, 2000);
      }})
      .catch(function () {{ setTimeout(poll, 4000); }});
  }}
  poll();
}})();
</script></body></html>"""
