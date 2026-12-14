"""``store.lock(key)`` — exclusive named locks held in the store (lacing#70).

Same key excludes, different keys do not. ``MemoryStore`` / ``MappingStore``
exclude threads; ``SqliteStore`` also other processes (a file lock beside the
db). The Postgres backend's case lives in ``test_store_postgres.py``.
"""

from __future__ import annotations

import copy
import pickle
import subprocess
import sys
import threading
import time

import pytest

from lacing.store import MappingStore, MemoryStore, SqliteStore

#: How long to wait to prove a thread is still blocked.
BLOCKED_SECS = 0.3
#: Generous upper bound for something that should happen at once.
PROMPT_SECS = 5.0


@pytest.fixture(params=["memory", "mapping", "sqlite"])
def store(request, tmp_path):
    if request.param == "memory":
        s = MemoryStore()
    elif request.param == "mapping":
        s = MappingStore({})
    else:
        s = SqliteStore(tmp_path / "l.annot", check_same_thread=False)
    yield s
    if request.param == "sqlite":
        s.close()


def _try_lock(store, key) -> tuple[threading.Thread, threading.Event, threading.Event]:
    """A thread that takes ``store.lock(key)``; returns (thread, acquired, release)."""
    acquired, release = threading.Event(), threading.Event()

    def run():
        with store.lock(key):
            acquired.set()
            release.wait(PROMPT_SECS)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, acquired, release


def test_same_key_excludes_until_released(store):
    with store.lock("k"):
        t, acquired, release = _try_lock(store, "k")
        assert not acquired.wait(BLOCKED_SECS)  # blocked while we hold it
    assert acquired.wait(PROMPT_SECS)  # and proceeds once we let go
    release.set()
    t.join(PROMPT_SECS)


def test_different_keys_do_not_contend(store):
    with store.lock("a"):
        t, acquired, release = _try_lock(store, "b")
        assert acquired.wait(PROMPT_SECS)
        release.set()
        t.join(PROMPT_SECS)


def test_lock_is_released_when_the_body_raises(store):
    with pytest.raises(RuntimeError):
        with store.lock("k"):
            raise RuntimeError("boom")
    t, acquired, release = _try_lock(store, "k")
    assert acquired.wait(PROMPT_SECS)
    release.set()
    t.join(PROMPT_SECS)


