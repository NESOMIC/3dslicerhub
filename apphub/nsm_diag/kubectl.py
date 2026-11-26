"""Collect the classifier's inputs with the `kubectl` binary (t4-hub / 3dslicerhub style hubs).

Same output as kube.collect (plain dicts in Kubernetes JSON shape), synchronous, no client library.
The hub's service account needs pods get/list and events list in its namespace, and cluster-wide
nodes get + events list (ClusterRole nsm-diag-hub) for the node part; a failing call just leaves
that part empty.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
from typing import Optional

log = logging.getLogger("nsm_diag")

_ASSIGNED = re.compile(r"Successfully assigned \S+ to (\S+)")


def _kubectl(args: list, timeout: int = 10) -> Optional[dict]:
    try:
        proc = subprocess.run(["kubectl"] + args + ["-o", "json"], capture_output=True, text=True,
                              timeout=timeout)
    except Exception as e:  # noqa: BLE001
        log.info("kubectl %s: %s", " ".join(args), e)
        return None
    if proc.returncode != 0:
        log.info("kubectl %s: %s", " ".join(args), proc.stderr.strip()[:300])
        return None
    try:
        return json.loads(proc.stdout)
    except ValueError:
        return None


def _ns(namespace: Optional[str]) -> list:
    return ["-n", namespace] if namespace else []


def _events(kind: str, name: str, namespace: Optional[str]) -> list:
    res = _kubectl(["get", "events"] + _ns(namespace) +
                   ["--field-selector", f"involvedObject.kind={kind},involvedObject.name={name}"])
    return (res or {}).get("items") or []


def deployment_exists(name: str, namespace: Optional[str] = None) -> Optional[bool]:
    """True / False, or None when it could not be checked."""
    try:
        proc = subprocess.run(["kubectl", "get", "deployment", name] + _ns(namespace),
                              capture_output=True, text=True, timeout=10)
    except Exception:  # noqa: BLE001
        return None
    if proc.returncode == 0:
        return True
    return False if "NotFound" in proc.stderr else None


def collect_by_label(label_selector: str, namespace: Optional[str] = None) -> dict:
    """Session pods are found by label (e.g. app-user=<name>): the newest one is "the" pod, and the
    events of every pod with that label are kept, since a replaced pod (OOM, eviction) explains
    why the current one restarted."""
    res = _kubectl(["get", "pods"] + _ns(namespace) + ["-l", label_selector])
    pods = sorted((res or {}).get("items") or [],
                  key=lambda p: (p.get("metadata") or {}).get("creationTimestamp") or "")
    pod = pods[-1] if pods else None

    events = []
    for p in pods:
        events += _events("Pod", p["metadata"]["name"], namespace)
    # Events of pods that no longer exist: their names are unknown, look them up by the
    # ReplicaSet-generated prefix of the newest pod (deploy-<x>-<rs hash>-<pod hash>)
    if pod is None or len(pods) == 1:
        res = _kubectl(["get", "events"] + _ns(namespace) + ["--field-selector", "involvedObject.kind=Pod"])
        prefix = None
        if pod is not None:
            prefix = pod["metadata"]["name"].rsplit("-", 1)[0] + "-"
        else:
            m = re.search(r"app-user=([\w.-]+)", label_selector)
            prefix = f"deploy-{m.group(1)}-" if m else None
        if prefix:
            seen = {p["metadata"]["name"] for p in pods}
            events += [e for e in (res or {}).get("items") or []
                       if (e.get("involvedObject") or {}).get("name", "").startswith(prefix)
                       and e["involvedObject"]["name"] not in seen]

    node_name = ((pod or {}).get("spec") or {}).get("nodeName")
    if not node_name:
        for ev in reversed(events):
            m = _ASSIGNED.search(ev.get("message") or "") if ev.get("reason") == "Scheduled" else None
            if m:
                node_name = m.group(1)
                break
    node = _kubectl(["get", "node", node_name]) if node_name else None
    node_events = _events("Node", node_name, "default") if node_name else []
    return {"pod": pod, "events": events, "node": node, "node_events": node_events}
