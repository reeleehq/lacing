"""Tests for the FastAPI server.

Uses FastAPI's ``TestClient`` (httpx under the hood). Each test gets a
fresh in-memory ``MemoryStore`` via ``app.dependency_overrides``.
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from lacing.adapters import webvtt as _webvtt_adapter  # noqa: E402, F401  registers
from lacing.model import Annotation, MediaRef, Provenance  # noqa: E402
from lacing.oplog import InMemoryOpLog  # noqa: E402
from lacing.server import create_app  # noqa: E402
from lacing.server.deps import get_oplog, get_store  # noqa: E402
from lacing.store import MemoryStore  # noqa: E402
from lacing.tier import Tier, TierStereotype  # noqa: E402
from lacing.time import RationalTime, TimeInterval  # noqa: E402


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def store() -> MemoryStore:
    """Fresh per-test in-memory store."""
    s = MemoryStore()
    s.add_tier(Tier("words"))
    return s


@pytest.fixture
def oplog() -> InMemoryOpLog:
    """Fresh per-test in-memory op-log."""
    return InMemoryOpLog()


@pytest.fixture
def client(store, oplog) -> TestClient:
    """TestClient with both store and op-log overridden to per-test fixtures."""
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: oplog
    return TestClient(app)


def _annotation_payload(
    *,
    tier: str = "words",
    start_ms: int = 0,
    end_ms: int = 1000,
    text: str = "hello",
) -> dict:
    return {
        "tier": tier,
        "reference": {
            "kind": "media",
            "asset_id": "blake3:test",
            "interval": {
                "start": {"v": start_ms, "r": 1000},
                "end": {"v": end_ms, "r": 1000},
            },
        },
        "body": {"text": text},
        "body_schema_uri": "annot://schema/word/v1",
    }


# ---------------------------------------------------------------------------
# health + meta
# ---------------------------------------------------------------------------


class TestHealth:
    def test_health_ok(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# tiers
# ---------------------------------------------------------------------------


class TestTiers:
    def test_create(self, client):
        r = client.post(
            "/tiers",
            json={
                "name": "phonemes",
                "stereotype": "TIME_SUBDIVISION",
                "parent": "words",
            },
        )
        assert r.status_code == 201
        body = r.json()
        assert body["name"] == "phonemes"
        assert body["stereotype"] == "TIME_SUBDIVISION"
        assert body["parent"] == "words"

    def test_list(self, client):
        r = client.get("/tiers")
        assert r.status_code == 200
        names = {t["name"] for t in r.json()}
        assert "words" in names

    def test_get_existing(self, client):
        r = client.get("/tiers/words")
        assert r.status_code == 200
        assert r.json()["name"] == "words"

    def test_get_missing(self, client):
        r = client.get("/tiers/never")
        assert r.status_code == 404

    def test_invalid_stereotype_rejected(self, client):
        r = client.post(
            "/tiers",
            json={"name": "x", "stereotype": "NOT_A_REAL_STEREOTYPE"},
        )
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# annotations CRUD
# ---------------------------------------------------------------------------


class TestAnnotations:
    def test_create_returns_etag(self, client):
        r = client.post("/annotations", json=_annotation_payload())
        assert r.status_code == 201
        assert "ETag" in r.headers
        body = r.json()
        assert body["tier"] == "words"
        assert "id" in body
        assert body["provenance"]["was_generated_by"] == "server:lacing"

    def test_create_stamps_the_creation_time_not_tick_zero(self, client):
        """lacing#35: ``generated_at_time`` must be when the REST create
        happened. It used to be ``RationalTime.zero()`` — every REST-created
        annotation at tick 0, oldest-forever to any consumer ordering by it."""
        r = client.post("/annotations", json=_annotation_payload())
        wire = r.json()["provenance"]["generated_at_time"]
        stamped = wire["v"] / wire["r"]
        assert stamped > 0

    def test_get_returns_etag(self, client):
        post = client.post("/annotations", json=_annotation_payload())
        ann_id = post.json()["id"]

        get = client.get(f"/annotations/{ann_id}")
        assert get.status_code == 200
        assert "ETag" in get.headers
        assert get.headers["ETag"] == post.headers["ETag"]
        assert get.json()["id"] == ann_id

    def test_get_missing_404(self, client):
        r = client.get(f"/annotations/{uuid4()}")
        assert r.status_code == 404

    def test_delete(self, client):
        post = client.post("/annotations", json=_annotation_payload())
        ann_id = post.json()["id"]
        d = client.delete(f"/annotations/{ann_id}")
        assert d.status_code == 204
        # Idempotent? 404 on second delete.
        d2 = client.delete(f"/annotations/{ann_id}")
        assert d2.status_code == 404

    def test_invalid_reference_kind(self, client):
        bad = _annotation_payload()
        bad["reference"] = {"kind": "lol", "asset_id": "x"}
        r = client.post("/annotations", json=bad)
        assert r.status_code == 400

    def test_explicit_id_preserved(self, client):
        my_id = str(uuid4())
        payload = _annotation_payload()
        payload["id"] = my_id
        r = client.post("/annotations", json=payload)
        assert r.status_code == 201
        assert r.json()["id"] == my_id


# ---------------------------------------------------------------------------
# annotations list / filter
# ---------------------------------------------------------------------------


class TestAnnotationList:
    def _seed(self, client) -> None:
        # Three annotations: 0-1s, 1-2s, 5-6s on tier 'words'.
        for s, e in [(0, 1000), (1000, 2000), (5000, 6000)]:
            client.post("/annotations", json=_annotation_payload(start_ms=s, end_ms=e))

    def test_list_all(self, client):
        self._seed(client)
        r = client.get("/annotations")
        assert r.status_code == 200
        assert len(r.json()) == 3

    def test_list_window_intersects(self, client):
        self._seed(client)
        r = client.get(
            "/annotations",
            params={
                "start": 0.5,
                "end": 1.5,
                "rate": 1000,
                "relation": "intersects",
            },
        )
        assert r.status_code == 200
        # [0, 1) and [1, 2) both intersect [0.5, 1.5)
        assert len(r.json()) == 2

    def test_list_window_during(self, client):
        self._seed(client)
        r = client.get(
            "/annotations",
            params={
                "start": -1,
                "end": 1.5,
                "rate": 1000,
                "relation": "during",
            },
        )
        assert r.status_code == 200
        # Only [0, 1) is strictly during [-1, 1.5)
        assert len(r.json()) == 1

    def test_list_partial_window_400(self, client):
        r = client.get("/annotations", params={"start": 0.5})
        assert r.status_code == 400

    def test_list_filter_by_tier(self, client):
        client.post("/annotations", json=_annotation_payload(tier="words"))
        # Pre-create a second tier, then add to it.
        client.post("/tiers", json={"name": "phonemes"})
        client.post(
            "/annotations", json=_annotation_payload(tier="phonemes", text="ph")
        )

        r = client.get("/annotations", params={"tier": "phonemes"})
        assert r.status_code == 200
        assert all(a["tier"] == "phonemes" for a in r.json())
        assert len(r.json()) == 1

    def test_list_unknown_relation_400(self, client):
        self._seed(client)
        r = client.get(
            "/annotations",
            params={"start": 0, "end": 10, "rate": 1000, "relation": "bogus"},
        )
        assert r.status_code == 400

    def test_list_limit(self, client):
        self._seed(client)
        r = client.get("/annotations", params={"limit": 2})
        assert r.status_code == 200
        assert len(r.json()) == 2


# ---------------------------------------------------------------------------
# PATCH with ETag
# ---------------------------------------------------------------------------


class TestPatchETag:
    def _create(self, client) -> tuple[str, str]:
        r = client.post("/annotations", json=_annotation_payload())
        return r.json()["id"], r.headers["ETag"]

    def test_patch_with_correct_etag(self, client):
        ann_id, etag = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": etag},
            json={"body": {"text": "updated"}},
        )
        assert r.status_code == 200
        assert r.json()["body"]["text"] == "updated"
        assert r.headers["ETag"] != etag  # new content -> new ETag

    def test_patch_with_wildcard_etag(self, client):
        ann_id, _etag = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": "*"},
            json={"confidence": 0.5},
        )
        assert r.status_code == 200
        assert r.json()["confidence"] == 0.5

    def test_patch_without_if_match_428(self, client):
        ann_id, _ = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            json={"body": {"text": "x"}},
        )
        assert r.status_code == 428  # Precondition Required

    def test_patch_with_stale_etag_412(self, client):
        ann_id, _ = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": '"deadbeef"'},
            json={"body": {"text": "x"}},
        )
        assert r.status_code == 412

    def test_patch_with_malformed_etag_400(self, client):
        ann_id, _ = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": "no-quotes"},
            json={"body": {"text": "x"}},
        )
        assert r.status_code == 400

    def test_patch_missing_annotation_404(self, client):
        r = client.patch(
            f"/annotations/{uuid4()}",
            headers={"If-Match": '"x"'},
            json={"body": {"text": "x"}},
        )
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# import / export
# ---------------------------------------------------------------------------


SAMPLE_VTT = """WEBVTT