def test_lock_serialises_a_read_modify_write(store):
    counter = [0]

    def bump():
        for _ in range(50):
            with store.lock("counter"):
                n = counter[0]
                time.sleep(0)  # invite a thread switch inside the section
                counter[0] = n + 1

    threads = [threading.Thread(target=bump) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert counter[0] == 200


def test_memory_store_with_locks_still_copies_and_pickles():
    s = MemoryStore()
    with s.lock("k"):
        pass
    for clone in (copy.deepcopy(s), pickle.loads(pickle.dumps(s))):
        with clone.lock("k"):  # a copy has its own, free, locks
            pass


def test_sqlite_lock_excludes_another_process(tmp_path):
    """A second process on the same ``.annot`` file waits for the holder."""
    path = tmp_path / "x.annot"
    child_code = (
        "import sys\n"
        "from lacing.store import SqliteStore\n"
        "s = SqliteStore(sys.argv[1])\n"
        "print('ready', flush=True)\n"
        "with s.lock('k'):\n"
        "    print('got', flush=True)\n"
    )
    with SqliteStore(path) as s:
        with s.lock("k"):
            child = subprocess.Popen(
                [sys.executable, "-c", child_code, str(path)],
                stdout=subprocess.PIPE,
                text=True,
            )
            assert child.stdout.readline().strip() == "ready"
            time.sleep(BLOCKED_SECS)
            assert child.poll() is None  # still waiting on us, not finished
        out, _ = child.communicate(timeout=30)  # we let go: it gets the lock
    assert out.split() == ["got"]


def test_mapping_stores_over_one_mapping_share_their_locks():
    backing: dict = {}
    first, second = MappingStore(backing), MappingStore(backing)
    with first.lock("k"):
        t, acquired, release = _try_lock(second, "k")
        assert not acquired.wait(BLOCKED_SECS)
    assert acquired.wait(PROMPT_SECS)
    release.set()
    t.join(PROMPT_SECS)


def test_mapping_stores_over_different_mappings_do_not_exclude():
    first, second = MappingStore({}), MappingStore({})
    with first.lock("k"):
        t, acquired, release = _try_lock(second, "k")
        assert acquired.wait(PROMPT_SECS)
    release.set()
    t.join(PROMPT_SECS)


def test_mapping_lock_registry_does_not_grow_with_dead_stores():
    from lacing.store import mapping as mapping_mod

    before = len(mapping_mod._MAPPING_LOCKS)
    for _ in range(200):
        MappingStore({}).lock("k")
    assert len(mapping_mod._MAPPING_LOCKS) <= before + 1


# ── the write lock of a store's data (lacing#235) ───────────────────────────


def test_a_symlinked_path_to_one_database_shares_its_lock_file(tmp_path):
    from lacing.store.locking import sidecar_lock_path

    real = tmp_path / "real.annot"
    real.write_bytes(b"")
    link = tmp_path / "link.annot"
    link.symlink_to(real)
    assert sidecar_lock_path(link, "k") == sidecar_lock_path(real, "k")
    assert sidecar_lock_path(tmp_path / "sub" / ".." / "real.annot", "k") == sidecar_lock_path(real, "k")


def test_two_store_objects_on_one_file_nested_in_a_thread_do_not_deadlock(tmp_path):
    from lacing.store.locking import writing

    path = tmp_path / "w.annot"
    first, second = SqliteStore(path), SqliteStore(path)
    try:
        done = threading.Event()

        def run():
            with writing(first):
                with writing(second):  # the same data: the lock is already held
                    done.set()

        t = threading.Thread(target=run, daemon=True)
        t.start()
        assert done.wait(PROMPT_SECS)
        t.join(PROMPT_SECS)
    finally:
        first.close()
        second.close()


def test_a_slow_writer_of_one_database_does_not_stall_another_database(tmp_path):
    from lacing.store.locking import writing

    one, other = SqliteStore(tmp_path / "a.annot", check_same_thread=False), SqliteStore(tmp_path / "b.annot", check_same_thread=False)
    holding, release, got_in = threading.Event(), threading.Event(), threading.Event()

    def slow():
        with writing(one):
            holding.set()
            release.wait(PROMPT_SECS)

    def quick():
        with writing(other):
            got_in.set()

    try:
        slow_thread = threading.Thread(target=slow, daemon=True)
        slow_thread.start()
        assert holding.wait(PROMPT_SECS)
        quick_thread = threading.Thread(target=quick, daemon=True)
        quick_thread.start()
        assert got_in.wait(PROMPT_SECS)  # another database: not held up
        # while a writer of the same data does wait
        again = threading.Event()

        def same_data():
            with writing(one):
                again.set()

        same = threading.Thread(target=same_data, daemon=True)
        same.start()
        assert not again.wait(BLOCKED_SECS)
        release.set()
        assert again.wait(PROMPT_SECS)  # and gets in once the first is done
        same.join(PROMPT_SECS)
    finally:
        release.set()
        one.close()
        other.close()


def test_stores_with_no_identity_share_the_one_in_process_lock():
    from lacing.store.locking import store_identity, write_lock, write_lock_for

    a, b = MemoryStore(), MemoryStore()
    assert store_identity(a) is None and write_lock_for(a) is write_lock is write_lock_for(b)


def test_listing_the_trash_waits_for_a_writer_of_the_same_database(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from lacing.oplog import InMemoryOpLog
    from lacing.server import create_app
    from lacing.server.deps import get_oplog, get_store
    from lacing.store.locking import writing

    store = SqliteStore(tmp_path / "t.annot", check_same_thread=False)
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: InMemoryOpLog()
    client = TestClient(app)
    answered = threading.Event()
    try:
        with writing(store):
            t = threading.Thread(target=lambda: (client.get("/trash"), answered.set()), daemon=True)
            t.start()
            assert not answered.wait(BLOCKED_SECS)  # held by the writer
        assert answered.wait(PROMPT_SECS)
        t.join(PROMPT_SECS)
    finally:
        store.close()
