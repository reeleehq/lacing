"""Tests for ``PostgresStore``.

Uses ``pytest-postgresql`` to spawn a sandbox Postgres for the test
session. Skipped if Postgres binary or pytest-postgresql isn't installed.

The fixture cycle:

- ``postgresql_proc`` (session-scoped) starts a single Postgres process.
- ``postgresql`` (function-scoped) creates a fresh database per test.
- ``postgres_store`` (function-scoped) wraps the test database in a
  ``PostgresStore`` and ensures it's closed at teardown.
"""

from __future__ import annotations

import shutil
from uuid import uuid4

import threading

import pytest

# Skip the entire module if either dep is missing.
pytest.importorskip("pytest_postgresql")
pytest.importorskip("psycopg")
if not any(shutil.which(name) for name in ("pg_ctl", "postgres")):
    pytest.skip("Postgres binary not on PATH", allow_module_level=True)


from lacing.allen import RELATION_NAMES, AllenRelation  # noqa: E402
from lacing.model import Annotation, AnnotationRef, MediaRef, Provenance  # noqa: E402
from lacing.store import (  # noqa: E402
    MemoryStore,
    PgSchemaMismatchError,
    PostgresStore,
    RateMismatchError,
    TierOverlapError,
)
from lacing.store.base import related  # noqa: E402
from lacing.store.postgres import SCHEMA_VERSION, from_memory  # noqa: E402
from lacing.tier import Tier, TierStereotype  # noqa: E402
from lacing.time import RationalTime, TimeInterval  # noqa: E402


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


def _ti(s: int, e: int) -> TimeInterval:
    return TimeInterval(RationalTime(s), RationalTime(e))


def _ann(
    interval: TimeInterval,
    *,
    tier: str = "words",
    text: str = "x",
    confidence: float | None = None,
) -> Annotation:
    return Annotation(
        id=uuid4(),
        tier=tier,
        reference=MediaRef(asset_id="blake3:test", interval=interval),
        body={"text": text},
        body_schema_uri="annot://schema/word/v1",
        provenance=Provenance(
            was_generated_by="user:test",
            was_attributed_to="test",
            generated_at_time=RationalTime(0),
        ),
        confidence=confidence,
    )


@pytest.fixture
def postgres_store(postgresql):
    """Wrap the per-test ``postgresql`` connection in a ``PostgresStore``.

    ``postgresql`` is a fixture from ``pytest-postgresql`` that yields a
    psycopg connection to a fresh database. We pull its connection params
    and hand them to ``PostgresStore``.
    """
    info = postgresql.info
    conn_kwargs = {
        "host": info.host,
        "port": info.port,
        "user": info.user,
        "password": info.password or "",
        "dbname": info.dbname,
    }
    store = PostgresStore(conn_kwargs, rate=24000)
    # Pre-load common tiers to keep tests focused on store behavior, not setup.
    for name in ("words", "phonemes", "tones", "speakers", "comments", "other"):
        store.add_tier(Tier(name))
    yield store
    store.close()


# ---------------------------------------------------------------------------
# schema + meta
# ---------------------------------------------------------------------------


class TestSchema:
    def test_initial_schema_version(self, postgres_store):
        assert postgres_store.schema_version == SCHEMA_VERSION
        assert postgres_store.get_meta("schema_version") == str(SCHEMA_VERSION)

    def test_rate_persisted(self, postgres_store):
        assert postgres_store.rate == 24000
        assert postgres_store.get_meta("rate") == "24000"

    def test_set_meta(self, postgres_store):
        postgres_store.set_meta("project", "demo")
        assert postgres_store.get_meta("project") == "demo"

    def test_rate_mismatch_on_reopen(self, postgresql):
        info = postgresql.info
        conn_kwargs = {
            "host": info.host,
            "port": info.port,
            "user": info.user,
            "password": info.password or "",
            "dbname": info.dbname,
        }
        s = PostgresStore(conn_kwargs, rate=24000)
        s.close()
        with pytest.raises(PgSchemaMismatchError):
            PostgresStore(conn_kwargs, rate=48000)


# ---------------------------------------------------------------------------
# mapping interface
# ---------------------------------------------------------------------------


class TestMapping:
    def test_empty(self, postgres_store):
        assert len(postgres_store) == 0
        assert list(postgres_store) == []

    def test_add_and_count(self, postgres_store):
        postgres_store.add(_ann(_ti(0, 10)))
        assert len(postgres_store) == 1
        assert _ti(0, 10) in postgres_store

    def test_two_at_same_interval(self, postgres_store):
        iv = _ti(0, 10)
        postgres_store.add(_ann(iv, tier="words"))
        postgres_store.add(_ann(iv, tier="phonemes"))
        assert len(postgres_store) == 1  # one key
        assert len(postgres_store[iv]) == 2

    def test_setitem_replaces(self, postgres_store):
        iv = _ti(0, 10)
        postgres_store.add(_ann(iv))
        postgres_store[iv] = [_ann(iv, tier="phonemes")]
        assert len(postgres_store[iv]) == 1
        assert postgres_store[iv][0].tier == "phonemes"

    def test_setitem_empty_drops_key(self, postgres_store):
        iv = _ti(0, 10)
        postgres_store.add(_ann(iv))
        postgres_store[iv] = []
        assert len(postgres_store) == 0

    def test_delitem(self, postgres_store):
        iv = _ti(0, 10)
        postgres_store.add(_ann(iv))
        del postgres_store[iv]
        assert len(postgres_store) == 0

    def test_delitem_missing_raises(self, postgres_store):
        with pytest.raises(KeyError):
            del postgres_store[_ti(0, 1)]

    def test_getitem_missing_raises(self, postgres_store):
        with pytest.raises(KeyError):
            postgres_store[_ti(0, 1)]

    def test_remove_by_id(self, postgres_store):
        a = _ann(_ti(0, 10))
        postgres_store.add(a)
        removed = postgres_store.remove(a.id)
        assert removed is not None and removed.id == a.id
        assert len(postgres_store) == 0

    def test_remove_missing_returns_none(self, postgres_store):
        assert postgres_store.remove(uuid4()) is None


