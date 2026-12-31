from __future__ import annotations

import os
from typing import Any

import httpx


class ApiError(Exception):
    """FastAPI が 2xx 以外を返したとき。"""

    def __init__(self, status_code: int, detail: Any) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"API {status_code}: {detail}")


def api_base() -> str:
    return os.environ.get("COACH_API_BASE", "http://127.0.0.1:8000").rstrip("/")


def _json_or_text(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return response.text


def _raise_if_error(response: httpx.Response) -> None:
    if response.is_success:
        return
    payload = _json_or_text(response)
    if isinstance(payload, dict) and "detail" in payload:
        detail = payload["detail"]
    else:
        detail = payload
    raise ApiError(response.status_code, detail)


def health() -> dict:
    r = httpx.get(f"{api_base()}/health", timeout=10)
    _raise_if_error(r)
    return r.json()


def put_profile(body: dict) -> dict:
    r = httpx.put(f"{api_base()}/coach/profile", json=body, timeout=10)
    _raise_if_error(r)
    return r.json()


def create_session(body: dict) -> dict:
    r = httpx.post(f"{api_base()}/coach/sessions", json=body, timeout=60)
    _raise_if_error(r)
    return r.json()


def post_answer(session_id: str, body: dict) -> dict:
    r = httpx.post(
        f"{api_base()}/coach/sessions/{session_id}/answers",
        json=body,
        timeout=120,
    )
    _raise_if_error(r)
    return r.json()


def post_complete(session_id: str) -> dict:
    r = httpx.post(
        f"{api_base()}/coach/sessions/{session_id}/complete",
        timeout=60,
    )
    _raise_if_error(r)
    return r.json()

def list_tasks(profile_id: str) -> list:
    r = httpx.get(f"{api_base()}/coach/profiles/{profile_id}/tasks", timeout=30.0)
    _raise_if_error(r)
    return r.json()

def mark_task_done(task_id: str) -> dict:
    r = httpx.patch(f"{api_base()}/coach/tasks/{task_id}", timeout=30.0)
    _raise_if_error(r)
    return r.json()