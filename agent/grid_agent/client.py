from __future__ import annotations

import json
from typing import Any

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect


class GameError(RuntimeError):
    """Connection or protocol-level errors (Unity not running, disconnection, timeout, response mismatch) """
    """連線或通訊協定層的錯誤(Unity 沒開、斷線、逾時、回應對不上)。"""


class GameClient:
    def __init__(self, url: str = "ws://127.0.0.1:8765", timeout: float = 10.0):
        self.url = url
        self.timeout = timeout
        self._ws = None
        self._next_id = 0

    # ── Connecting Manager / 連線管理──
    def connect(self) -> "GameClient":
        try:
            self._ws = connect(self.url, open_timeout=self.timeout)
        except (OSError, TimeoutError) as e:
            raise GameError(
                f"Cannot connect to {self.url}. Is Unity in Play mode? ({e})"
            ) from e
        return self

    def close(self) -> None:
        if self._ws is not None:
            try:
                self._ws.close()
            finally:
                self._ws = None

    def __enter__(self) -> "GameClient":
        return self.connect()

    def __exit__(self, *exc) -> None:
        self.close()

    # ── Low-Level calls / 底層呼叫 ──
    def call(self, cmd: str, **fields: Any) -> dict:
        if self._ws is None:
            raise GameError("Not connected.")

        self._next_id += 1
        req = {"id": self._next_id, "cmd": cmd}
        req.update({k: v for k, v in fields.items() if v is not None})

        try:
            self._ws.send(json.dumps(req))
            raw = self._ws.recv(timeout=self.timeout)
        except TimeoutError as e:
            raise GameError(f"No response from Unity within {self.timeout}s for '{cmd}'.") from e
        except ConnectionClosed as e:
            raise GameError("Connection to Unity was closed.") from e

        resp = json.loads(raw)
        if resp.get("id") != req["id"]:
            raise GameError(f"Response id mismatch: sent {req['id']}, got {resp.get('id')}.")
        return resp

    # ── High-level API calls / 高階 API ──
    def get_state(self) -> dict:
        return self.call("get_state")

    def move(self, direction: str | None) -> dict:
        return self.call("move", direction=direction)

    def reset(self, seed: int | None = None, mode: str | None = None) -> dict:
        resp = self.call("reset", seed=seed, mode=mode)
        if not resp.get("ok"):
            raise GameError(f"reset failed: [{resp.get('error')}] {resp.get('message')}")
        return resp