# ---------------------------------------------------------------------------
# Allen relations
# ---------------------------------------------------------------------------


class TestAllen:
    def _populate(self, store):
        store.add(_ann(_ti(0, 10)))  # before query [30, 40)
        store.add(_ann(_ti(15, 25)))  # overlaps query
        store.add(_ann(_ti(30, 40)))  # equals query
        store.add(_ann(_ti(33, 37)))  # during query
        store.add(_ann(_ti(50, 60)))  # after query

    def test_intersects(self, postgres_store):
        self._populate(postgres_store)
        results = list(postgres_store.intersects(_ti(30, 40)))
        assert len(results) == 2

    def test_during(self, postgres_store):
        self._populate(postgres_store)
        results = list(postgres_store.during(_ti(30, 40)))
        assert len(results) == 1
        assert results[0].interval == _ti(33, 37)

    def test_contains(self, postgres_store):
        self._populate(postgres_store)
        results = list(postgres_store.contains(_ti(33, 37)))
        assert len(results) == 1

    def test_equals(self, postgres_store):
        self._populate(postgres_store)
        results = list(postgres_store.equals(_ti(30, 40)))
        assert len(results) == 1

    def test_overlaps_strict(self, postgres_store):
        self._populate(postgres_store)
        results = list(postgres_store.overlaps(_ti(20, 35)))
        assert any(r.interval == _ti(15, 25) for r in results)

    def test_meets(self, postgres_store):
        postgres_store.add(_ann(_ti(0, 10)))
        results = list(postgres_store.meets(_ti(10, 20)))
        assert len(results) == 1

    def test_intersects_does_not_match_meets(self, postgres_store):
        postgres_store.add(_ann(_ti(0, 10)))
        # `&&` on int8range with default '[)' bounds doesn't include
        # boundary-touching ranges — same semantics as lacing's half-open.
        assert list(postgres_store.intersects(_ti(10, 20))) == []

    def test_relate_multi(self, postgres_store):
        self._populate(postgres_store)
        results = list(
            postgres_store.relate(
                _ti(30, 40), {AllenRelation.DURING, AllenRelation.EQUALS}
            )
        )
        assert len(results) == 2


# ---------------------------------------------------------------------------
# rate handling
# ---------------------------------------------------------------------------


class TestRate:
    def test_normalizes_to_project_rate(self, postgres_store):
        # Insert at rate=48000; project rate is 24000.
        # value=48000 at rate 48000 == 24000 at rate 24000 == 1 second.
        a = _ann(
            TimeInterval(
                RationalTime(0, 48000),
                RationalTime(48000, 48000),
            ),
            tier="words",
        )
        postgres_store.add(a)
        loaded = next(postgres_store.all())
        # span gets stored at project rate
        assert loaded.interval.start.rate == 24000
        assert loaded.interval.end.rate == 24000
        assert loaded.interval.start.value == 0
        assert loaded.interval.end.value == 24000

    def test_rejects_lossy_rate(self, postgres_store):
        # rate=7 cannot be re-quantized to 24000 exactly for value=1.
        a = _ann(
            TimeInterval(
                RationalTime(0, 7),
                RationalTime(1, 7),
            ),
            tier="words",
        )
        with pytest.raises(RateMismatchError):
            postgres_store.add(a)


# ---------------------------------------------------------------------------
# tier registry
# ---------------------------------------------------------------------------


class TestTiers:
    def test_get_added(self, postgres_store):
        postgres_store.add_tier(Tier("custom"))
        t = postgres_store.get_tier("custom")
        assert t is not None
        assert t.name == "custom"

    def test_get_missing(self, postgres_store):
        assert postgres_store.get_tier("nope") is None

    def test_with_stereotype_and_parent(self, postgres_store):
        postgres_store.add_tier(
            Tier(
                "phon-sub",
                stereotype=TierStereotype.TIME_SUBDIVISION,
                parent="words",
            )
        )
        t = postgres_store.get_tier("phon-sub")
        assert t.stereotype == TierStereotype.TIME_SUBDIVISION
        assert t.parent == "words"

    def test_metadata_round_trip(self, postgres_store):
        postgres_store.add_tier(Tier("x", metadata={"language": "fr", "bpm": 120}))
        t = postgres_store.get_tier("x")
        assert t.metadata == {"language": "fr", "bpm": 120}

    def test_iter(self, postgres_store):
        names = {t.name for t in postgres_store.tiers()}
        # The fixture pre-loaded six.
        assert {"words", "phonemes", "tones", "speakers", "comments", "other"} <= names


