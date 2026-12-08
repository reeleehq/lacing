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