1
00:00:00.000 --> 00:00:01.500
hello

2
00:00:01.500 --> 00:00:03.000
world
"""


class TestImportExport:
    def test_list_formats(self, client):
        r = client.get("/formats")
        assert r.status_code == 200
        names = {fmt["name"] for fmt in r.json()}
        assert "webvtt" in names

    def test_import_webvtt(self, client):
        files = {
            "file": ("sample.vtt", SAMPLE_VTT.encode("utf-8"), "text/vtt"),
        }
        r = client.post(
            "/import",
            params={"format": "webvtt", "rate": 1000},
            files=files,
        )
        assert r.status_code == 201
        body = r.json()
        assert body["format"] == "webvtt"
        assert body["annotations_added"] == 2

        # And the store now has them.
        ann_list = client.get("/annotations").json()
        assert len(ann_list) == 2

    def test_import_unknown_format_400(self, client):
        files = {"file": ("x.bin", b"hi", "application/octet-stream")}
        r = client.post("/import", params={"format": "neverheard"}, files=files)
        assert r.status_code == 400

    def test_import_malformed_file_is_422(self, client):
        files = {"file": ("bad.vtt", b"\xff\xfe not a vtt \x00", "text/vtt")}
        r = client.post("/import", params={"format": "webvtt"}, files=files)
        assert r.status_code == 422
        assert "webvtt" in r.json()["detail"]

    def test_import_store_failure_rolls_back(self, client, store, oplog):
        files = {"file": ("s.vtt", SAMPLE_VTT.encode("utf-8"), "text/vtt")}
        real_add, calls = store.add, []

        def flaky_add(ann):
            calls.append(ann)
            if len(calls) == 2:
                raise ValueError("boom")
            return real_add(ann)

        store.add = flaky_add
        r = client.post(
            "/import", params={"format": "webvtt", "rate": 1000}, files=files
        )
        assert r.status_code == 422
        assert len(list(store.all())) == 0
        assert len(list(oplog.entries())) == 0

    def test_import_failure_keeps_existing_data_and_tiers(self, client, store):
        client.post(
            "/import",
            params={"format": "webvtt", "rate": 1000},
            files={"file": ("a.vtt", SAMPLE_VTT.encode(), "text/vtt")},
        )
        before = sorted(a.id for a in store.all())
        tiers_before = sorted(t.name for t in store.tiers())
        # the same file again: its ids may clash, or its store write may fail; either
        # way what was there stays and no half import remains.
        real_add = store.add

        def failing(ann):
            raise ValueError("boom")

        store.add = failing
        r = client.post(
            "/import",
            params={"format": "webvtt", "rate": 1000},
            files={"file": ("a.vtt", SAMPLE_VTT.encode(), "text/vtt")},
        )
        store.add = real_add
        assert r.status_code == 422 and "boom" in r.json()["detail"]
        assert sorted(a.id for a in store.all()) == before
        assert sorted(t.name for t in store.tiers()) == tiers_before

    def test_import_clashing_id_is_409_and_leaves_the_original(self, client, store):
        # a re-import of an export keeps ids: dump, then import into the same store
        client.post(
            "/import",
            params={"format": "webvtt", "rate": 1000},
            files={"file": ("a.vtt", SAMPLE_VTT.encode(), "text/vtt")},
        )
        exported = client.get("/export", params={"format": "annot"})
        assert exported.status_code == 200
        before = [a.model_dump(mode="json") for a in store.all()]
        r = client.post(
            "/import",
            params={"format": "annot", "rate": 1000},
            files={"file": ("a.annot", exported.content, "application/octet-stream")},
        )
        assert r.status_code == 409
        assert [a.model_dump(mode="json") for a in store.all()] == before

    def test_export_webvtt(self, client):
        # First create an annotation that uses the WebVTT body shape:
        client.post(
            "/annotations",
            json={
                "tier": "cues",
                "reference": {
                    "kind": "media",
                    "asset_id": "x",
                    "interval": {
                        "start": {"v": 0, "r": 1000},
                        "end": {"v": 1500, "r": 1000},
                    },
                },
                "body": {"text": "hello", "id": None, "settings": {}},
                "body_schema_uri": "annot://schema/webvtt-cue/v1",
            },
        )
        # Need a 'cues' tier to exist.
        client.post("/tiers", json={"name": "cues"})

        r = client.get("/export", params={"format": "webvtt"})
        assert r.status_code == 200
        assert r.content.startswith(b"WEBVTT")
        assert b"hello" in r.content

    def test_export_unknown_format_400(self, client):
        r = client.get("/export", params={"format": "neverheard"})
        assert r.status_code == 400


# ---------------------------------------------------------------------------
# schemas
# ---------------------------------------------------------------------------


class TestSchemas:
    def test_list_schemas(self, client):
        r = client.get("/schemas")
        assert r.status_code == 200
        uris = r.json()
        # Built-in body schemas are registered at app startup.
        assert "annot://schema/word/v1" in uris

    def test_get_schema_for_word_v1(self, client):
        r = client.get("/schemas/annot://schema/word/v1")
        assert r.status_code == 200
        body = r.json()
        assert "properties" in body
        assert "text" in body["properties"]

    def test_get_schema_unknown_404(self, client):
        r = client.get("/schemas/annot://schema/never/v1")
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# meta
# ---------------------------------------------------------------------------


class TestMeta:
    def test_get_meta_when_unsupported(self, client):
        # MemoryStore has no get_meta — endpoint returns {} not 500.
        r = client.get("/meta")
        assert r.status_code == 200
        assert r.json() == {}

    def test_set_meta_when_unsupported(self, client):
        # MemoryStore has no set_meta — should return 405.
        r = client.put("/meta/foo", json={"value": "bar"})
        assert r.status_code == 405

    def test_meta_with_sqlite_store(self):
        # Wire a SqliteStore in instead — it has get/set_meta. The server
        # runs sync endpoints in a worker thread, so we must allow
        # cross-thread use of the SQLite connection.
        from lacing.server.deps import get_store
        from lacing.store import SqliteStore

        sqlite = SqliteStore(":memory:", check_same_thread=False)
        try:
            app = create_app()
            app.dependency_overrides[get_store] = lambda: sqlite
            client = TestClient(app)

            put = client.put("/meta/project", json={"value": "demo"})
            assert put.status_code == 200
            get = client.get("/meta")
            assert get.status_code == 200
            assert get.json().get("project") == "demo"
            assert "schema_version" in get.json()
        finally:
            sqlite.close()


# ---------------------------------------------------------------------------
# PATCH reference: move an annotation in time (lacing#213)
# ---------------------------------------------------------------------------


class TestPatchReference:
    def _create(self, client, **kw) -> tuple[str, str]:
        r = client.post("/annotations", json=_annotation_payload(**kw))
        return r.json()["id"], r.headers["ETag"]

    def _moved(self, start_ms: int, end_ms: int) -> dict:
        return {
            "kind": "media",
            "asset_id": "blake3:test",
            "interval": {
                "start": {"v": start_ms, "r": 1000},
                "end": {"v": end_ms, "r": 1000},
            },
        }

    def test_a_patch_moves_the_annotation_and_the_index_follows(self, client):
        ann_id, etag = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": etag},
            json={"reference": self._moved(5000, 6000)},
        )
        assert r.status_code == 200, r.text
        assert r.json()["reference"]["interval"]["start"] == {"v": 5000, "r": 1000}
        assert r.headers["ETag"] != etag
        found = client.get(
            "/annotations", params={"start": 5, "end": 6, "rate": 1}
        ).json()
        assert [a["id"] for a in found] == [ann_id]
        gone = client.get(
            "/annotations", params={"start": 0, "end": 1, "rate": 1}
        ).json()
        assert ann_id not in [a["id"] for a in gone]

    def test_a_bad_reference_is_refused_and_nothing_changes(self, client):
        ann_id, etag = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": etag},
            json={"reference": {"kind": "planet"}},
        )
        assert r.status_code == 400
        bad = self._moved(6000, 5000)  # end before start
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": etag},
            json={"reference": bad},
        )
        assert r.status_code == 422
        assert client.get(f"/annotations/{ann_id}").headers["ETag"] == etag

    def test_an_invalid_schema_uri_is_now_refused_too(self, client):
        ann_id, etag = self._create(client)
        r = client.patch(
            f"/annotations/{ann_id}",
            headers={"If-Match": etag},
            json={"body_schema_uri": "not a schema uri"},
        )
        assert r.status_code == 422


def test_delete_tier_removes_only_an_unused_tier(client, store, oplog):
    client.post("/tiers", json={"name": "words"})
    client.post(
        "/tiers",
        json={"name": "phones", "parent": "words", "stereotype": "INCLUDED_IN"},
    )

    refused = client.delete("/tiers/words")
    assert refused.status_code == 409 and "phones" in refused.json()["detail"]
    assert store.get_tier("words") is not None

    gone = client.delete("/tiers/phones")
    assert gone.status_code == 204 and "X-Lacing-Clock" in gone.headers
    assert store.get_tier("phones") is None

    clock = oplog.latest_clock()
    again = client.delete("/tiers/phones")  # idempotent, and nothing is logged
    assert again.status_code == 204 and oplog.latest_clock() == clock

    snapshot = client.get("/state-at", params={"clock": clock}).json()
    assert [t["name"] for t in snapshot["tiers"]] == ["words"]


def test_delete_tier_with_annotations_is_refused(client, store):
    client.post("/tiers", json={"name": "words"})
    assert client.post("/annotations", json=_annotation_payload()).status_code == 201
    refused = client.delete("/tiers/words")
    assert refused.status_code == 409 and "1 annotation" in refused.json()["detail"]
    assert store.get_tier("words") is not None


def _two_annotations(client):
    created = [
        client.post(
            "/annotations", json=_annotation_payload(start_ms=s, end_ms=s + 100)
        )
        for s in (0, 1000)
    ]
    return [(r.json()["id"], r.headers["ETag"]) for r in created]


def test_batch_patch_applies_all_and_returns_new_etags(client, oplog):
    pairs = _two_annotations(client)
    before = oplog.latest_clock()
    items = [{"id": i, "patch": {"confidence": 0.5}, "if_match": e} for i, e in pairs]
    done = client.patch("/annotations", json=items)
    assert done.status_code == 200
    assert [r["annotation"]["confidence"] for r in done.json()] == [0.5, 0.5]
    assert oplog.latest_clock() == before + 2
    for row in done.json():
        got = client.get(f"/annotations/{row['annotation']['id']}")
        assert got.headers["ETag"] == row["etag"]


def test_batch_patch_writes_nothing_when_one_entry_fails(client, oplog):
    (first, etag), (second, _) = _two_annotations(client)
    before = oplog.latest_clock()
    refused = client.patch(
        "/annotations",
        json=[
            {"id": first, "patch": {"confidence": 0.5}, "if_match": etag},
            {"id": second, "patch": {"confidence": 0.5}, "if_match": '"stale"'},
        ],
    )
    assert refused.status_code == 412
    assert [f["id"] for f in refused.json()["detail"]] == [second]
    assert client.get(f"/annotations/{first}").json()["confidence"] is None
    assert oplog.latest_clock() == before

    twice = [{"id": first, "patch": {}, "if_match": "*"}] * 2
    assert client.patch("/annotations", json=twice).status_code == 422
    assert client.patch("/annotations", json=[]).status_code == 422


def test_the_etag_handed_out_is_the_one_a_read_returns(oplog):
    """A store that normalises on write must not make the new ETag stale."""
    from lacing.store.memory import MemoryStore

    class _Normalising(MemoryStore):
        def add(self, annotation):
            super().add(annotation.model_copy(update={"confidence": 0.5}))

    store, app = _Normalising(), create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: oplog
    normalising = TestClient(app)
    created = normalising.post("/annotations", json=_annotation_payload())
    read = normalising.get(f"/annotations/{created.json()['id']}")
    assert created.headers["ETag"] == read.headers["ETag"]


def test_imported_data_is_in_a_replay_of_the_log(client, oplog):
    srt = b"1\n00:00:00,000 --> 00:00:01,000\nhello\n"
    done = client.post(
        "/import", params={"format": "srt"}, files={"file": ("a.srt", srt)}
    )
    assert done.status_code == 201, done.text
    snapshot = client.get("/state-at", params={"clock": oplog.latest_clock()}).json()
    assert len(snapshot["annotations"]) == done.json()["annotations_added"] == 1


def test_posting_an_existing_id_is_refused_and_logs_nothing(client, oplog):
    payload = {**_annotation_payload(), "id": "11111111-1111-1111-1111-111111111111"}
    assert client.post("/annotations", json=payload).status_code == 201
    clock = oplog.latest_clock()
    again = client.post("/annotations", json={**payload, "confidence": 0.9})
    assert again.status_code == 409 and oplog.latest_clock() == clock


@pytest.mark.parametrize(
    "change",
    [
        {"confidence": 2},
        {"body_schema_uri": "bad"},
        {"provenance": {}},
    ],
)
def test_posting_an_invalid_annotation_is_a_422_and_logs_nothing(client, oplog, change):
    clock = oplog.latest_clock()
    r = client.post("/annotations", json={**_annotation_payload(), **change})
    assert r.status_code == 422, r.text
    assert oplog.latest_clock() == clock


def test_a_deleted_annotation_can_be_restored_once(client, oplog):
    created = client.post("/annotations", json=_annotation_payload())
    ann_id, etag = created.json()["id"], created.headers["ETag"]
    assert client.delete(f"/annotations/{ann_id}").status_code == 204
    assert client.get(f"/annotations/{ann_id}").status_code == 404
    [entry] = client.get("/trash").json()
    assert entry["annotation"]["id"] == ann_id and entry["deleted_at"]

    back = client.post(f"/trash/{ann_id}/restore")
    assert back.status_code == 201 and back.headers["ETag"] == etag
    assert client.get("/trash").json() == []
    assert client.post(f"/trash/{ann_id}/restore").status_code == 404
    snapshot = client.get("/state-at", params={"clock": oplog.latest_clock()}).json()
    assert [a["id"] for a in snapshot["annotations"]] == [ann_id]


def test_restore_refuses_a_taken_id_and_purge_forgets(client):
    ann_id = client.post("/annotations", json=_annotation_payload()).json()["id"]
    client.delete(f"/annotations/{ann_id}")
    again = {**_annotation_payload(), "id": ann_id}
    assert client.post("/annotations", json=again).status_code == 201
    assert client.post(f"/trash/{ann_id}/restore").status_code == 409
    assert client.delete(f"/trash/{ann_id}").status_code == 204
    assert client.delete(f"/trash/{ann_id}").status_code == 404


def test_each_store_has_its_own_trash(oplog):
    from lacing.store.memory import MemoryStore

    stores, app = [MemoryStore(), MemoryStore()], create_app()
    current = [stores[0]]
    app.dependency_overrides[get_store] = lambda: current[0]
    app.dependency_overrides[get_oplog] = lambda: oplog
    one_app = TestClient(app)
    ann_id = one_app.post("/annotations", json=_annotation_payload()).json()["id"]
    one_app.delete(f"/annotations/{ann_id}")
    assert len(one_app.get("/trash").json()) == 1
    current[0] = stores[1]
    assert one_app.get("/trash").json() == []


def test_stores_reopened_per_request_keep_their_trash(oplog, tmp_path):
    from lacing.store.sqlite import SqliteStore
    from lacing.tier import Tier

    path = str(tmp_path / "a.db")
    first = SqliteStore(path)
    first.add_tier(Tier(_annotation_payload()["tier"]))
    app = create_app()
    app.dependency_overrides[get_store] = lambda: SqliteStore(path)
    app.dependency_overrides[get_oplog] = lambda: oplog
    per_request = TestClient(app)
    ann_id = per_request.post("/annotations", json=_annotation_payload()).json()["id"]
    assert per_request.delete(f"/annotations/{ann_id}").status_code == 204
    assert per_request.post(f"/trash/{ann_id}/restore").status_code == 201


def test_a_delete_outside_http_is_recoverable_and_a_failed_one_leaves_no_entry(oplog):
    from uuid import UUID

    from lacing.server import operations
    from lacing.server.trash_bin import trash_for
    from lacing.store.memory import MemoryStore

    class _Stuck(MemoryStore):
        def remove(self, annotation_id):
            raise RuntimeError("nope")

    app = create_app()
    for store in (MemoryStore(), _Stuck()):
        current = store  # FastAPI would copy a lambda default
        app.dependency_overrides[get_store] = lambda: current
        app.dependency_overrides[get_oplog] = lambda: oplog
        created = TestClient(app).post("/annotations", json=_annotation_payload())
        ann_id = UUID(created.json()["id"])
        if isinstance(store, _Stuck):
            with pytest.raises(RuntimeError):
                operations.remove_annotation(store, oplog, ann_id)
            assert not trash_for(store)
        else:
            operations.remove_annotation(store, oplog, ann_id)
            assert str(ann_id) in trash_for(store)


def test_a_persistent_trash_survives_a_restart(oplog, tmp_path):
    """lacing#217: a bin in a folder beside the .annot file outlives the process."""
    from fastapi import Depends

    from lacing.server.deps import get_trash
    from lacing.server.trash_bin import TRASH_FOLDER_SUFFIX, persistent_trash
    from lacing.store.sqlite import SqliteStore
    from lacing.tier import Tier

    path = str(tmp_path / "a.annot")
    with SqliteStore(path) as setup:
        setup.add_tier(Tier(_annotation_payload()["tier"]))

    def serve():
        store = SqliteStore(path, check_same_thread=False)
        app = create_app()
        app.dependency_overrides[get_store] = lambda: store
        app.dependency_overrides[get_oplog] = lambda: oplog
        app.dependency_overrides[get_trash] = lambda s=Depends(get_store): (
            persistent_trash(s)
        )
        return TestClient(app), store

    first, store = serve()
    ann_id = first.post("/annotations", json=_annotation_payload()).json()["id"]
    assert first.delete(f"/annotations/{ann_id}").status_code == 204
    store.close()
    assert (tmp_path / f"a.annot{TRASH_FOLDER_SUFFIX}").is_dir()

    from lacing.server import trash_bin

    trash_bin._PERSISTENT.clear()  # as a new process would start
    second, store = serve()
    [entry] = second.get("/trash").json()
    assert entry["annotation"]["id"] == ann_id
    assert second.post(f"/trash/{ann_id}/restore").status_code == 201
    assert second.get("/trash").json() == []
    store.close()