# ---------------------------------------------------------------------------
# tier filters
# ---------------------------------------------------------------------------


class TestTierFilter:
    def test_by_tier(self, postgres_store):
        postgres_store.add(_ann(_ti(0, 10), tier="words"))
        postgres_store.add(_ann(_ti(0, 10), tier="phonemes"))
        postgres_store.add(_ann(_ti(20, 30), tier="words"))
        assert len(list(postgres_store.by_tier("words"))) == 2

    def test_at_tier(self, postgres_store):
        postgres_store.add(_ann(_ti(0, 10), tier="words"))
        postgres_store.add(_ann(_ti(0, 10), tier="phonemes"))
        postgres_store.add(_ann(_ti(20, 30), tier="words"))
        results = list(postgres_store.at_tier("words", _ti(0, 10)))
        assert len(results) == 1


# ---------------------------------------------------------------------------
# foreign key + check constraints
# ---------------------------------------------------------------------------


class TestConstraints:
    def test_unknown_tier_rejected(self, postgres_store):
        # psycopg's ForeignKeyViolation reaches callers as StoreRefusedError (lacing#240).
        from lacing.store import StoreRefusedError

        with pytest.raises(StoreRefusedError):
            postgres_store.add(_ann(_ti(0, 10), tier="bogus_tier"))


# ---------------------------------------------------------------------------
# the killer feature — per-tier EXCLUDE constraint
# ---------------------------------------------------------------------------


class TestExcludeConstraint:
    def test_no_overlap_enforced_when_enabled(self, postgres_store):
        # Re-add 'words' with the constraint on.
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        assert postgres_store.is_no_overlap_enforced("words")

        postgres_store.add(_ann(_ti(0, 100), tier="words"))
        # Overlapping insert in the same tier must fail.
        with pytest.raises(TierOverlapError):
            postgres_store.add(_ann(_ti(50, 150), tier="words"))

    def test_no_overlap_does_not_apply_across_tiers(self, postgres_store):
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        postgres_store.add_tier(Tier("phonemes"), enforce_no_overlap=True)
        postgres_store.add(_ann(_ti(0, 100), tier="words"))
        # Same span, different tier — should be fine.
        postgres_store.add(_ann(_ti(0, 100), tier="phonemes"))
        assert len(list(postgres_store.all())) == 2

    def test_meeting_intervals_allowed(self, postgres_store):
        # `&&` on '[)' ranges does NOT match touching boundaries, so meets
        # is allowed even with EXCLUDE on.
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        postgres_store.add(_ann(_ti(0, 100), tier="words"))
        postgres_store.add(_ann(_ti(100, 200), tier="words"))
        assert len(list(postgres_store.all())) == 2

    def test_can_disable_after_enabling(self, postgres_store):
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        postgres_store.add(_ann(_ti(0, 100), tier="words"))
        # Disabling — now overlap should be permitted.
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=False)
        assert not postgres_store.is_no_overlap_enforced("words")
        postgres_store.add(_ann(_ti(50, 150), tier="words"))
        assert len(list(postgres_store.all())) == 2


# ---------------------------------------------------------------------------
# bulk + transactions
# ---------------------------------------------------------------------------


class TestBulk:
    def test_extend_inside_transaction(self, postgres_store):
        postgres_store.extend([_ann(_ti(0, 10)), _ann(_ti(20, 30))])
        assert len(postgres_store) == 2

    def test_extend_rolls_back_on_failure(self, postgres_store):
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        good = [_ann(_ti(0, 10), tier="words"), _ann(_ti(20, 30), tier="words")]
        bad = [_ann(_ti(25, 35), tier="words")]  # overlaps the second 'good'
        with pytest.raises(Exception):
            postgres_store.extend(good + bad)
        # Whole batch rolled back.
        assert len(postgres_store) == 0


# ---------------------------------------------------------------------------
# annotation references
# ---------------------------------------------------------------------------


class TestReferences:
    def test_annotation_ref_with_interval(self, postgres_store):
        target = uuid4()
        a = Annotation(
            id=uuid4(),
            tier="comments",
            reference=AnnotationRef(target_id=target, interval=_ti(0, 10)),
            body={"text": "comment"},
            body_schema_uri="annot://schema/comment/v1",
            provenance=Provenance(
                was_generated_by="user:test",
                was_attributed_to="test",
                generated_at_time=RationalTime(0),
            ),
        )
        postgres_store.add(a)
        rt = next(postgres_store.all())
        assert isinstance(rt.reference, AnnotationRef)
        assert rt.reference.target_id == target
        assert rt.reference.interval == _ti(0, 10)

    def test_annotation_ref_without_interval_is_timeless(self, postgres_store):
        a = Annotation(
            id=uuid4(),
            tier="comments",
            reference=AnnotationRef(target_id=uuid4()),
            body={"text": "doc-level"},
            body_schema_uri="annot://schema/comment/v1",
            provenance=Provenance(
                was_generated_by="user:test",
                was_attributed_to="test",
                generated_at_time=RationalTime(0),
            ),
        )
        postgres_store.add(a)
        # Visible via .all(), not via interval queries / __len__.
        assert len(list(postgres_store.all())) == 1
        assert len(postgres_store) == 0
        assert list(postgres_store.intersects(_ti(0, 1000))) == []

    def test_confidence_round_trip(self, postgres_store):
        a = _ann(_ti(0, 10))
        a = a.model_copy(update={"confidence": 0.7})
        postgres_store.add(a)
        loaded = next(postgres_store.all())
        assert loaded.confidence == pytest.approx(0.7)


