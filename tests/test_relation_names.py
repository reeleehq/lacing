"""One table of relation names: the REST list, the MCP tool, the operation and the
CLI accept the names in it, find what the relation says, and refuse every other name."""

from __future__ import annotations

import asyncio
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from lacing import cli
from lacing.allen import RELATION_NAMES, AllenRelation, intersects
from lacing.allen import PREDICATE_BY_RELATION
from lacing.model import Annotation, MediaRef, Provenance
from lacing.server import create_app, mcp
from lacing.server.deps import get_oplog, get_store
from lacing.oplog import InMemoryOpLog
from lacing.server.operations import query_annotations
from lacing.store import MappingStore, MemoryStore, SqliteStore
from lacing.store.base import related
from lacing.tier import Tier
from lacing.time import RationalTime, TimeInterval

RATE = 1000
WINDOW = (10, 20)

#: One interval per relation to WINDOW, and two points, all in seconds.
SPANS = {
    "before": (1, 2),
    "after": (30, 31),
    "meets": (5, 10),
    "met_by": (20, 25),
    "overlaps": (5, 15),
    "overlapped_by": (15, 25),
    "starts": (10, 15),
    "started_by": (10, 25),
    "during": (12, 18),
    "contains": (5, 25),
    "finishes": (15, 20),
    "finished_by": (5, 20),
    "equals": (10, 20),
    "point inside": (14, 14),
    "point far off": (40, 40),
}

NOT_RELATIONS = ["bogus", "", "BEFORE", "<", "relate", "all", "by_tier", "__len__"]


def _interval(start, end) -> TimeInterval:
    return TimeInterval(
        RationalTime(start * RATE, RATE), RationalTime(end * RATE, RATE)
    )


def _expected(relation: str) -> set[str]:
    holds = (
        intersects
        if relation == "intersects"
        else PREDICATE_BY_RELATION[AllenRelation[relation.upper()]]
    )
    return {n for n, s in SPANS.items() if holds(_interval(*s), _interval(*WINDOW))}


def _labels(annotations) -> set[str]:
    return {
        (a if isinstance(a, dict) else a.model_dump())["body"]["text"]
        for a in annotations
    }


def _fill(store):
    store.add_tier(Tier("words"))
    for label, span in SPANS.items():
        store.add(
            Annotation(
                id=uuid4(),
                tier="words",
                reference=MediaRef(asset_id="a", interval=_interval(*span)),
                body={"text": label},
                body_schema_uri="annot://schema/word/v1",
                provenance=Provenance(
                    was_generated_by="test:x",
                    was_attributed_to="test",
                    generated_at_time=RationalTime(0, 1),
                    activity="create",
                ),
            )
        )
    return store


@pytest.fixture(params=["memory", "mapping", "sqlite"])
def store(request):
    if request.param != "sqlite":
        yield _fill(MemoryStore() if request.param == "memory" else MappingStore({}))
        return
    with SqliteStore(":memory:", check_same_thread=False) as sqlite:
        yield _fill(sqlite)


@pytest.fixture
def client(store):
    app = create_app()
    oplog = InMemoryOpLog()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_oplog] = lambda: oplog
    return TestClient(app)


def _params(relation):
    return {"start": WINDOW[0], "end": WINDOW[1], "rate": RATE, "relation": relation}


def test_the_table_is_intersects_and_allens_thirteen():
    assert set(RELATION_NAMES) == {"intersects"} | {
        r.name.lower() for r in AllenRelation
    }
    assert len(RELATION_NAMES) == 14


@pytest.mark.parametrize("relation", RELATION_NAMES)
def test_every_name_finds_what_it_says(relation, store, client):
    expected = _expected(relation)
    assert expected  # the spans cover every relation
    assert _labels(related(store, _interval(*WINDOW), relation)) == expected
    assert (
        _labels(
            query_annotations(
                store,
                start_seconds=WINDOW[0],
                end_seconds=WINDOW[1],
                relation=relation,
                rate=RATE,
            )
        )
        == expected
    )
    response = client.get("/annotations", params=_params(relation))
    assert response.status_code == 200
    assert _labels(response.json()) == expected


