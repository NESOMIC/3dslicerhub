"""Work out why an interactive session (JupyterLab server, t4 / Slicer desktop) is unreachable.

Pure function over Kubernetes objects as plain dicts in their JSON shape (camelCase keys, the
output of ``ApiClient.sanitize_for_serialization`` or ``kubectl get -o json``). No client library
is imported here, so the hubs can call it from sync or async code alike.

Inputs:
  pod          the session pod, or None when it no longer exists
  events       events whose involvedObject is that pod (current or past name), any order
  node         the node the pod runs (or ran) on, or None
  node_events  events whose involvedObject is that node
  session      what the hub knows: {"exists": bool, "ready": bool, "pending": str|None,
               "stopped": bool, "last_activity": iso str|None}; None if unknown
  now          aware datetime, defaults to utcnow (tests pass a fixed one)
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

from .messages import render

# How far back an event or a container termination still explains the current outage
RECENT = dt.timedelta(minutes=30)


@dataclass
class Diagnosis:
    code: str
    # "wait": the platform is recovering on its own, keep retrying
    # "restart": the session is gone, the user has to start it again
    # "none": nothing to do (session is fine)
    action: str
    retry_after: int  # seconds the client should wait before checking again (0 = do not poll)
    title: dict = field(default_factory=dict)  # {"es": ..., "en": ...}
    message: dict = field(default_factory=dict)
    details: dict = field(default_factory=dict)  # facts behind the decision, for logs / admins

    def to_dict(self) -> dict:
        return asdict(self)


def _ts(value: Any) -> Optional[dt.datetime]:
    if not value:
        return None
    if isinstance(value, dt.datetime):
        return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _event_time(ev: dict) -> Optional[dt.datetime]:
    return _ts(ev.get("lastTimestamp") or ev.get("eventTime") or ev.get("firstTimestamp")
               or (ev.get("metadata") or {}).get("creationTimestamp"))


def _recent(events: list, now: dt.datetime) -> list:
    out = []
    for ev in events or []:
        t = _event_time(ev)
        if t is None or now - t <= RECENT:
            out.append(ev)
    out.sort(key=lambda e: _event_time(e) or now)
    return out


def _last(events: list, *reasons: str) -> Optional[dict]:
    hits = [e for e in events if e.get("reason") in reasons]
    return hits[-1] if hits else None


def _mem_limit(pod: dict) -> Optional[str]:
    for c in (pod.get("spec") or {}).get("containers") or []:
        lim = ((c.get("resources") or {}).get("limits") or {}).get("memory")
        if lim:
            return str(lim)
    return None


def _human_bytes(q: Optional[str]) -> Optional[str]:
    """'5Gi' / '1073741824' / '4G' -> '5 GB' style text for users."""
    if not q:
        return None
    units = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40,
             "K": 10**3, "k": 10**3, "M": 10**6, "G": 10**9, "T": 10**12}
    num, mult = q, 1
    for u in sorted(units, key=len, reverse=True):
        if q.endswith(u):
            num, mult = q[: -len(u)], units[u]
            break
    try:
        b = float(num) * mult
    except ValueError:
        return q
    gb = b / 2**30
    return f"{gb:.1f} GB".replace(".0 GB", " GB") if gb >= 1 else f"{b / 2**20:.0f} MB"


def _node_ready(node: Optional[dict]) -> Optional[bool]:
    if not node:
        return None
    for cond in (node.get("status") or {}).get("conditions") or []:
        if cond.get("type") == "Ready":
            return cond.get("status") == "True"
    return None


def _node_pressure(node: Optional[dict]) -> list:
    out = []
    for cond in ((node or {}).get("status") or {}).get("conditions") or []:
        if cond.get("type") in ("MemoryPressure", "DiskPressure", "PIDPressure") and cond.get("status") == "True":
            out.append(cond["type"])
    return out


def _make(code: str, action: str, retry_after: int, **params) -> Diagnosis:
    title, message = render(code, params)
    details = {k: v for k, v in params.items() if v is not None}
    return Diagnosis(code, action, retry_after, title, message, details)


def _oom(pod: dict, now: dt.datetime, node_events: list) -> Optional[Diagnosis]:
    """A container of the pod was OOM-killed recently: by its own limit or by the node running out."""
    for cs in (pod.get("status") or {}).get("containerStatuses") or []:
        for key in ("state", "lastState"):
            term = (cs.get(key) or {}).get("terminated") or {}
            if term.get("reason") != "OOMKilled":
                continue
            finished = _ts(term.get("finishedAt"))
            if finished and now - finished > RECENT:
                continue
            limit = _mem_limit(pod)
            system_oom = _last(node_events, "SystemOOM") is not None
            # Without a limit the kernel's OOM killer acted at node level: the machine ran out,
            # this pod was just the biggest target. With a limit (and no node OOM) it hit its own cap.
            code = "oom_limit" if limit and not system_oom else "oom_node"
            running = bool((cs.get("state") or {}).get("running"))
            return _make(code, "wait" if running or key == "lastState" else "restart", 10,
                         limit=_human_bytes(limit), container=cs.get("name"),
                         finished_at=term.get("finishedAt"), restarts=cs.get("restartCount"))
    return None


def _scheduling(events: list) -> Optional[Diagnosis]:
    failed = _last(events, "FailedScheduling")
    if not failed:
        return None
    msg = failed.get("message") or ""
    # Cluster Autoscaler (pod events). Karpenter reports "Nominated" when it has picked a new node.
    scale_up = _last(events, "TriggeredScaleUp", "Nominated")
    no_scale = _last(events, "NotTriggerScaleUp")
    if scale_up and (not no_scale or (_event_time(scale_up) or 0) >= (_event_time(no_scale) or 0)):
        return _make("scaling_up", "wait", 20, reason=msg)
    if no_scale and "max node group size" in (no_scale.get("message") or ""):
        return _make("cluster_full", "wait", 60, reason=no_scale.get("message"))
    if "gpu" in msg.lower():
        return _make("no_gpu", "wait", 60, reason=msg)
    if "Insufficient" in msg or no_scale:
        return _make("no_capacity", "wait", 30, reason=msg, autoscaler=bool(no_scale))
    return _make("unschedulable", "wait", 30, reason=msg)


def diagnose(pod: Optional[dict], events: Optional[list] = None, node: Optional[dict] = None,
             node_events: Optional[list] = None, session: Optional[dict] = None,
             now: Optional[dt.datetime] = None) -> Diagnosis:
    now = now or dt.datetime.now(dt.timezone.utc)
    events = _recent(events or [], now)
    node_events = _recent(node_events or [], now)
    node_name = (node or {}).get("metadata", {}).get("name") or ((pod or {}).get("spec") or {}).get("nodeName")

    # --- the pod no longer exists ---------------------------------------------------------------
    if pod is None:
        evicted = _last(events, "Evicted")
        if evicted:
            return _make("evicted", "restart", 0, reason=evicted.get("message"), node=node_name)
        if _last(events, "OOMKilling") or _last(node_events, "SystemOOM"):
            return _make("oom_node", "restart", 0, node=node_name)
        if _last(node_events, "NodeNotReady", "RemovingNode", "DeletingNode", "TerminatingNode") or _node_ready(node) is False:
            return _make("node_lost", "restart", 0, node=node_name)
        if session and session.get("pending"):
            return _make("starting", "wait", 5, pending=session.get("pending"))
        return _make("stopped", "restart", 0, last_activity=(session or {}).get("last_activity"))

    status = pod.get("status") or {}
    phase = status.get("phase")

    # --- evicted by the kubelet (pod object kept, phase Failed) -------------------------------
    if status.get("reason") == "Evicted":
        return _make("evicted", "restart", 0, reason=status.get("message"), node=node_name)

    if (pod.get("metadata") or {}).get("deletionTimestamp"):
        return _make("stopping", "restart", 5)

    oom = _oom(pod, now, node_events)

    # --- not running yet ----------------------------------------------------------------------
    if phase == "Pending":
        if not (pod.get("spec") or {}).get("nodeName"):
            sched = _scheduling(events)
            if sched:
                return sched
        for cs in (status.get("containerStatuses") or []) + (status.get("initContainerStatuses") or []):
            waiting = (cs.get("state") or {}).get("waiting") or {}
            if waiting.get("reason") in ("ErrImagePull", "ImagePullBackOff", "InvalidImageName"):
                return _make("image_error", "wait", 60, reason=waiting.get("message"))
        if _last(events, "Pulling") and not _last(events, "Pulled"):
            return _make("image_pulling", "wait", 15, node=node_name)
        if oom:
            return oom
        return _make("starting", "wait", 5)

    # --- node trouble -------------------------------------------------------------------------
    if _node_ready(node) is False:
        return _make("node_not_ready", "wait", 20, node=node_name)
    if oom:
        return oom
    pressure = _node_pressure(node)
    if pressure:
        return _make("node_pressure", "wait", 20, node=node_name, pressure=",".join(pressure))

    # --- running but not (yet) ready: crash loop or restart in progress ------------------------
    for cs in status.get("containerStatuses") or []:
        waiting = (cs.get("state") or {}).get("waiting") or {}
        if waiting.get("reason") == "CrashLoopBackOff":
            term = (cs.get("lastState") or {}).get("terminated") or {}
            return _make("crashing", "wait", 30, reason=term.get("reason"), exit_code=term.get("exitCode"))
    if _last(events, "NodeNotReady"):
        return _make("node_recovered", "wait", 5, node=node_name)

    ready = any(c.get("type") == "Ready" and c.get("status") == "True" for c in status.get("conditions") or [])
    if ready and phase == "Running":
        # The session itself is fine; the user lost the hub, the proxy or the network in between.
        return _make("reachable", "none", 5)
    return _make("starting", "wait", 5)