# ---------------------------------------------------------------------------
# from_memory
# ---------------------------------------------------------------------------


class TestFromMemory:
    def test_replicate(self, postgresql):
        info = postgresql.info
        conn_kwargs = {
            "host": info.host,
            "port": info.port,
            "user": info.user,
            "password": info.password or "",
            "dbname": info.dbname,
        }
        mem = MemoryStore()
        mem.add_tier(Tier("words"))
        mem.add_tier(
            Tier("phonemes", stereotype=TierStereotype.TIME_SUBDIVISION, parent="words")
        )
        mem.add(_ann(_ti(0, 10), tier="words"))
        mem.add(_ann(_ti(0, 5), tier="phonemes"))
        mem.add(_ann(_ti(5, 10), tier="phonemes"))

        pg = from_memory(mem, conn_kwargs, rate=24000)
        try:
            assert len(list(pg.all())) == 3
            phon = pg.get_tier("phonemes")
            assert phon.stereotype == TierStereotype.TIME_SUBDIVISION
        finally:
            pg.close()


# ---------------------------------------------------------------------------
# multi-tenancy — tenant columns on shared tables (Phase 4, reelee#177)
# ---------------------------------------------------------------------------


def _conn_kwargs(postgresql) -> dict:
    info = postgresql.info
    return {
        "host": info.host,
        "port": info.port,
        "user": info.user,
        "password": info.password or "",
        "dbname": info.dbname,
    }


class TestMultiTenant:
    def test_two_projects_in_one_db_are_isolated(self, postgresql):
        """The headline guarantee: distinct project_ids share a DB but never
        see each other's annotations or tiers."""
        ck = _conn_kwargs(postgresql)
        a = PostgresStore(ck, rate=24000, project_id="proj-a")
        b = PostgresStore(ck, rate=24000, project_id="proj-b")
        try:
            a.add_tier(Tier("words"))
            b.add_tier(Tier("words"))
            a.add(_ann(_ti(0, 10), tier="words", text="from-a"))
            b.add(_ann(_ti(0, 10), tier="words", text="from-b"))
            b.add(_ann(_ti(20, 30), tier="words", text="from-b-2"))

            a_anns = list(a.all())
            b_anns = list(b.all())
            assert len(a_anns) == 1
            assert len(b_anns) == 2
            assert a_anns[0].body["text"] == "from-a"
            assert {x.body["text"] for x in b_anns} == {"from-b", "from-b-2"}

            # Interval queries are scoped too.
            assert len(list(a.intersects(_ti(0, 40)))) == 1
            assert len(list(b.intersects(_ti(0, 40)))) == 2

            # __len__ (distinct interval keys) is per-tenant.
            assert len(a) == 1
            assert len(b) == 2
        finally:
            a.close()
            b.close()

    def test_default_owner_and_project(self, postgresql):
        from lacing.store.postgres import DEFAULT_OWNER_ID, DEFAULT_PROJECT_ID

        s = PostgresStore(_conn_kwargs(postgresql), rate=24000)
        try:
            assert s.owner_id == DEFAULT_OWNER_ID
            assert s.project_id == DEFAULT_PROJECT_ID
        finally:
            s.close()

    def test_per_project_rate(self, postgresql):
        """Each (owner, project) carries its own rate; another project in the
        same DB can use a different one."""
        ck = _conn_kwargs(postgresql)
        a = PostgresStore(ck, rate=24000, project_id="proj-a")
        b = PostgresStore(ck, rate=48000, project_id="proj-b")
        try:
            assert a.rate == 24000
            assert b.rate == 48000
            assert a.get_meta("rate") == "24000"
            assert b.get_meta("rate") == "48000"
        finally:
            a.close()
            b.close()

    def test_per_project_rate_mismatch_raises(self, postgresql):
        ck = _conn_kwargs(postgresql)
        s = PostgresStore(ck, rate=24000, project_id="proj-a")
        s.close()
        with pytest.raises(PgSchemaMismatchError):
            PostgresStore(ck, rate=48000, project_id="proj-a")

    def test_owner_scoping(self, postgresql):
        """owner_id scopes alongside project_id (forward seam for #174)."""
        ck = _conn_kwargs(postgresql)
        a = PostgresStore(ck, rate=24000, owner_id="alice", project_id="p")
        b = PostgresStore(ck, rate=24000, owner_id="bob", project_id="p")
        try:
            a.add_tier(Tier("words"))
            b.add_tier(Tier("words"))
            a.add(_ann(_ti(0, 10), tier="words"))
            assert len(list(a.all())) == 1
            assert len(list(b.all())) == 0  # same project_id, different owner
        finally:
            a.close()
            b.close()

    def test_meta_is_tenant_scoped(self, postgresql):
        ck = _conn_kwargs(postgresql)
        a = PostgresStore(ck, rate=24000, project_id="proj-a")
        b = PostgresStore(ck, rate=24000, project_id="proj-b")
        try:
            a.set_meta("title", "Project A")
            b.set_meta("title", "Project B")
            assert a.get_meta("title") == "Project A"
            assert b.get_meta("title") == "Project B"
        finally:
            a.close()
            b.close()

    def test_no_overlap_constraint_is_per_project(self, postgresql):
        """One project's per-tier EXCLUDE rule must not block another's
        identical-span insert. proj-a enforces no-overlap on 'words'; proj-b
        does not — so the span that proj-a rejects is accepted by proj-b."""
        ck = _conn_kwargs(postgresql)
        a = PostgresStore(ck, rate=24000, project_id="proj-a")
        b = PostgresStore(ck, rate=24000, project_id="proj-b")
        try:
            a.add_tier(Tier("words"), enforce_no_overlap=True)
            b.add_tier(Tier("words"))  # no constraint in proj-b
            a.add(_ann(_ti(0, 100), tier="words"))
            # Overlap in proj-a is forbidden by its per-tenant EXCLUDE...
            with pytest.raises(TierOverlapError):
                a.add(_ann(_ti(50, 150), tier="words"))
            # ...but proj-b can freely add overlapping spans of the same tier.
            b.add(_ann(_ti(0, 100), tier="words"))
            b.add(_ann(_ti(50, 150), tier="words"))
            assert len(list(b.all())) == 2
        finally:
            a.close()
            b.close()

    def test_remove_is_tenant_scoped(self, postgresql):
        ck = _conn_kwargs(postgresql)
        a = PostgresStore(ck, rate=24000, project_id="proj-a")
        b = PostgresStore(ck, rate=24000, project_id="proj-b")
        try:
            a.add_tier(Tier("words"))
            b.add_tier(Tier("words"))
            ann = _ann(_ti(0, 10), tier="words")
            a.add(ann)
            # b cannot remove a's annotation by id.
            assert b.remove(ann.id) is None
            assert len(list(a.all())) == 1
            # a can.
            assert a.remove(ann.id) is not None
        finally:
            a.close()
            b.close()