def test_a_persistent_trash_needs_a_folder_when_the_store_has_no_file():
    from lacing.server.trash_bin import persistent_trash

    with pytest.raises(ValueError, match="folder="):
        persistent_trash(MemoryStore())


def test_a_bin_forgets_old_and_excess_deletions():
    from datetime import datetime, timedelta, timezone

    from lacing.server.trash_bin import BoundedTrash

    t0 = datetime(2026, 1, 10, tzinfo=timezone.utc)
    bin = BoundedTrash(
        {},
        max_entries=3,
        max_age=timedelta(days=2),
        prune_every=timedelta(0),
        prune_to=1.0,
        now=lambda: t0,
    )

    def put(key, days_ago):
        at = (t0 - timedelta(days=days_ago)).isoformat()
        bin[key] = {"annotation": {}, "deleted_at": at}

    put("stale", 5)
    put("fresh", 0)
    assert sorted(bin) == ["fresh"]  # the stale one expired on the next put
    for key in ("a", "b", "c"):
        put(key, 1)
    assert len(bin) == 3 and "fresh" in bin  # the newest kept, past the cap
    put("late", 3)  # an entry put already expired is kept until a later prune
    assert "late" in bin


def test_the_default_bin_is_bounded():
    from lacing.server.trash_bin import DFLT_MAX_ENTRIES, BoundedTrash, trash_for

    bin = trash_for(MemoryStore())
    assert isinstance(bin, BoundedTrash) and bin.max_entries == DFLT_MAX_ENTRIES


