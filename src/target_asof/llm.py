"""A minimal client for the Anthropic Messages API, using only the standard library.

    ask = llm.anthropic(model="claude-sonnet-5-5")     # reads ANTHROPIC_API_KEY
    text, usage = ask("prompt")

No web search and no tools: the model answers from the prompt and what it
already knows. Rate limits and overloads are retried with a growing pause.
The key is read from the environment and never written anywhere.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Callable

URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"   # override with ANTHROPIC_VERSION if the API asks for a newer one
RETRY = {408, 409, 429, 500, 502, 503, 504, 529}


def _post(url: str, headers: dict, body: dict, timeout: float) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def anthropic(model: str, max_tokens: int = 2000, api_key: str | None = None, timeout: float = 180,
              retries: int = 6, post: Callable = _post, sleep: Callable = time.sleep) -> Callable[[str], tuple[str, dict]]:
    """A function from prompt text to (reply text, usage). `usage` has input_tokens and output_tokens."""
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("Set ANTHROPIC_API_KEY in the environment first (export ANTHROPIC_API_KEY=...).")
    headers = {"x-api-key": key, "anthropic-version": os.environ.get("ANTHROPIC_VERSION", API_VERSION),
               "content-type": "application/json"}

    def ask(prompt: str) -> tuple[str, dict]:
        body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
        for attempt in range(retries + 1):
            try:
                message = post(URL, headers, body, timeout)
                break
            except urllib.error.HTTPError as error:
                try:
                    detail = error.read().decode(errors="replace")[:500]
                except Exception:  # an error without a body
                    detail = str(error.reason)
                if error.code not in RETRY or attempt == retries:
                    raise RuntimeError(f"API error {error.code}: {detail}") from error
                sleep(min(60, 2 ** attempt * 2))
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == retries:
                    raise RuntimeError(f"No connection to the API: {error}") from error
                sleep(min(60, 2 ** attempt * 2))
        text = "".join(block.get("text", "") for block in message.get("content", []) if block.get("type") == "text")
        usage = message.get("usage", {}) or {}
        return text, {"input_tokens": int(usage.get("input_tokens", 0)), "output_tokens": int(usage.get("output_tokens", 0)),
                      "stop_reason": message.get("stop_reason")}

    return ask