# ---------------------------------------------------------------------------
# connection pooling
# ---------------------------------------------------------------------------


class TestPooling:
    def test_refused_opens_return_their_pooled_connection(self, postgresql):
        """lacing#91: a refused open hands its connection back, so repeated
        refusals cannot drain the pool."""
        pytest.importorskip("psycopg_pool")
        from lacing.store.postgres import close_all_pools, get_pool
        import psycopg

        # A conninfo of its own, so the small pool below is the one used,
        # not one an earlier test registered for the same database.
        conninfo = psycopg.conninfo.make_conninfo(
            **_conn_kwargs(postgresql), application_name=f"lacing-91-{uuid4()}"
        )
        pool_size = 2
        try:
            pool = get_pool(conninfo, min_size=1, max_size=pool_size, timeout=5)
            assert pool.max_size == pool_size
            PostgresStore(conninfo, rate=24000).close()
            for _ in range(pool_size + 1):
                with pytest.raises(PgSchemaMismatchError):
                    PostgresStore(conninfo, rate=48000)
            # Times out waiting for a free connection if the refusals leaked.
            PostgresStore(conninfo, rate=24000).close()
        finally:
            close_all_pools()

    def test_pool_reuse_across_reopens(self, postgresql):
        """A string conninfo with pooling reuses one pool across open/close
        cycles (the nw per-op pattern)."""
        pytest.importorskip("psycopg_pool")
        from lacing.store.postgres import close_all_pools, get_pool
        import psycopg

        conninfo = psycopg.conninfo.make_conninfo(**_conn_kwargs(postgresql))
        try:
            s1 = PostgresStore(conninfo, rate=24000, use_pool=True)
            assert s1._pooled is True
            pool = get_pool(conninfo)
            s1.add_tier(Tier("words"))
            s1.add(_ann(_ti(0, 10), tier="words"))
            s1.close()  # returns the conn to the pool, does not close it

            # Reopen: same pool object, data persists.
            s2 = PostgresStore(conninfo, rate=24000, use_pool=True)
            assert get_pool(conninfo) is pool
            assert len(list(s2.all())) == 1
            s2.close()
        finally:
            close_all_pools()

    def test_no_pool_path_still_works(self, postgresql):
        """use_pool=False falls back to a dedicated connection."""
        conninfo = __import__("psycopg").conninfo.make_conninfo(
            **_conn_kwargs(postgresql)
        )
        s = PostgresStore(conninfo, rate=24000, use_pool=False)
        try:
            assert s._pooled is False
            s.add_tier(Tier("words"))
            s.add(_ann(_ti(0, 10), tier="words"))
            assert len(list(s.all())) == 1
        finally:
            s.close()


class TestD5MixedRefs:
    def test_mixed_provenance_refs_round_trip_through_jsonb(self, postgres_store):
        """The pg counterpart of the sqlite D5 pin: an annotation deriving
        from an artifact asset_id AND an annotation UUID reads back
        losslessly through the JSONB path (lacing#14)."""
        from lacing.model import partition_provenance_refs
        from lacing.time import RationalTime, TimeInterval

        parent = Annotation(
            id=uuid4(),
            tier="words",
            reference=MediaRef(
                asset_id="sha256:abc",
                interval=TimeInterval(RationalTime(0), RationalTime(10)),
            ),
            body={"text": "p"},
            body_schema_uri="annot://schema/word/v1",
            provenance=Provenance(
                was_generated_by="user:test",
                was_attributed_to="test",
                generated_at_time=RationalTime(0),
            ),
        )
        asset = "f" * 64
        child = parent.model_copy(
            update={
                "id": uuid4(),
                "provenance": parent.provenance.model_copy(
                    update={"was_derived_from": [parent.id, asset]}
                ),
            }
        )
        postgres_store.add_tier(Tier("words"))
        postgres_store.add(parent)
        postgres_store.add(child)

        got = {a.id: a for a in postgres_store.all()}[child.id]

        annotation_ids, asset_ids = partition_provenance_refs(
            got.provenance.was_derived_from
        )
        assert annotation_ids == [parent.id]
        assert asset_ids == [asset]


