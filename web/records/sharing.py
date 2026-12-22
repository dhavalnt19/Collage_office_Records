"""Pair staff browsers without sharing a password or putting secrets in the URL."""

import base64
import io
import secrets
from datetime import timedelta

import qrcode
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from .models import Event, StaffBrowser
from .views import admin, audit

COOKIE = "__Host-collage-device"
DAYS = 90


def digest(value):
    return salted_hmac("staff-browser-v1", value, algorithm="sha256").hexdigest()


def address():
    return f"https://{settings.SHARE_IP}:8443" if settings.SHARE_IP else ""


class StaffAccess:
    def __init__(self, get_response):
        self.next = get_response

    def __call__(self, r):
        if not settings.SHARE_IP:
            if r.headers.get("X-Office-Gateway"):
                return HttpResponseBadRequest("Sharing is off.")
            return self.next(r)
        host = r.get_host().lower()
        staff = host == f"{settings.SHARE_IP}:8443"
        if not staff:
            if host.split(":")[0] not in ("localhost", "127.0.0.1") or r.headers.get(
                "X-Office-Gateway"
            ):
                return HttpResponseBadRequest(
                    "Use the office link provided by the administrator."
                )
            return self.next(r)
        if not r.is_secure() or r.headers.get("X-Office-Gateway") != "staff":
            return HttpResponseBadRequest("Use the secure faculty link.")
        r.staff_remote = True
        token = r.COOKIES.get(COOKIE, "")
        if r.path not in ("/pair/", "/health/", "/live/") and not (
            token
            and StaffBrowser.objects.filter(
                approval=digest(token), revoked=False, expires__gt=timezone.now()
            ).exists()
        ):
            return HttpResponseRedirect("/pair/")
        response = self.next(r)
        for cookie in response.cookies.values():
            cookie["secure"] = True
        response["Cache-Control"] = "private, no-store"
        return response


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def pair(r):
    if not getattr(r, "staff_remote", False):
        return redirect("/")
    error = ""
    if r.method == "POST":
        code = r.POST.get("code", "").strip().upper()
        if len(code) == 12:
            now = timezone.now()
            token = secrets.token_urlsafe(32)
            with transaction.atomic():
                rows = StaffBrowser.objects.filter(
                    invitation=digest(code),
                    revoked=False,
                    expires__gt=now,
                    activated=None,
                )
                row = rows.first()
                if row and rows.update(
                    invitation=None,
                    activated=now,
                    approval=digest(token),
                    expires=now + timedelta(days=DAYS),
                ):
                    r.session.flush()
                    Event.objects.create(
                        action="Staff browser paired", detail=f"Browser {row.pk}"
                    )
                    res = redirect("/login/")
                    res.set_cookie(
                        COOKIE,
                        token,
                        max_age=DAYS * 86400,
                        secure=True,
                        httponly=True,
                        samesite="Lax",
                        path="/",
                    )
                    return res
        Event.objects.create(action="Staff browser pairing rejected")
        error = "Check the code. It works once and expires after 10 minutes."
    return render(r, "pair.html", {"error": error})


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def sharing(r):
    admin(r)
    if getattr(r, "staff_remote", False):
        raise PermissionDenied
    url = address()
    code = ""
    label = ""
    qr = ""
    if url:
        stream = io.BytesIO()
        qrcode.make(url).save(stream, format="PNG")
        qr = base64.b64encode(stream.getvalue()).decode()
        if r.method == "POST":
            if "remove" in r.POST:
                value = r.POST["remove"]
                if (
                    value.isascii()
                    and value.isdigit()
                    and len(value) < 18
                    and StaffBrowser.objects.filter(pk=value, revoked=False).update(
                        revoked=True, approval=None, invitation=None
                    )
                ):
                    audit(r, "Staff browser access removed", d=f"Browser {value}")
                return redirect("/sharing/")
            label = r.POST.get("label", "").strip()[:60]
            if label:
                code = "".join(
                    secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
                    for _ in range(12)
                )
                row = StaffBrowser.objects.create(
                    label=label,
                    invitation=digest(code),
                    expires=timezone.now() + timedelta(minutes=10),
                )
                audit(r, "Staff browser code created", d=f"Browser {row.pk}")
    return render(
        r,
        "sharing.html",
        {
            "link": url,
            "qr": qr,
            "code": code,
            "label": label,
            "devices": StaffBrowser.objects.filter(
                revoked=False, expires__gt=timezone.now()
            ).order_by("-pk"),
        },
    )