def test_a_malformed_entry_never_breaks_a_delete(tmp_path):
    """A naive, missing or garbage ``deleted_at`` ranks as oldest; the put succeeds."""
    from lacing.server.trash_bin import BoundedTrash

    bin = BoundedTrash({}, max_entries=2)
    bin.entries["naive"] = {"annotation": {}, "deleted_at": "2000-01-01T00:00:00"}
    bin.entries["missing"] = {"annotation": {}}
    bin.entries["garbage"] = "not an entry"
    bin["new"] = {"annotation": {}, "deleted_at": "2099-01-01T00:00:00+00:00"}
    assert "new" in bin and len(bin) <= 2


def test_a_persistent_bin_removes_forgotten_files_rather_than_trashing_them(
    tmp_path, monkeypatch
):
    from lacing.server.trash_bin import persistent_trash

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    bin = persistent_trash(None, folder=tmp_path / "bin", max_entries=1)
    bin["a"] = {"annotation": {}, "deleted_at": "2026-01-01T00:00:00+00:00"}
    bin["b"] = {"annotation": {}, "deleted_at": "2026-01-02T00:00:00+00:00"}
    del bin["b"]
    assert list(bin) == [] and list((tmp_path / "bin").iterdir()) == []
    leftovers = [p for p in tmp_path.rglob("*.json") if "bin" not in p.parts]
    assert leftovers == []  # nothing went to an OS trash