class TestUpdate:
    """``update`` replaces by id in one statement (lacing#66)."""

    def test_replaces_and_can_move(self, postgres_store):
        a = _ann(_ti(0, 2), text="old")
        postgres_store.add(a)
        moved = a.model_copy(
            update={
                "reference": MediaRef(asset_id="blake3:test", interval=_ti(10, 12)),
                "body": {"text": "new"},
            }
        )
        postgres_store.update(moved)
        got = list(postgres_store.all())
        assert [(x.id, x.body["text"]) for x in got] == [(a.id, "new")]
        assert [x.id for x in postgres_store.intersects(_ti(10, 12))] == [a.id]
        assert list(postgres_store.intersects(_ti(0, 2))) == []

    def test_unknown_id_raises_and_changes_nothing(self, postgres_store):
        a = _ann(_ti(0, 2), text="old")
        postgres_store.add(a)
        with pytest.raises(KeyError):
            postgres_store.update(_ann(_ti(0, 2), text="ghost"))
        assert [x.body["text"] for x in postgres_store.all()] == ["old"]

    def test_update_into_an_overlap_raises_tier_overlap_error(self, postgres_store):
        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        postgres_store.add(_ann(_ti(0, 100), tier="words"))
        b = _ann(_ti(200, 300), tier="words")
        postgres_store.add(b)
        moved = b.model_copy(
            update={
                "reference": MediaRef(asset_id="blake3:test", interval=_ti(50, 150))
            }
        )
        with pytest.raises(TierOverlapError):
            postgres_store.update(moved)

    def test_reader_on_another_connection_never_finds_the_id_missing(
        self, postgres_store, postgresql
    ):
        import threading

        info = postgresql.info
        reader_store = PostgresStore(
            {
                "host": info.host,
                "port": info.port,
                "user": info.user,
                "password": info.password or "",
                "dbname": info.dbname,
            },
            rate=24000,
            use_pool=False,
        )
        target = _ann(_ti(0, 2), text="0")
        postgres_store.add(target)
        missing: list[str] = []
        stop = threading.Event()

        def reader():
            while not stop.is_set():
                if target.id not in {a.id for a in reader_store.all()}:
                    missing.append("all()")

        t = threading.Thread(target=reader)
        t.start()
        try:
            for i in range(1, 101):
                postgres_store.update(
                    target.model_copy(update={"body": {"text": str(i)}})
                )
        finally:
            stop.set()
            t.join()
            reader_store.close()
        assert missing == []

    def test_moving_update_under_concurrent_readers(self, postgres_store, postgresql):
        """A moving ``update`` (interval changes each time) never opens a gap (lacing#68).

        The reader looks for the id by whole-store scan *and* by an interval
        query covering both places the annotation lives, so a gap in either the
        row or the range index shows up.
        """
        import threading

        info = postgresql.info
        reader_store = PostgresStore(
            {
                "host": info.host,
                "port": info.port,
                "user": info.user,
                "password": info.password or "",
                "dbname": info.dbname,
            },
            rate=24000,
            use_pool=False,
        )
        target = _ann(_ti(0, 2), text="0")
        postgres_store.add(target)
        everywhere = _ti(0, 100)
        missing: list[str] = []
        stop = threading.Event()

        def reader():
            try:
                while not stop.is_set():
                    if target.id not in {a.id for a in reader_store.all()}:
                        missing.append("all()")
                    if target.id not in {
                        a.id for a in reader_store.intersects(everywhere)
                    }:
                        missing.append("intersects()")
            except Exception as exc:  # noqa: BLE001 - a dead reader must fail the test
                missing.append(f"reader died: {exc!r}")

        t = threading.Thread(target=reader)
        t.start()
        try:
            for i in range(1, 101):
                iv = _ti(10, 12) if i % 2 else _ti(0, 2)
                postgres_store.update(
                    target.model_copy(
                        update={
                            "reference": MediaRef(asset_id="blake3:test", interval=iv),
                            "body": {"text": str(i)},
                        }
                    )
                )
        finally:
            stop.set()
            t.join()
            reader_store.close()
        assert missing == []
        assert [a.body["text"] for a in postgres_store.all()] == ["100"]


# ---------------------------------------------------------------------------
# lock(key) — an advisory lock held in the database (lacing#70)
# ---------------------------------------------------------------------------


