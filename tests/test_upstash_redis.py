"""Upstash Redis REST transport tests (mocked httpx, no network)."""

from __future__ import annotations

import json

import httpx
import pytest

from backend import store


class _FakeResponse:
    def __init__(self, result):
        self._result = result

    def raise_for_status(self):
        return None

    def json(self):
        return {"result": self._result}


@pytest.fixture
def fake_upstash(monkeypatch):
    """In-memory fake of the Upstash REST endpoint."""
    data: dict[str, str] = {}
    calls: list[list[str]] = []

    def fake_post(self, url, json=None, headers=None):
        assert headers["Authorization"] == "Bearer test-token"
        command = json
        calls.append(command)
        op = command[0]
        if op == "PING":
            return _FakeResponse("PONG")
        if op == "SET":
            data[command[1]] = command[2]
            return _FakeResponse("OK")
        if op == "GET":
            return _FakeResponse(data.get(command[1]))
        if op == "PUBLISH":
            return _FakeResponse(1)
        if op == "INCR":
            data[command[1]] = str(int(data.get(command[1], "0")) + 1)
            return _FakeResponse(int(data[command[1]]))
        if op == "EXPIRE":
            return _FakeResponse(1)
        return _FakeResponse(None)

    for proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                      "http_proxy", "https_proxy", "all_proxy",
                      "NO_PROXY", "no_proxy"):
        monkeypatch.delenv(proxy_var, raising=False)
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://fake.upstash.io")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "test-token")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(httpx.Client, "post", fake_post)
    store._reset_memory_for_tests()
    yield data, calls
    store._reset_memory_for_tests()


def test_rest_client_commands(fake_upstash):
    client = store.redis_client()
    assert isinstance(client, store.UpstashRestRedis)
    assert client.ping() is True
    assert client.setex("k", 60, "v") is True
    assert client.get("k") == "v"
    assert client.get("missing") is None
    assert client.incr("counter") == 1
    assert client.incr("counter") == 2
    assert client.expire("counter", 60) is True
    assert client.publish("chan", "hello") == 1


def test_analysis_cache_over_rest(fake_upstash):
    analysis = {"requirements": [{"id": "r1"}], "summary": "s"}
    store.cache_analysis("Build a bakery site", analysis)
    assert store.get_cached_analysis("Build a bakery site") == analysis
    store.publish_progress({"agent": "supervisor", "status": "done"})


def test_status_reports_upstash(fake_upstash):
    status = store.status()
    assert status["redis"] == {
        "configured": True,
        "connected": True,
        "transport": "upstash-rest",
    }


def test_rate_limit_over_rest(fake_upstash, monkeypatch):
    from backend import auth

    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MINUTE", "2")
    auth.reset_rate_limits()
    auth.check_rate_limit("auth", "user-1")
    auth.check_rate_limit("auth", "user-1")
    with pytest.raises(auth.AuthError):
        auth.check_rate_limit("auth", "user-1")


def test_no_redis_configured(monkeypatch):
    for var in ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN", "REDIS_URL"):
        monkeypatch.delenv(var, raising=False)
    store._reset_memory_for_tests()
    assert store.redis_client() is None
    assert store.redis_transport() is None
    assert store.status()["redis"]["configured"] is False
    store._reset_memory_for_tests()