def test_a_bin_refuses_bounds_that_keep_nothing():
    from datetime import timedelta

    from lacing.server.trash_bin import BoundedTrash

    with pytest.raises(ValueError):
        BoundedTrash({}, max_entries=0)
    with pytest.raises(ValueError):
        BoundedTrash({}, max_age=timedelta(0))


def test_a_bin_under_its_cap_scans_for_expiry_at_most_once_per_interval():
    from datetime import datetime, timedelta, timezone

    from lacing.server.trash_bin import BoundedTrash

    clock = [datetime(2026, 1, 10, tzinfo=timezone.utc)]
    bin = BoundedTrash({}, max_age=timedelta(days=1), now=lambda: clock[0])
    old = {"annotation": {}, "deleted_at": "2026-01-01T00:00:00+00:00"}
    bin["old"] = old  # the first put scans, sparing what it put
    bin["x"] = old
    assert "old" in bin  # no scan within the hour
    clock[0] += bin.prune_every
    bin["y"] = old
    assert sorted(bin) == ["y"]


def test_a_full_bin_prunes_to_a_low_water_mark_so_puts_do_not_all_scan():
    from lacing.server.trash_bin import BoundedTrash

    reads = []

    class Counting(dict):
        def __getitem__(self, key):
            reads.append(key)
            return super().__getitem__(key)

    bin = BoundedTrash(Counting(), max_entries=10, max_age=None, prune_to=0.5)
    for i in range(11):
        bin[f"{i:02}"] = {
            "annotation": {},
            "deleted_at": f"2026-01-01T00:00:{i:02}+00:00",
        }
    assert len(bin) == 5  # pruned to half on going over
    reads.clear()
    for i in range(11, 16):
        bin[f"{i:02}"] = {
            "annotation": {},
            "deleted_at": f"2026-01-01T00:00:{i:02}+00:00",
        }
    assert reads == []  # back under the cap: no scan


