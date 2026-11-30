"""Send a notification through the fixed Pushover HTTPS endpoint."""
import json
import re
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def valid_key(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9]{30}", value) is not None


def send(token, user, title, message):
    if not valid_key(token) or not valid_key(user):
        raise ValueError("Configure a Pushover application token and user key.")
    data = urlencode({"token": token, "user": user, "title": title[:250], "message": message[:1024]}).encode()
    request = Request("https://api.pushover.net/1/messages.json", data=data, method="POST")
    with build_opener(NoRedirect()).open(request, timeout=10) as response:
        if json.loads(response.read(8192)).get("status") != 1:
            raise RuntimeError("Pushover rejected the notification.")
