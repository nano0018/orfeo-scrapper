from __future__ import annotations

import json
from typing import Any, Callable


class FakeResponse:
    def __init__(self, status: int = 200, body: bytes | str = b"", payload: Any = None) -> None:
        self.status = status
        self.ok = 200 <= status < 300
        self._body = body.encode("utf-8") if isinstance(body, str) else body
        self._payload = payload

    def body(self) -> bytes:
        return self._body

    def text(self) -> str:
        return self._body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        if self._payload is not None:
            return self._payload
        return json.loads(self.text())


class FakeRequest:
    """get/post inyectables; los handlers reciben (url, kwargs) y devuelven FakeResponse."""

    def __init__(
        self,
        get: Callable[[str, dict], FakeResponse] | None = None,
        post: Callable[[str, dict], FakeResponse] | None = None,
    ) -> None:
        self._get = get
        self._post = post
        self.get_calls: list[tuple[str, dict]] = []
        self.post_calls: list[tuple[str, dict]] = []

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.get_calls.append((url, kwargs))
        assert self._get is not None, "GET inesperado"
        return self._get(url, kwargs)

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.post_calls.append((url, kwargs))
        assert self._post is not None, "POST inesperado"
        return self._post(url, kwargs)