def test_a_corrupt_file_in_a_persistent_bin_is_dropped_and_skipped(tmp_path):
    from lacing.server.trash_bin import persistent_trash, readable_entries

    bin = persistent_trash(None, folder=tmp_path / "bin", max_entries=2)
    (tmp_path / "bin" / "broken.json").write_text("{not json")
    assert list(readable_entries(bin)) == []  # GET /trash lists around it
    for day in (1, 2, 3):
        bin[f"k{day}"] = {
            "annotation": {},
            "deleted_at": f"2026-01-0{day}T00:00:00+00:00",
        }
    assert "broken" not in bin and len(bin) <= 2


def test_a_bin_scans_again_when_the_clock_goes_back():
    from datetime import datetime, timedelta, timezone

    from lacing.server.trash_bin import BoundedTrash

    clock = [datetime(2026, 1, 10, tzinfo=timezone.utc)]
    bin = BoundedTrash({}, max_age=timedelta(days=1), now=lambda: clock[0])
    old = {"annotation": {}, "deleted_at": "2026-01-01T00:00:00+00:00"}
    bin["old"] = old  # the first scan spares what it put
    bin["x"] = old  # within the hour: no scan
    clock[0] -= timedelta(days=3)  # the clock goes back
    bin["y"] = old
    assert sorted(bin) == ["y"]


def test_a_read_that_fails_keeps_the_entry_and_a_corrupt_one_goes():
    """Only a corrupt entry is dropped: a transient read error (file handles,
    permissions) never deletes a restorable deletion (review of #217)."""
    from datetime import datetime, timedelta, timezone

    from lacing.server.trash_bin import BoundedTrash

    class Flaky(dict):
        def __getitem__(self, key):
            if key == "flaky":
                raise OSError(24, "Too many open files")
            if key == "corrupt":
                raise ValueError("not JSON")
            return super().__getitem__(key)

    t0 = datetime(2026, 1, 10, tzinfo=timezone.utc)
    entry = {"annotation": {}, "deleted_at": t0.isoformat()}
    files = Flaky(flaky=entry, corrupt=entry)
    bin = BoundedTrash(files, max_age=timedelta(days=1), now=lambda: t0)
    bin["new"] = entry
    assert sorted(dict.keys(files)) == ["flaky", "new"]


def test_a_file_that_cannot_be_removed_does_not_stop_the_prune():
    from lacing.server.trash_bin import BoundedTrash

    class Stuck(dict):
        def __delitem__(self, key):
            if key == "stuck":
                raise PermissionError(13, "Permission denied")
            super().__delitem__(key)

    old = {"annotation": {}, "deleted_at": "2026-01-01T00:00:00+00:00"}
    new = {"annotation": {}, "deleted_at": "2026-01-02T00:00:00+00:00"}
    files = Stuck(stuck=old, a=old, b=old)
    bin = BoundedTrash(files, max_entries=2, max_age=None, prune_to=0.5)
    bin["c"] = new
    assert sorted(files) == ["c", "stuck"]