class TestLock:
    """Two connections contend for a key; different keys and projects do not."""

    BLOCKED_SECS = 0.5
    PROMPT_SECS = 10.0

    @pytest.fixture
    def second_store(self, postgresql):
        """A second store on its own connection, same database/owner/project."""
        info = postgresql.info
        store = PostgresStore(
            {
                "host": info.host,
                "port": info.port,
                "user": info.user,
                "password": info.password or "",
                "dbname": info.dbname,
            },
            rate=24000,
            use_pool=False,
        )
        yield store
        store.close()

    @staticmethod
    def _hold(store, key):
        """A thread that takes ``store.lock(key)``; returns (thread, acquired, release)."""
        import threading

        acquired, release = threading.Event(), threading.Event()

        def run():
            with store.lock(key):
                acquired.set()
                release.wait(TestLock.PROMPT_SECS)

        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t, acquired, release

    def test_same_key_second_connection_blocks_until_release(
        self, postgres_store, second_store
    ):
        with postgres_store.lock("k"):
            t, acquired, release = self._hold(second_store, "k")
            assert not acquired.wait(self.BLOCKED_SECS)
        assert acquired.wait(self.PROMPT_SECS)
        release.set()
        t.join(self.PROMPT_SECS)

    def test_different_keys_do_not_contend(self, postgres_store, second_store):
        with postgres_store.lock("a"):
            t, acquired, release = self._hold(second_store, "b")
            assert acquired.wait(self.PROMPT_SECS)
            release.set()
            t.join(self.PROMPT_SECS)

    def test_different_projects_do_not_contend(self, postgres_store, postgresql):
        info = postgresql.info
        other = PostgresStore(
            {
                "host": info.host,
                "port": info.port,
                "user": info.user,
                "password": info.password or "",
                "dbname": info.dbname,
            },
            rate=24000,
            project_id="another-project",
            use_pool=False,
        )
        try:
            with postgres_store.lock("k"):
                t, acquired, release = self._hold(other, "k")
                assert acquired.wait(self.PROMPT_SECS)
                release.set()
                t.join(self.PROMPT_SECS)
        finally:
            other.close()

    def test_released_when_the_body_raises(self, postgres_store, second_store):
        with pytest.raises(RuntimeError):
            with postgres_store.lock("k"):
                raise RuntimeError("boom")
        t, acquired, release = self._hold(second_store, "k")
        assert acquired.wait(self.PROMPT_SECS)
        release.set()
        t.join(self.PROMPT_SECS)

    def test_lock_does_not_use_the_stores_own_connection(self, postgres_store):
        """Holding a lock leaves the store usable from the same thread."""
        with postgres_store.lock("k"):
            postgres_store.add(_ann(_ti(0, 2)))
        assert len(list(postgres_store.all())) == 1


class TestLockConnectionFromThePool:
    """A pooled store takes its lock connection from the pool (lacing#235)."""

    @pytest.fixture
    def pooled(self, postgresql):
        import psycopg

        info = postgresql.info
        conninfo = psycopg.conninfo.make_conninfo(
            host=info.host, port=info.port, user=info.user,
            password=info.password or "", dbname=info.dbname,
        )
        from lacing.store.postgres import close_all_pools

        close_all_pools()  # a pool of an earlier test's server may share this conninfo
        store = PostgresStore(conninfo, rate=24000, use_pool=True)
        if not store._pooled:
            store.close()
            pytest.skip("psycopg_pool is not installed")
        yield store
        store.close()
        close_all_pools()

    def test_locking_opens_no_direct_connection(self, pooled, monkeypatch):
        opened = []
        real = pooled._psycopg.connect
        monkeypatch.setattr(pooled._psycopg, "connect", lambda *a, **k: opened.append(1) or real(*a, **k))
        for _ in range(3):
            with pooled.lock("k"):
                pass
        assert opened == []

    def test_the_lock_is_released_and_the_connection_goes_back_as_it_came(self, pooled):
        borrowed = []
        real_get = pooled._pool.getconn
        pooled._pool.getconn = lambda *a, **k: borrowed.append(real_get(*a, **k)) or borrowed[-1]
        with pooled.lock("k"):
            assert borrowed[-1].autocommit is True
        assert borrowed[-1].autocommit is False  # restored: the pool hands it out as before
        with pooled.lock("k"):  # and the lock is free again
            pass

    def test_a_pool_with_no_connection_to_lend_does_not_stall_the_lock(self, pooled, monkeypatch):
        import lacing.store.postgres as pg

        monkeypatch.setattr(pg, "LOCK_POOL_WAIT_S", 0.05)
        held = [pooled._pool.getconn() for _ in range(pooled._pool.max_size - 1)]  # the store holds one
        try:
            with pooled.lock("k"):  # the pool is dry: it opens its own connection
                pass
        finally:
            for c in held:
                pooled._pool.putconn(c)

    def test_a_connection_whose_unlock_failed_is_discarded_not_pooled(self, pooled):
        borrowed = []
        real_get = pooled._pool.getconn
        pooled._pool.getconn = lambda *a, **k: borrowed.append(real_get(*a, **k)) or borrowed[-1]
        with pytest.raises(Exception):
            with pooled.lock("k"):
                borrowed[-1].close()  # the unlock cannot run on a dead connection
        assert borrowed[-1].closed
        with pooled.lock("k"):  # the pool made a new one; nothing is left holding the lock
            pass
        assert borrowed[-1] is not borrowed[0]


# ---------------------------------------------------------------------------
# v4: optional provenance fields (lacing#111, #112, #105) + v3 -> v4 migration
# ---------------------------------------------------------------------------


def _v4_prov():
    from lacing.digest import parameters_digest

    asset = "b" * 64
    return Provenance(
        was_generated_by="user:test",
        was_attributed_to="test",
        generated_at_time=RationalTime(0),
        parameters_digest=parameters_digest({"seed": 1}),
        was_derived_from=[asset],
        was_derived_from_roles={asset: "reference-image"},
        made_at_time=RationalTime(7, 24000),
    )


