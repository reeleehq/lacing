"""The one store bump (lacing#113): ``parameters_digest`` (#111),
``was_derived_from_roles`` (#112) and ``made_at_time`` (#105) on ``Provenance``,
round-tripped through every store, and SQLite v2 -> v3 migration."""

from __future__ import annotations

import sqlite3
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lacing.digest import annotation_value_digest, parameters_digest
from lacing.model import Annotation, MediaRef, Provenance
from lacing.store import MemoryStore, SchemaMismatchError, SqliteStore
from lacing.store.migrations import migrate_annot_file
from lacing.tier import Tier
from lacing.time import RationalTime, TimeInterval

ASSET = "a" * 64


def _prov(**extra) -> Provenance:
    return Provenance(
        was_generated_by="user:test",
        was_attributed_to="test",
        generated_at_time=RationalTime(5, 1000),
        **extra,
    )


def _ann(prov: Provenance, start: int = 0) -> Annotation:
    return Annotation(
        id=uuid4(),
        tier="words",
        reference=MediaRef(
            asset_id="blake3:t",
            interval=TimeInterval(RationalTime(start), RationalTime(start + 10)),
        ),
        body={"text": "x"},
        body_schema_uri="annot://schema/word/v1",
        provenance=prov,
    )


def _full_prov() -> Provenance:
    return _prov(
        parameters_digest=parameters_digest({"seed": 1}),
        was_derived_from=[ASSET],
        was_derived_from_roles={ASSET: "reference-image"},
        made_at_time=RationalTime(3, 1000),
    )


def test_new_fields_default_to_none():
    p = _prov()
    assert (p.parameters_digest, p.was_derived_from_roles, p.made_at_time) == (
        None,
        None,
        None,
    )


def test_roles_must_name_derived_refs():
    with pytest.raises(ValidationError, match="was_derived_from_roles"):
        _prov(was_derived_from_roles={ASSET: "ref"})


def test_parameters_digest_must_be_64_hex():
    with pytest.raises(ValidationError):
        _prov(parameters_digest="nope")


def test_parameters_digest_is_order_independent_and_domain_separated():
    assert parameters_digest({"a": 1, "b": 2}) == parameters_digest({"b": 2, "a": 1})
    assert parameters_digest({"a": 1}) != parameters_digest({"a": 2})
    with pytest.raises(TypeError):
        parameters_digest([1])  # type: ignore[arg-type]


def test_new_fields_stay_out_of_the_value_digest():
    plain, full = _ann(_prov()), _ann(_full_prov())
    full = full.model_copy(update={"id": plain.id})
    assert annotation_value_digest(plain) == annotation_value_digest(full)


def test_memory_find_by_parameters_digest():
    store = MemoryStore()
    hit, miss = _ann(_full_prov()), _ann(_prov(), start=50)
    store.extend([hit, miss])
    assert list(store.find_by_parameters_digest(parameters_digest({"seed": 1}))) == [hit]
    assert list(store.find_by_parameters_digest("0" * 64)) == []


def test_sqlite_round_trip_and_find(tmp_path):
    path = tmp_path / "a.annot"
    hit, miss = _ann(_full_prov()), _ann(_prov(), start=50)
    with SqliteStore(path) as store:
        store.add_tier(Tier("words"))
        store.extend([hit, miss])
    with SqliteStore(path) as store:
        assert store.schema_version == 3
        got = {a.id: a for a in store.all()}
        assert got[hit.id] == hit
        assert got[miss.id].provenance.made_at_time is None
        found = list(store.find_by_parameters_digest(parameters_digest({"seed": 1})))
        assert found == [hit]


def _make_v2_file(path, anns):
    """A genuine v2 file: current layout minus the v3 columns, stamped 2."""
    with SqliteStore(path) as store:
        store.add_tier(Tier("words"))
        store.extend(anns)
    with sqlite3.connect(path) as conn:
        conn.execute("DROP INDEX idx_ann_parameters_digest")
        for col in (
            "prov_parameters_digest",
            "prov_was_derived_from_roles",
            "prov_made_at_value",
            "prov_made_at_rate",
        ):
            conn.execute(f"ALTER TABLE annotations DROP COLUMN {col}")
        conn.execute("UPDATE meta SET value = '2' WHERE key = 'schema_version'")


def test_sqlite_v2_file_refused_then_migrates_and_accepts_new_fields(tmp_path):
    path = tmp_path / "old.annot"
    old = [_ann(_prov())]
    _make_v2_file(path, old)

    with pytest.raises(SchemaMismatchError):
        SqliteStore(path)

    with SqliteStore(path, migrate=True) as store:
        assert store.schema_version == 3
        assert list(store.all()) == old
        new = _ann(_full_prov(), start=50)
        store.add(new)
        assert list(store.find_by_parameters_digest(parameters_digest({"seed": 1}))) == [
            new
        ]


def test_migrate_annot_file_v2_to_v3(tmp_path):
    path = tmp_path / "old.annot"
    _make_v2_file(path, [_ann(_prov())])
    assert migrate_annot_file(path) == (2, 3)
    assert migrate_annot_file(path) == (3, 3)


def test_migrated_v2_table_matches_a_fresh_one(tmp_path):
    fresh, old = tmp_path / "fresh.annot", tmp_path / "old.annot"
    with SqliteStore(fresh):
        pass
    _make_v2_file(old, [])
    migrate_annot_file(old)

    def columns(path):
        with sqlite3.connect(path) as conn:
            return {r[1] for r in conn.execute("PRAGMA table_info(annotations)")}

    assert columns(old) == columns(fresh)


def test_roles_keys_match_refs_case_insensitively():
    ref = uuid4()
    p = _prov(was_derived_from=[ref], was_derived_from_roles={str(ref).upper(): "beat"})
    assert p.was_derived_from_roles == {str(ref).upper(): "beat"}