@pytest.mark.parametrize("prune_to", [0, -0.5, 1.5, float("nan")])
def test_a_prune_to_outside_its_range_is_refused(prune_to):
    from lacing.server.trash_bin import BoundedTrash

    with pytest.raises(ValueError, match="prune_to"):
        BoundedTrash({}, prune_to=prune_to)


def test_a_persistent_bin_refuses_other_bounds_for_its_folder(tmp_path):
    from lacing.server import trash_bin
    from lacing.server.trash_bin import persistent_trash

    trash_bin._PERSISTENT.clear()
    bin = persistent_trash(None, folder=tmp_path / "bin", max_entries=5)
    assert persistent_trash(None, folder=tmp_path / "bin") is bin
    assert persistent_trash(None, folder=tmp_path / "bin", max_entries=5) is bin
    with pytest.raises(ValueError, match="made with"):
        persistent_trash(None, folder=tmp_path / "bin", max_entries=500)


@pytest.fixture
def sqlite_client(oplog) -> TestClient:
    """A client over a SqliteStore, whose foreign keys refuse what MemoryStore takes."""
    from lacing.store import SqliteStore

    app = create_app()
    store = SqliteStore(":memory:", check_same_thread=False)
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: oplog
    return TestClient(app, raise_server_exceptions=False)


def test_a_refused_tier_is_a_422_not_a_500(sqlite_client):
    """lacing#240: a stereotype that takes no parent, or a parent the store lacks."""
    assert (
        sqlite_client.post(
            "/tiers", json={"name": "words", "stereotype": "NONE"}
        ).status_code
        == 201
    )
    for body in (
        {"name": "a", "stereotype": "NONE", "parent": "words"},
        {"name": "b", "stereotype": "SYMBOLIC_ASSOCIATION", "parent": "nowhere"},
    ):
        response = sqlite_client.post("/tiers", json=body)
        assert response.status_code == 422, (body, response.text)
        assert response.json()["detail"].startswith("tier refused:")


def test_an_annotation_on_a_tier_the_store_lacks_is_a_422(sqlite_client):
    """lacing#240: the store's foreign key refuses it; that is the client's error."""
    annotation = {
        "tier": "nowhere",
        "reference": {
            "kind": "media",
            "asset_id": "sha256:x",
            "interval": {"start": {"v": 0, "r": 1}, "end": {"v": 1, "r": 1}},
        },
        "body": {"text": "x"},
        "body_schema_uri": "annot://schema/word/v1",
    }
    response = sqlite_client.post("/annotations", json=annotation)
    assert response.status_code == 422, response.text
    assert sqlite_client.get("/annotations").json() == []


def test_every_store_refusal_is_one_typed_error():
    """lacing#240: a backend's integrity error reaches callers as StoreRefusedError
    (still a ValueError), so the server never imports a driver to map it."""
    import sqlite3

    from lacing.store import SqliteStore, StoreRefusedError
    from lacing.tier import Tier, TierStereotype

    store = SqliteStore(":memory:")
    child = Tier(
        "child", stereotype=TierStereotype.SYMBOLIC_ASSOCIATION, parent="nowhere"
    )
    with pytest.raises(StoreRefusedError) as caught:
        store.add_tier(child)
    # Still what a caller caught before: a ValueError, and SQLite's own error.
    assert isinstance(caught.value, ValueError)
    assert isinstance(caught.value, sqlite3.IntegrityError)


def test_post_tier_never_silently_replaces_another_definition(client):
    """lacing#244: a second POST of the same name with another definition is a 409;
    the same definition again stays harmless."""
    words = {"name": "words", "stereotype": "NONE"}
    assert client.post("/tiers", json=words).status_code == 201
    assert client.post("/tiers", json=words).status_code == 201
    other = {"name": "words", "stereotype": "NONE", "metadata": {"k": 1}}
    response = client.post("/tiers", json=other)
    assert response.status_code == 409, response.text
    assert client.get("/tiers/words").json()["metadata"] == {}


def test_a_tier_cannot_be_its_own_parent(client):
    """lacing#244: refused as the client's request (422), not stored."""
    body = {"name": "s", "stereotype": "INCLUDED_IN", "parent": "s"}
    response = client.post("/tiers", json=body)
    assert response.status_code == 422, response.text
    assert client.get("/tiers/s").status_code == 404


def test_a_stored_self_parent_tier_still_reads(tmp_path):
    """A row an older build wrote (s -> s) must stay readable: only writes refuse."""
    import sqlite3

    from lacing.store import SqliteStore

    path = str(tmp_path / "old.sqlite")
    store = SqliteStore(path)
    store.close()
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO tiers (name, stereotype, parent, metadata) "
        "VALUES ('s', 'INCLUDED_IN', 's', '{}')"
    )
    conn.commit()
    conn.close()
    assert [t.name for t in SqliteStore(path).tiers()] == ["s"]


@pytest.mark.parametrize("backend", ["memory", "mapping", "sqlite"])
def test_a_parent_cycle_is_refused_by_every_store(backend):
    """lacing#244: two tiers may not be each other's parent."""
    from lacing.store import SqliteStore, StoreRefusedError
    from lacing.store.mapping import MappingStore
    from lacing.store.memory import MemoryStore
    from lacing.tier import Tier, TierStereotype

    store = {
        "memory": MemoryStore,
        "mapping": lambda: MappingStore({}),
        "sqlite": lambda: SqliteStore(":memory:"),
    }[backend]()
    included = TierStereotype.INCLUDED_IN
    store.add_tier(Tier("words"))
    store.add_tier(Tier("c", stereotype=included, parent="words"))
    with pytest.raises(StoreRefusedError, match="descend from itself"):
        store.add_tier(Tier("words", stereotype=included, parent="c"))
    assert store.get_tier("words").parent is None


