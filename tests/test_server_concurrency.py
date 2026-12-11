"""Two edits made against the same version: one wins, the other is told (lacing#226)."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from lacing.oplog import InMemoryOpLog  # noqa: E402
from lacing.server import create_app  # noqa: E402
from lacing.server.deps import get_oplog, get_store  # noqa: E402
from lacing.store.memory import MemoryStore  # noqa: E402


class _SlowStore(MemoryStore):
    """Widens the gap between a route's check and its write."""

    def update(self, annotation):
        time.sleep(0.2)
        super().update(annotation)

    def update_many(self, annotations):
        time.sleep(0.2)  # before the store's own lock, which readers also take
        super().update_many(annotations)


@pytest.mark.parametrize("route", ["single", "batch"])
def test_only_one_of_two_edits_of_the_same_version_is_accepted(route):
    store, oplog, app = _SlowStore(), InMemoryOpLog(), create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: oplog
    payload = {
        "tier": "words",
        "reference": {
            "kind": "media",
            "asset_id": "a",
            "interval": {
                "start": {"v": 0, "r": 1000},
                "end": {"v": 100, "r": 1000},
            },
        },
        "body": {},
        "body_schema_uri": "annot://schema/test/v1",
    }
    with TestClient(app) as client:
        created = client.post("/annotations", json=payload)
        assert created.status_code == 201, created.text
        ann_id, etag = created.json()["id"], created.headers["ETag"]

        def edit(confidence):
            patch = {"confidence": confidence}
            if route == "single":
                return client.patch(
                    f"/annotations/{ann_id}", json=patch, headers={"If-Match": etag}
                ).status_code
            item = {"id": ann_id, "patch": patch, "if_match": etag}
            return client.patch("/annotations", json=[item]).status_code

        with ThreadPoolExecutor(2) as pool:
            codes = sorted(pool.map(edit, [0.1, 0.9]))
    assert codes == [200, 412]


_HOLDER = (
    "import sys\n"
    "from lacing.store.locking import writing\n"
    "from lacing.store import SqliteStore\n"
    "s = SqliteStore(sys.argv[1])\n"
    "with writing(s):\n"
    "    print('holding', flush=True)\n"
    "    sys.stdin.readline()\n"
)


def test_a_write_waits_for_another_process_writing_the_same_file(tmp_path):
    """The write lock reaches other processes on the same ``.annot`` file."""
    import subprocess
    import sys

    from lacing.store import SqliteStore
    from lacing.tier import Tier

    path = tmp_path / "shared.annot"
    store = SqliteStore(path, check_same_thread=False)
    store.add_tier(Tier("words"))
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = InMemoryOpLog
    payload = {
        "tier": "words",
        "reference": {
            "kind": "media",
            "asset_id": "a",
            "interval": {"start": {"v": 0, "r": 1000}, "end": {"v": 9, "r": 1000}},
        },
        "body": {},
        "body_schema_uri": "annot://schema/test/v1",
    }
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLDER, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "holding"
        with TestClient(app) as client, ThreadPoolExecutor(1) as pool:
            pending = pool.submit(client.post, "/annotations", json=payload)
            time.sleep(0.3)
            assert not pending.done()  # waiting on the other process
            holder.communicate("\n", timeout=30)  # it lets go
            assert pending.result(timeout=30).status_code == 201
    finally:
        if holder.poll() is None:
            holder.kill()
        store.close()


_SOME_ID = "00000000-0000-4000-8000-000000000001"
_MUTATING_REQUESTS = {
    "create annotation": ("post", "/annotations", {"json": "ANNOTATION"}),
    "delete annotation": ("delete", f"/annotations/{_SOME_ID}", {}),
    "patch annotation": (
        "patch",
        f"/annotations/{_SOME_ID}",
        {"json": {}, "headers": {"If-Match": "*"}},
    ),
    "patch annotations": (
        "patch",
        "/annotations",
        {"json": [{"id": _SOME_ID, "patch": {}}]},
    ),
    "create tier": ("post", "/tiers", {"json": {"name": "new"}}),
    "delete tier": ("delete", "/tiers/words", {}),
    "restore": ("post", f"/trash/{_SOME_ID}/restore", {}),
    "purge": ("delete", f"/trash/{_SOME_ID}", {}),
    "set meta": ("put", "/meta/k", {"json": {"value": "v"}}),
    "import": (
        "post",
        "/import?format=webvtt&rate=1000",
        {"files": {"file": ("a.vtt", b"WEBVTT\n\n00:00.000 --> 00:01.000\nhi\n")}},
    ),
}


@pytest.mark.parametrize("name", sorted(_MUTATING_REQUESTS))
def test_every_mutating_route_waits_for_the_store_write_lock(name):
    """Each route takes the store's lock before it reads, so another holder of it
    (another process, the MCP server, the worker) is never overtaken (lacing#226)."""
    from lacing.store.locking import WRITE_LOCK_KEY
    from lacing.tier import Tier

    from lacing.store import SqliteStore

    # MemoryStore keeps no metadata, so PUT /meta needs a store that does
    store = (
        SqliteStore(":memory:", check_same_thread=False)
        if name == "set meta"
        else MemoryStore()
    )
    store.add_tier(Tier("words"))
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = InMemoryOpLog
    method, url, kwargs = _MUTATING_REQUESTS[name]
    if kwargs.get("json") == "ANNOTATION":
        kwargs = {
            "json": {
                "tier": "words",
                "reference": {
                    "kind": "media",
                    "asset_id": "a",
                    "interval": {
                        "start": {"v": 0, "r": 1000},
                        "end": {"v": 9, "r": 1000},
                    },
                },
                "body": {},
                "body_schema_uri": "annot://schema/test/v1",
            }
        }
    with TestClient(app) as client, ThreadPoolExecutor(1) as pool:
        with store.lock(WRITE_LOCK_KEY):  # another writer holds it
            pending = pool.submit(getattr(client, method), url, **kwargs)
            time.sleep(0.3)
            assert not pending.done(), f"{name} did not wait for the lock"
        assert pending.result(timeout=30).status_code < 500