class TestProvenanceV4:
    def test_round_trip_and_find_by_parameters_digest(self, postgres_store):
        hit = _ann(_ti(0, 10)).model_copy(update={"provenance": _v4_prov()})
        miss = _ann(_ti(20, 30))
        postgres_store.extend([hit, miss])
        assert postgres_store[_ti(0, 10)] == [hit]
        found = list(
            postgres_store.find_by_parameters_digest(
                hit.provenance.parameters_digest
            )
        )
        assert found == [hit]
        assert postgres_store[_ti(20, 30)][0].provenance.made_at_time is None

    def test_v3_database_refused_then_migrated(self, postgresql):
        info = postgresql.info
        kw = {
            "host": info.host,
            "port": info.port,
            "user": info.user,
            "password": info.password or "",
            "dbname": info.dbname,
        }
        old = _ann(_ti(0, 10))
        with PostgresStore(kw, rate=24000, use_pool=False) as store:
            store.add_tier(Tier("words"))
            store.add(old)
        with postgresql.cursor() as cur:  # downgrade to a genuine v3 layout
            cur.execute("DROP INDEX idx_ann_tenant_parameters_digest")
            for col in (
                "prov_parameters_digest",
                "prov_was_derived_from_roles",
                "prov_made_at_value",
                "prov_made_at_rate",
            ):
                cur.execute(f"ALTER TABLE annotations DROP COLUMN {col}")
            cur.execute("UPDATE meta SET value = '3' WHERE key = 'schema_version'")
        postgresql.commit()

        with pytest.raises(PgSchemaMismatchError, match="migrate=True"):
            PostgresStore(kw, rate=24000, use_pool=False)

        with PostgresStore(
            kw, rate=24000, use_pool=False, migrate=True, autocommit=False
        ) as store:
            assert store.schema_version == SCHEMA_VERSION == 4
            assert store[_ti(0, 10)] == [old]
            new = _ann(_ti(20, 30)).model_copy(update={"provenance": _v4_prov()})
            store.add(new)
            assert list(
                store.find_by_parameters_digest(new.provenance.parameters_digest)
            ) == [new]


class TestSharedConnection:
    """One store, several threads (lacing#226), and the writes of lacing#217."""

    def test_update_many_is_all_or_nothing(self, postgres_store):
        postgres_store.add_tier(Tier("words"))
        first = _ann(_ti(0, 1))
        postgres_store.add(first)
        changed = first.model_copy(update={"confidence": 0.5})
        with pytest.raises(KeyError):
            postgres_store.update_many([changed, _ann(_ti(5, 6))])
        assert [a.confidence for a in postgres_store.all()] == [first.confidence]
        postgres_store.update_many([changed])
        assert [a.confidence for a in postgres_store.all()] == [0.5]

    def test_remove_tier(self, postgres_store):
        from lacing.tier import TierInUseError

        postgres_store.add_tier(Tier("words"), enforce_no_overlap=True)
        ann = _ann(_ti(0, 1))
        postgres_store.add(ann)
        with pytest.raises(TierInUseError):
            postgres_store.remove_tier("words")
        assert postgres_store.is_no_overlap_enforced("words")
        postgres_store.remove(ann.id)
        assert postgres_store.remove_tier("words").name == "words"
        assert postgres_store.get_tier("words") is None

    def test_another_thread_waits_for_a_transaction(self, postgres_store):
        postgres_store.add_tier(Tier("words"))
        seen, started = [], threading.Event()

        def read():
            started.set()
            seen.append(len(list(postgres_store.all())))

        reader = threading.Thread(target=read)
        with postgres_store._transaction():
            postgres_store._do_add(_ann(_ti(0, 1)))
            reader.start()
            started.wait(2)
            reader.join(0.3)
            assert reader.is_alive()  # not reading inside the open transaction
            postgres_store._do_add(_ann(_ti(2, 3)))
        reader.join(5)
        assert seen == [2]
        assert postgres_store._conn.autocommit


def test_by_id(postgres_store):
    ann = _ann(_ti(0, 1))
    postgres_store.add(ann)
    assert postgres_store.by_id(ann.id).id == ann.id
    assert postgres_store.by_id(uuid4()) is None


class TestRelated:
    """A relation asked by name (:func:`lacing.store.base.related`) finds what
    ``MemoryStore`` finds."""

    @pytest.mark.parametrize("relation", RELATION_NAMES)
    def test_every_name(self, postgres_store, relation):
        window = _ti(10, 20)
        ends = (5, 10, 15, 20, 25)
        spans = [(1, 2), (30, 31), (12, 18)]
        spans += [(a, b) for a in ends for b in ends if a < b]
        memory = MemoryStore()
        for start, end in spans:
            annotation = _ann(_ti(start, end), text=f"{start}-{end}")
            memory.add(annotation)
            postgres_store.add(annotation)
        found = {a.id for a in related(postgres_store, window, relation)}
        assert found == {a.id for a in related(memory, window, relation)} != set()

    def test_during_finds_a_point(self, postgres_store):
        postgres_store.add(_ann(_ti(12, 12)))
        assert len(list(related(postgres_store, _ti(10, 20), "during"))) == 1
