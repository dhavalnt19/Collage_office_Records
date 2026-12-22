"""Log endpoint and outcome only, never form data, query strings or response content."""

from .models import Event


class Activity:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        match = getattr(request, "resolver_match", None)
        if (
            match
            and (match.route != "system/readings/" or response.status_code >= 400)
            and match.route not in ("health/", "live/", "login/", "logout/")
        ):
            user = getattr(request, "user", None)
            actor = user if user and user.is_authenticated else None
            if actor or response.status_code in (403, 500):
                Event.objects.create(
                    actor=actor,
                    action=f"{request.method} /{match.route}"[:120],
                    detail=f"HTTP {response.status_code}",
                )
        return response
