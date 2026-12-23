"""Tests for lacing.server.deps — lazily-built default store/op-log singletons."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from lacing.server import deps, trash_bin
from lacing.store import MemoryStore


@pytest.fixture(autouse=True)
def _clean():
    deps.reset_default_store()
    deps.reset_default_oplog()
    yield
    deps.reset_default_store()
    deps.reset_default_oplog()


def test_get_store_is_cached_singleton():
    s = deps.get_store()
    assert deps.get_store() is s


def test_get_oplog_is_cached_singleton():
    o = deps.get_oplog()
    assert deps.get_oplog() is o


def test_factories_build_fresh_objects():
    assert deps.default_store_factory() is not deps.default_store_factory()
    assert deps.default_oplog_factory() is not deps.default_oplog_factory()


def test_reset_store_rebuilds_and_closes():
    s = deps.get_store()
    closed = []
    s.close = lambda: closed.append(1)  # instance attr shadows method
    deps.reset_default_store()
    assert closed == [1]
    assert deps.get_store() is not s


def test_reset_oplog_rebuilds():
    o = deps.get_oplog()
    deps.reset_default_oplog()
    assert deps.get_oplog() is not o


def test_reset_swallows_close_errors():
    class Boom:
        def close(self):
            raise RuntimeError("x")

    deps._active_store = Boom()
    deps._active_oplog = Boom()
    deps.reset_default_store()
    deps.reset_default_oplog()
    assert deps._active_store is None and deps._active_oplog is None


def test_reset_without_active_is_noop():
    deps.reset_default_store()
    deps.reset_default_oplog()


def _together(call, n=8):
    with ThreadPoolExecutor(n) as pool:
        return [f.result() for f in [pool.submit(call) for _ in range(n)]]


@pytest.mark.parametrize("what", ["store", "oplog"])
def test_first_requests_at_once_share_one_object(monkeypatch, what):
    def slow():
        time.sleep(0.02)
        return object()

    monkeypatch.setattr(deps, f"default_{what}_factory", slow)
    assert len({id(o) for o in _together(getattr(deps, f"get_{what}"))}) == 1


def test_an_oplog_factory_may_ask_for_the_store(monkeypatch):
    monkeypatch.setattr(deps, "default_oplog_factory", deps.get_store)
    got = []  # in a daemon thread: a deadlock must not hang the run
    asked = threading.Thread(target=lambda: got.append(deps.get_oplog()), daemon=True)
    asked.start()
    asked.join(timeout=10)
    assert got and got[0] is deps._active_store


def test_first_requests_at_once_share_one_trash(monkeypatch):
    def slow(entries):
        time.sleep(0.02)
        return dict(entries)

    monkeypatch.setattr(trash_bin, "BoundedTrash", slow)
    store = MemoryStore()
    assert len({id(b) for b in _together(lambda: trash_bin.trash_for(store))}) == 1