def test_sqlite_refusal_keeps_the_sqlite_error_attributes():
    """lacing#245: a caller still catching sqlite3.IntegrityError reads these."""
    import sqlite3

    from lacing.store import SqliteStore
    from lacing.tier import Tier, TierStereotype

    store = SqliteStore(":memory:")
    child = Tier("c", stereotype=TierStereotype.INCLUDED_IN, parent="nowhere")
    with pytest.raises(sqlite3.IntegrityError) as caught:
        store.add_tier(child)
    original = caught.value.__cause__
    # Python before 3.11 has no such attributes: then there is nothing to copy.
    for attr in ("sqlite_errorcode", "sqlite_errorname"):
        assert getattr(caught.value, attr, None) == getattr(original, attr, None)
    if hasattr(original, "sqlite_errorname"):
        assert caught.value.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY"


def test_sqlite_extend_raises_the_typed_refusal():
    """lacing#245: extend is wrapped as add is, and the batch is rolled back."""
    from uuid import uuid4

    from lacing.model import Annotation, MediaRef, Provenance
    from lacing.store import SqliteStore, StoreRefusedError
    from lacing.time import RationalTime, TimeInterval

    store = SqliteStore(":memory:")
    ann = Annotation(
        id=uuid4(),
        tier="nowhere",
        reference=MediaRef(
            asset_id="blake3:test",
            interval=TimeInterval(RationalTime(0), RationalTime(1)),
        ),
        body={"text": "x"},
        body_schema_uri="annot://schema/word/v1",
        provenance=Provenance(
            was_generated_by="user:test",
            was_attributed_to="test",
            generated_at_time=RationalTime(0),
        ),
    )
    with pytest.raises(StoreRefusedError):
        store.extend([ann])
    assert len(list(store)) == 0


# ── the trash bin on its real backend (lacing#242) ──────────────────────────


@pytest.mark.skipif(
    __import__("os").name == "nt"
    or (hasattr(__import__("os"), "geteuid") and __import__("os").geteuid() == 0),
    reason="a read-only folder does not stop root or Windows",
)
def test_a_failed_removal_on_the_real_folder_backend_is_logged_and_the_entry_kept(
    tmp_path, caplog
):
    import os
    from datetime import datetime, timedelta, timezone

    from lacing.server.trash_bin import persistent_trash
    from lacing.store.memory import MemoryStore

    bin = persistent_trash(
        MemoryStore(), folder=tmp_path / "bin", max_entries=1, prune_to=1.0
    )
    old = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    bin["old"] = {"annotation": {}, "deleted_at": old}
    os.chmod(tmp_path / "bin", 0o500)  # no file can be removed or written
    try:
        with caplog.at_level("WARNING"):
            bin._prune(keep="new", now=datetime.now(timezone.utc), keep_count=0)
    finally:
        os.chmod(tmp_path / "bin", 0o700)
    assert "old" in bin and "cannot remove trash entry" in caplog.text  # kept, and said
    # the failed delete raised on the real backend (it used to read as a missing key)
    os.chmod(tmp_path / "bin", 0o500)
    try:
        with pytest.raises(PermissionError):
            del bin.entries["old"]
    finally:
        os.chmod(tmp_path / "bin", 0o700)


def test_a_new_clock_on_each_call_is_not_a_different_bound(tmp_path):
    from datetime import datetime, timezone

    from lacing.server.trash_bin import persistent_trash
    from lacing.store.memory import MemoryStore

    folder = tmp_path / "bin"
    first = persistent_trash(
        MemoryStore(),
        folder=folder,
        max_entries=5,
        now=lambda: datetime.now(timezone.utc),
    )
    again = persistent_trash(
        MemoryStore(),
        folder=folder,
        max_entries=5,
        now=lambda: datetime.now(timezone.utc),
    )
    assert first is again
    with pytest.raises(ValueError, match="made with"):
        persistent_trash(MemoryStore(), folder=folder, max_entries=6)


def test_an_unknown_keyword_is_a_type_error_whether_or_not_the_folder_has_a_bin(
    tmp_path,
):
    from lacing.server.trash_bin import persistent_trash
    from lacing.store.memory import MemoryStore

    with pytest.raises(TypeError, match="bogus"):
        persistent_trash(MemoryStore(), folder=tmp_path / "bin", bogus=1)
    assert not (tmp_path / "bin").exists()  # refused before anything is made
    persistent_trash(MemoryStore(), folder=tmp_path / "bin")
    with pytest.raises(TypeError, match="bogus"):
        persistent_trash(MemoryStore(), folder=tmp_path / "bin", bogus=1)


def test_a_corrupt_trash_entry_can_be_purged_and_not_restored(oplog, tmp_path):
    from fastapi import Depends

    from lacing.server.deps import get_trash
    from lacing.server.trash_bin import persistent_trash
    from lacing.store.sqlite import SqliteStore

    path = str(tmp_path / "c.annot")
    with SqliteStore(path) as setup:
        setup.add_tier(Tier(_annotation_payload()["tier"]))
    store = SqliteStore(path, check_same_thread=False)
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: oplog
    app.dependency_overrides[get_trash] = lambda s=Depends(get_store): persistent_trash(
        s
    )
    client = TestClient(app)
    try:
        ann_id = client.post("/annotations", json=_annotation_payload()).json()["id"]
        assert client.delete(f"/annotations/{ann_id}").status_code == 204
        [entry_file] = list((tmp_path / "c.annot.trash").glob("*.json"))
        entry_file.write_text("{")  # corrupt
        assert client.post(f"/trash/{ann_id}/restore").status_code == 422
        assert client.delete(f"/trash/{ann_id}").status_code == 204
        assert not entry_file.exists()
        assert client.delete(f"/trash/{ann_id}").status_code == 404
    finally:
        store.close()


def test_listing_logs_what_it_cannot_read(caplog):
    from lacing.server.trash_bin import readable_entries

    class _Broken(dict):
        def __iter__(self):
            raise PermissionError("no listing")

    with caplog.at_level("WARNING"):
        assert list(readable_entries(_Broken())) == []
        assert list(readable_entries({"k": "not a dict"})) == []
    assert "cannot list the trash" in caplog.text and "not an entry" in caplog.text
