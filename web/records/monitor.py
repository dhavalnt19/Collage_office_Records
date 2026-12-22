"""Small read-only status view. A missing metric is never displayed as zero."""

import json
import os
import shutil
import ssl
import time
from pathlib import Path
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.cache import never_cache

from .views import admin

SERVICE = Path("/var/run/secrets/kubernetes.io/serviceaccount")


def status(group, resource):
    ns = (SERVICE / "namespace").read_text().strip()
    url = f"https://kubernetes.default.svc/apis/{group}/namespaces/{ns}/{resource}/web/status"
    req = Request(
        url,
        headers={"Authorization": "Bearer " + (SERVICE / "token").read_text().strip()},
    )
    ctx = ssl.create_default_context(cafile=str(SERVICE / "ca.crt"))
    with urlopen(req, context=ctx, timeout=2) as response:
        return json.load(response).get("status", {})


def ticks():
    values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(values), values[3] + values[4]


def sample():
    disk = shutil.disk_usage("/")
    result = {
        "disk": round(100 * disk.used / disk.total, 1),
        "warning": disk.used >= 0.8 * disk.total,
    }
    try:
        mem = {
            k: int(v.split()[0])
            for k, v in (
                line.split(":", 1)
                for line in Path("/proc/meminfo").read_text().splitlines()
            )
        }
        result["ram"] = round(100 * (1 - mem["MemAvailable"] / mem["MemTotal"]), 1)
        t, i = ticks()
        time.sleep(0.15)
        t2, i2 = ticks()
        if t2 > t:
            result["cpu"] = max(0, min(100, round(100 * (1 - (i2 - i) / (t2 - t)), 1)))
    except (OSError, KeyError, ValueError, IndexError, ZeroDivisionError):
        pass
    if os.getenv("OFFICE_K3S"):
        result["scaling"] = "Waiting for readings"
        try:
            web = status("apps/v1", "deployments")
            result["ready"] = web.get("readyReplicas", 0)
            hpa = status("autoscaling/v2", "horizontalpodautoscalers")
            result["target"] = hpa.get("desiredReplicas")
            active = any(
                c.get("type") == "ScalingActive" and c.get("status") == "True"
                for c in hpa.get("conditions", [])
            )
            result["scaling"] = "Active" if active else "Check Metrics Server"
        except (OSError, ValueError, KeyError, TypeError):
            result["scaling"] = "Unavailable — check K3s status"
    return result


@login_required
@never_cache
def readings(request):
    admin(request)
    return JsonResponse(sample())
