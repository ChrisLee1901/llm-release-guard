import http.client
import io
import urllib.error
import urllib.request

import pytest

from lrg.run.client import chat


@pytest.mark.parametrize("broken", [OSError("reset"), http.client.IncompleteRead(b"")])
def test_an_error_body_that_cannot_be_read_is_still_a_result(monkeypatch, broken):
    class Body(io.BytesIO):
        def read(self, *args):
            raise broken

    def urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 400, "bad", http.client.HTTPMessage(), Body())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert chat("http://model", {})["error"] == "rejected: HTTP 400: "
