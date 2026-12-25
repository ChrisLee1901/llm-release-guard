"""One chat call to llama-server. A failed call is a result with `error`, never an exception."""

import http.client
import json
import urllib.error
import urllib.request
from typing import Any

TIMEOUT = 30.0
WARM_UP = 600.0  # the first call on a new GPU compiles the CUDA kernels, up to 4.5 minutes on a T4


def _post(url, body, timeout):
    request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as r:
        return json.load(r)


def _fields(reply):
    choice, timings = reply["choices"][0], reply.get("timings")
    message = choice["message"]
    return {
        "output": message.get("content") or "",
        "tool_calls": message.get("tool_calls") or [],
        "finish_reason": choice["finish_reason"],
        "latency_ms": timings["prompt_ms"] + timings["predicted_ms"] if timings else None,
        "completion_tokens": reply["usage"]["completion_tokens"],
        "cached_tokens": timings.get("cache_n") if timings else None,
    }


def chat(base_url: str, body: dict[str, Any], timeout: float = TIMEOUT) -> dict[str, Any]:
    try:
        return _fields(_post(base_url + "/v1/chat/completions", body, timeout))
    except urllib.error.HTTPError as e:
        try:
            text = e.read(2000).decode(errors="replace")
        except (OSError, http.client.HTTPException):
            text = ""  # the status code is still known
        # common/chat.cpp: 500 when the model wrote a broken tool call, so the answer is bad, not the server
        if "output that does not match the expected" in text:
            return {"output": "", "finish_reason": "unparsed"}
        return {"output": "", "error": f"{'rejected: ' if e.code == 400 else ''}HTTP {e.code}: {text}"}
    except (OSError, http.client.HTTPException) as e:
        if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
            return {"output": "", "error": "timeout"}
        return {"output": "", "error": f"connection: {e!r}"}
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        return {"output": "", "error": f"bad reply: {e!r}"}