@pytest.mark.parametrize("name", NOT_RELATIONS)
def test_any_other_name_is_refused(name, store, client):
    window = _interval(*WINDOW)
    with pytest.raises(ValueError, match="unknown relation"):
        related(store, window, name)
    with pytest.raises(ValueError, match="unknown relation"):
        query_annotations(store, start_seconds=10, end_seconds=20, relation=name)
    response = client.get("/annotations", params=_params(name))
    assert response.status_code == 400
    assert "met_by" in response.json()["detail"]  # it lists the names
    assert _labels(store.all()) == set(SPANS)


def test_only_the_table_is_looked_up(store, client):
    """No other name a store answers to is a relation."""
    ids = {a.id for a in store.all()}
    for name in sorted(set(dir(store)) - set(RELATION_NAMES)):
        for span in SPANS.values():
            with pytest.raises(ValueError, match="unknown relation"):
                related(store, _interval(*span), name)
        assert client.get("/annotations", params=_params(name)).status_code == 400
        assert {a.id for a in store.all()} == ids


def test_the_mcp_tool_uses_the_table():
    try:
        mcp._require_mcp()
    except ImportError as exc:
        pytest.skip(str(exc))
    store = _fill(MemoryStore())
    server = mcp.build_mcp_server(store, InMemoryOpLog())

    def query(relation):
        arguments = {
            "start_seconds": WINDOW[0],
            "end_seconds": WINDOW[1],
            "relation": relation,
        }
        return asyncio.run(server.call_tool("query_annotations", arguments))

    for relation in RELATION_NAMES:
        found = str(query(relation))
        for label in SPANS:
            assert (f"'text': '{label}'" in found) == (label in _expected(relation))
    with pytest.raises(Exception, match="unknown relation"):
        query("bogus")
    assert len(list(store.all())) == len(SPANS)


def test_the_mcp_text_names_the_table():
    for name in RELATION_NAMES:
        assert name in mcp._DEFAULT_INSTRUCTIONS


@pytest.fixture
def annot_path(tmp_path):
    path = tmp_path / "x.annot"
    with SqliteStore(path) as sqlite:
        _fill(sqlite)
    return path


@pytest.mark.parametrize("relation", RELATION_NAMES)
def test_cli_every_name(relation, annot_path, capsys):
    cli.query(str(annot_path), start=10.0, end=20.0, relation=relation, rate=RATE)
    lines = capsys.readouterr().out.strip().splitlines()
    assert {json.loads(line)["body"]["text"] for line in lines} == _expected(relation)
    assert relation in cli.query.__doc__


@pytest.mark.parametrize("name", NOT_RELATIONS)
def test_cli_any_other_name(name, annot_path):
    with pytest.raises(SystemExit, match="unknown relation"):
        cli.query(str(annot_path), start=10.0, end=20.0, relation=name, rate=RATE)


@pytest.mark.parametrize("key", ["schema_version", "created_at", "rate"])
def test_keys_the_store_writes_are_not_settable(key, tmp_path):
    path = tmp_path / "x.annot"
    with SqliteStore(path, check_same_thread=False) as sqlite:
        app = create_app()
        app.dependency_overrides[get_store] = lambda: sqlite
        client = TestClient(app)
        before = sqlite.get_meta(key)
        assert client.put(f"/meta/{key}", json={"value": "7"}).status_code == 403
        assert sqlite.get_meta(key) == before
        assert client.put("/meta/project", json={"value": "demo"}).status_code == 200
        spaced = client.put("/meta/caf%C3%A9%C2%A0x", json={"value": "7"})
        assert spaced.status_code == 200
        for other in ("other%3Aproject", "project%00"):
            assert client.put(f"/meta/{other}", json={"value": "7"}).status_code == 422
    with SqliteStore(path) as again:
        assert again.get_meta("project") == "demo"
