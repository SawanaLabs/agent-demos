from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from functools import lru_cache
from typing import TYPE_CHECKING

from openai import DefaultAsyncHttpxClient, DefaultHttpxClient

if TYPE_CHECKING:
    from httpx import Response

_MODEL = re.compile(r"(?:gpt-|chatgpt-|o[1-9])[a-z0-9._-]{0,90}")
_REQUEST_ID = re.compile(r"req_[a-zA-Z0-9_-]{1,96}")
_ENDPOINTS = {"/v1/chat/completions", "/v1/responses"}


def _record_response(response: Response) -> None:
    try:
        url = response.request.url
        if (
            url.scheme != "https"
            or url.host != "api.openai.com"
            or url.port not in (None, 443)
            or url.path not in _ENDPOINTS
        ):
            return

        record = {
            "endpoint": url.path,
            "event": "openai.platform_response",
            "http_status": response.status_code,
            "service": "agent_demos_langgraph",
            "timestamp": datetime.now(UTC).isoformat(),
        }
        request_id = response.headers.get("x-request-id", "")
        if _REQUEST_ID.fullmatch(request_id):
            record["openai_request_id"] = request_id

        body = response.request.content
        if len(body) <= 65_536:
            try:
                payload = json.loads(body)
            except (UnicodeError, ValueError):
                payload = None
            model = payload.get("model") if isinstance(payload, dict) else None
            if isinstance(model, str) and _MODEL.fullmatch(model):
                record["model"] = model

        print(json.dumps(record), flush=True)
    except Exception:
        # Logging must never change the upstream response.
        pass


async def _record_async_response(response: Response) -> None:
    _record_response(response)


@lru_cache(maxsize=1)
def platform_http_clients(
    proxy: str | None,
) -> tuple[DefaultHttpxClient, DefaultAsyncHttpxClient]:
    return (
        DefaultHttpxClient(proxy=proxy, event_hooks={"response": [_record_response]}),
        DefaultAsyncHttpxClient(
            proxy=proxy, event_hooks={"response": [_record_async_response]}
        ),
    )
