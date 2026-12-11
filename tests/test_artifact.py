"""Tests for lacing.artifact."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lacing import (
    Artifact,
    MediaRef,
    Provenance,
    TimeInterval,
    hash_bytes,
    hash_file,
)


def test_hash_bytes_deterministic():
    a = hash_bytes(b"hello world")
    b = hash_bytes(b"hello world")
    assert a == b
    assert len(a) == 64
    assert all(c in "0123456789abcdef" for c in a)


def test_hash_file_matches_hash_bytes(tmp_path: Path):
    data = b"some content here"
    p = tmp_path / "f.bin"
    p.write_bytes(data)
    assert hash_file(p) == hash_bytes(data)


def test_from_path_roundtrip(tmp_path: Path):
    p = tmp_path / "audio.wav"
    p.write_bytes(b"RIFF....fake-wav-bytes")
    art = Artifact.from_path(
        p,
        kind="audio",
        was_generated_by="user:test",
        was_attributed_to="user:test",
        duration_s=2.5,
        mime="audio/wav",
    )
    assert art.kind == "audio"
    assert art.path == p
    assert art.bytes_size == p.stat().st_size
    assert art.duration_s == 2.5
    assert art.mime == "audio/wav"
    assert art.url is None
    # Round-trip via JSON.
    restored = Artifact.model_validate_json(art.model_dump_json())
    assert restored == art


def test_from_bytes_no_path():
    data = b"png-bytes-here"
    art = Artifact.from_bytes(
        data,
        kind="image",
        was_generated_by="agent:flux@v1",
        was_attributed_to="user:test",
        url="https://example.com/img.png",
    )
    assert art.bytes_size == len(data)
    assert art.path is None
    assert art.url == "https://example.com/img.png"
    assert art.asset_id == hash_bytes(data)


def test_artifact_is_frozen():
    art = Artifact.from_bytes(
        b"x",
        kind="binary",
        was_generated_by="user:t",
        was_attributed_to="t",
    )
    with pytest.raises(Exception):  # pydantic ValidationError on frozen model
        art.kind = "image"  # type: ignore[misc]


def test_asset_id_validates_format():
    # Pydantic enforces the SHA-256 hex pattern.
    with pytest.raises(Exception):
        Artifact(
            asset_id="not-a-hex",
            kind="image",
            bytes_size=1,
            provenance=Provenance(
                was_generated_by="user:t",
                was_attributed_to="t",
                generated_at_time=__import__(
                    "lacing.time", fromlist=["RationalTime"]
                ).RationalTime.from_fraction(
                    __import__("fractions").Fraction(0), rate=24000
                ),
            ),
        )


def test_to_media_ref_uses_asset_id():
    data = b"some image bytes"
    art = Artifact.from_bytes(
        data,
        kind="image",
        was_generated_by="user:t",
        was_attributed_to="t",
    )
    ref = art.to_media_ref(TimeInterval.from_seconds(0, 1))
    assert isinstance(ref, MediaRef)
    assert ref.asset_id == art.asset_id


def test_provenance_chain():
    """An artifact derived from another artifact records the lineage."""
    parent = Artifact.from_bytes(
        b"parent",
        kind="image",
        was_generated_by="agent:flux",
        was_attributed_to="user:t",
    )
    # Re-purpose a deterministic pseudo-id for the parent (in real use,
    # was_derived_from holds annotation UUIDs; for artifact lineage we'd
    # typically attach derivation through a lacing.Annotation, but the
    # field accepts any list of UUIDs and the test exercises that
    # the field round-trips).
    import uuid

    parent_uuid = uuid.uuid4()
    child = Artifact.from_bytes(
        b"derived",
        kind="image",
        was_generated_by="agent:flux-kontext",
        was_attributed_to="user:t",
        was_derived_from=(parent_uuid,),
        activity="derive",
    )
    assert child.provenance.was_derived_from == [parent_uuid]
    assert child.provenance.activity == "derive"
    # Parent is independent.
    assert parent.provenance.was_derived_from == []


def test_top_level_imports_work():
    """The point of putting Artifact in lacing is that producers import it from lacing."""
    from lacing import Artifact as A1
    from lacing.artifact import Artifact as A2

    assert A1 is A2


# --- Rights (lacing#34) -------------------------------------------------------

from lacing import Rights, keep_rights  # noqa: E402

# An Artifact serialised by lacing 0.0.47, before ``rights`` existed. Frozen
# here so a future change cannot silently break loading of deployed rows.
_PRE_RIGHTS_ROW = {
    "asset_id": "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9",
    "kind": "image",
    "path": None,
    "url": "https://example.test/a.png",
    "bytes_size": 11,
    "duration_s": None,
    "mime": "image/png",
    "provenance": {
        "was_generated_by": "user:test",
        "was_attributed_to": "user:test",
        "generated_at_time": {"v": 1000, "r": 1000},
    },
    "cost_usd": 0.0,
    "producer_call_id": "call-1",
}

_FULL_RIGHTS = dict(
    provider="openverse",
    id="abc123",
    title="Sunrise",
    license="CC-BY-SA-4.0",
    license_url="https://creativecommons.org/licenses/by-sa/4.0/",
    attribution='"Sunrise" by Ada, CC BY-SA 4.0',
    source_page_url="https://example.test/sunrise",
    author="Ada",
    author_url="https://example.test/ada",
    cacheable=True,
)


class TestRights:
    def test_pre_rights_row_loads_unchanged(self):
        a = Artifact.model_validate(_PRE_RIGHTS_ROW)
        assert a.rights is None
        assert Artifact.model_validate_json(json.dumps(_PRE_RIGHTS_ROW)).rights is None

    def test_artifact_without_rights_dumps_exactly_the_old_shape(self):
        # A pre-rights reader (extra="forbid") must still accept it.
        a = Artifact.model_validate(_PRE_RIGHTS_ROW)
        assert "rights" not in a.model_dump()
        assert "rights" not in a.model_dump(mode="json")
        assert "rights" not in json.loads(a.model_dump_json())
        assert set(json.loads(a.model_dump_json())) == set(_PRE_RIGHTS_ROW)

    def test_explicit_null_rights_loads_as_none(self):
        assert (
            Artifact.model_validate({**_PRE_RIGHTS_ROW, "rights": None}).rights is None
        )

    def test_full_record_round_trips_losslessly(self):
        a = Artifact.model_validate({**_PRE_RIGHTS_ROW, "rights": _FULL_RIGHTS})
        assert a.rights == Rights(**_FULL_RIGHTS)
        assert json.loads(a.model_dump_json())["rights"] == _FULL_RIGHTS
        assert Artifact.model_validate_json(a.model_dump_json()) == a

    def test_unrecorded_terms_are_distinct_from_no_record(self):
        # "acquired, terms unknown" is a Rights with only a provider;
        # "we made it" is None. They must not collapse into each other.
        unknown = Artifact.model_validate(
            {**_PRE_RIGHTS_ROW, "rights": {"provider": "openverse"}}
        )
        assert unknown.rights is not None
        assert unknown.rights.license is None
        restored = Artifact.model_validate_json(unknown.model_dump_json())
        assert restored.rights is not None and restored.rights.license is None
        assert json.loads(unknown.model_dump_json())["rights"] == {
            "provider": "openverse",
            "id": None,
            "title": None,
            "license": None,
            "license_url": None,
            "attribution": None,
            "source_page_url": None,
            "author": None,
            "author_url": None,
            "cacheable": None,
        }

    def test_empty_rights_cannot_exist(self):
        with pytest.raises(Exception):
            Rights()
        with pytest.raises(Exception):
            Rights(provider="")

    @pytest.mark.parametrize(
        "bad",
        [
            {"provider": " "},
            {"provider": "p", "license": ""},
            {"provider": "p", "author": "  "},
            {"provider": "p", "cacheable": "yes"},
        ],
    )
    def test_blank_text_and_loose_cacheable_are_refused(self, bad):
        with pytest.raises(Exception):
            Rights(**bad)

    def test_unknown_field_is_refused_and_record_is_frozen(self):
        with pytest.raises(Exception):
            Rights(provider="p", licence="cc0")
        r = Rights(provider="p")
        with pytest.raises(Exception):
            r.license = "cc0"  # type: ignore[misc]

    def test_constructors_accept_rights(self, tmp_path: Path):
        r = Rights(**_FULL_RIGHTS)
        b = Artifact.from_bytes(
            b"x",
            kind="image",
            was_generated_by="user:t",
            was_attributed_to="u",
            rights=r,
        )
        p = tmp_path / "f.png"
        p.write_bytes(b"x")
        f = Artifact.from_path(
            p, kind="image", was_generated_by="user:t", was_attributed_to="u", rights=r
        )
        assert b.rights == f.rights == r

    def test_rights_survive_the_artifact_store_catalog(self, tmp_path: Path):
        from lacing import ArtifactStore

        store = ArtifactStore.from_directory(tmp_path, record_type=Artifact)
        a = Artifact.from_bytes(
            b"x",
            kind="image",
            was_generated_by="user:t",
            was_attributed_to="u",
            rights=Rights(**_FULL_RIGHTS),
        )
        store[a.asset_id] = a
        reopened = ArtifactStore.from_directory(tmp_path, record_type=Artifact)
        assert reopened[a.asset_id].rights == Rights(**_FULL_RIGHTS)


class TestRightsCarryForward:
    """lacing#60: a rights-less re-record of the same bytes keeps the rights."""

    @staticmethod
    def _made(data=b"x", rights=None):
        return Artifact.from_bytes(
            data,
            kind="image",
            was_generated_by="user:t",
            was_attributed_to="u",
            rights=rights,
        )

    @pytest.fixture(params=["memory", "directory"])
    def store(self, request, tmp_path):
        from lacing import ArtifactStore

        if request.param == "memory":
            return ArtifactStore.in_memory()
        return ArtifactStore.from_directory(tmp_path, record_type=Artifact)

    def test_a_rights_less_write_keeps_the_rights(self, store):
        acquired = self._made(rights=Rights(**_FULL_RIGHTS))
        store[acquired.asset_id] = acquired
        rendered = self._made(b"x")  # same bytes, "we made this"
        store[rendered.asset_id] = rendered
        assert store[acquired.asset_id].rights == Rights(**_FULL_RIGHTS)
        store.save(acquired.asset_id, rendered, data=b"x")
        assert store[acquired.asset_id].rights == Rights(**_FULL_RIGHTS)

    def test_an_explicit_rights_replaces(self, store):
        store["k"] = self._made(rights=Rights(**_FULL_RIGHTS))
        other = Rights(provider="other")
        store["k"] = self._made(rights=other)
        assert store["k"].rights == other

    def test_other_bytes_under_the_same_key_do_not_inherit(self, store):
        store["k"] = self._made(b"x", rights=Rights(**_FULL_RIGHTS))
        store["k"] = self._made(b"y")
        assert store["k"].rights is None

    def test_deleting_first_clears_the_rights(self, store):
        acquired = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = acquired
        del store["k"]
        store["k"] = self._made()
        assert store["k"].rights is None

    def test_records_without_a_rights_field_are_untouched(self):
        from pydantic import BaseModel

        from lacing import ArtifactStore

        class Note(BaseModel):
            asset_id: str

        store = ArtifactStore.in_memory()
        store["k"] = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = Note(asset_id=self._made().asset_id)
        assert store["k"] == Note(asset_id=self._made().asset_id)

    def test_reelee_records_carry_by_content_hash(self):
        from pydantic import BaseModel

        from lacing import ArtifactStore

        class Take(BaseModel):  # reelee names its bytes `content_hash`
            content_hash: str | None = None
            rights: Rights | None = None

        store = ArtifactStore.in_memory()
        store["k"] = Take(content_hash="c1", rights=Rights(**_FULL_RIGHTS))
        store["k"] = Take(content_hash="c1")
        assert store["k"].rights == Rights(**_FULL_RIGHTS)

    def test_no_content_hash_means_no_carry_and_no_read(self):
        from pydantic import BaseModel

        from lacing import ArtifactStore

        class Pending(BaseModel):  # filed before its bytes exist
            rights: Rights | None = None

        catalog = _CountingDict()
        store = ArtifactStore(catalog, on_write=keep_rights)
        store["k"] = Pending(rights=Rights(**_FULL_RIGHTS))
        catalog.reads = 0
        store["k"] = Pending()
        assert catalog.reads == 0
        assert store["k"].rights is None

    def test_writes_that_cannot_carry_do_not_read_the_catalog(self):
        from pydantic import BaseModel

        from lacing import ArtifactStore

        class Note(BaseModel):
            asset_id: str

        catalog = _CountingDict()
        store = ArtifactStore(catalog)
        store["k"] = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = self._made(rights=Rights(provider="other"))  # explicit
        store["k"] = Note(asset_id=self._made().asset_id)  # no rights field
        store["d"] = {"any": "dict"}
        assert catalog.reads == 0
        # Other bytes cannot be told apart without reading the old record once.
        store["k"] = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = self._made(b"y")
        assert catalog.reads == 1

    def test_the_policy_reads_previous_only_when_a_carry_is_possible(self):
        def previous():
            raise AssertionError("previous() read for a write that cannot carry")

        explicit = self._made(rights=Rights(provider="other"))
        assert keep_rights(explicit, previous) is explicit
        assert keep_rights({"a": 1}, previous) == {"a": 1}

    def test_on_write_none_is_last_write_wins(self, tmp_path):
        from lacing import ArtifactStore

        for store in (
            ArtifactStore.in_memory(on_write=None),
            ArtifactStore.from_directory(tmp_path, on_write=None),
        ):
            store["k"] = self._made(rights=Rights(**_FULL_RIGHTS))
            store["k"] = self._made()
            assert store["k"].rights is None

    def test_dict_records_write_as_given(self):
        from lacing import ArtifactStore

        store = ArtifactStore.in_memory()
        store["k"] = {"rights": "mine", "asset_id": "a"}
        store["k"] = {"rights": None, "asset_id": "a"}
        assert store["k"] == {"rights": None, "asset_id": "a"}

    def test_update_goes_through_the_policy(self, store):
        acquired = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = acquired
        store.update({"k": self._made()})
        assert store["k"].rights == Rights(**_FULL_RIGHTS)

    def test_rights_that_do_not_validate_refuse_the_write(self):
        from pydantic import BaseModel

        from lacing import ArtifactStore

        class Loose(BaseModel):  # its `rights` is not a Rights
            asset_id: str
            rights: str | None = None

        store = ArtifactStore.in_memory()
        acquired = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = acquired
        with pytest.raises(ValueError, match=acquired.asset_id):
            store["k"] = Loose(asset_id=acquired.asset_id)
        assert store["k"] == acquired

    def test_a_damaged_previous_record_refuses_until_deleted(self, tmp_path):
        """It may hold rights, so a write that could carry them refuses."""
        from lacing import ArtifactStore

        store = ArtifactStore.from_directory(tmp_path)
        (tmp_path / "catalog" / "k.json").write_text("{not json")
        made = self._made()
        with pytest.raises(ValueError, match="delete it first"):
            store.save("k", made, data=b"x")
        assert list(store.iter_blobs()) == []  # the refusal left no blob behind
        del store["k"]
        store["k"] = made
        assert store["k"] == made

    def test_carrying_validates_only_the_rights(self):
        """A record whose whole dump does not validate back (a computed field
        under extra='forbid') still takes carried rights."""
        from pydantic import BaseModel, ConfigDict, computed_field

        from lacing import ArtifactStore

        class Rendered(BaseModel):
            model_config = ConfigDict(extra="forbid", frozen=True)
            asset_id: str
            rights: Rights | None = None

            @computed_field
            @property
            def short(self) -> str:
                return self.asset_id[:8]

        store = ArtifactStore.in_memory()
        acquired = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = acquired
        store["k"] = Rendered(asset_id=acquired.asset_id)
        assert store["k"].rights == Rights(**_FULL_RIGHTS)

    def test_from_sql_matches_by_its_own_hash_accessor(self):
        pytest.importorskip("sqldol")
        from pydantic import BaseModel

        from lacing import ArtifactStore

        class Clip(BaseModel):
            digest: str
            rights: Rights | None = None

        store = ArtifactStore.from_sql(
            "sqlite:///:memory:",
            record_type=Clip,
            content_hash_of=lambda record: record.digest,
        )
        store["k"] = Clip(digest="d1", rights=Rights(**_FULL_RIGHTS))
        store["k"] = Clip(digest="d1")
        assert store["k"].rights == Rights(**_FULL_RIGHTS)

    def test_a_refuse_policy_through_a_constructor(self, tmp_path):
        from lacing import ArtifactStore

        def refuse(record, previous):
            old = previous()
            if record.rights is None and getattr(old, "rights", None) is not None:
                raise ValueError("state the rights")
            return record

        store = ArtifactStore.from_directory(tmp_path, on_write=refuse)
        store["k"] = self._made(rights=Rights(**_FULL_RIGHTS))
        with pytest.raises(ValueError, match="state the rights"):
            store["k"] = self._made()
        assert store["k"].rights == Rights(**_FULL_RIGHTS)

    def test_from_sql_passes_on_write_through(self):
        pytest.importorskip("sqldol")
        from lacing import ArtifactStore

        seen = []

        def spy(record, previous):
            seen.append(previous())
            return record

        store = ArtifactStore.from_sql("sqlite:///:memory:", on_write=spy)
        acquired = self._made(rights=Rights(**_FULL_RIGHTS))
        store["k"] = acquired
        store["k"] = self._made()
        assert seen == [None, acquired]
        assert store["k"].rights is None


class _CountingDict(dict):
    """A dict catalog that counts its reads."""

    reads = 0

    def __getitem__(self, key):
        self.reads += 1
        return super().__getitem__(key)


# --- Rights.restrictions (lacing#106) ------------------------------------------

import pydantic  # noqa: E402

from lacing import REVENUE_CAP, TERRITORY_EXCLUDED, Restriction  # noqa: E402

# A reader built before ``restrictions`` existed (lacing 0.0.85): ``Rights``
# without the field, still ``extra="forbid"``.
_PreRestrictionsRights = pydantic.create_model(
    "_PreRestrictionsRights",
    __config__=pydantic.ConfigDict(frozen=True, extra="forbid"),
    **{
        name: (field.annotation, field)
        for name, field in Rights.model_fields.items()
        if name != "restrictions"
    },
)

_STABILITY = dict(
    provider="freesound",
    license="CC-BY-4.0",
    restrictions=[
        {"kind": REVENUE_CAP, "usd": 1_000_000, "terms": "stability-community"},
        {"kind": TERRITORY_EXCLUDED, "codes": ["EU", "GB", "KR"]},
    ],
)


class TestRightsRestrictions:
    def test_a_licence_plus_restrictions_is_recorded(self):
        r = Rights(**_STABILITY)
        cap, territories = r.restrictions
        assert isinstance(cap, Restriction)
        assert (cap.kind, cap.usd, cap.terms) == (REVENUE_CAP, 1_000_000, "stability-community")
        assert territories.codes == ("EU", "GB", "KR") and territories.terms is None
        assert r.license == "CC-BY-4.0"

    def test_restrictions_round_trip_through_the_catalog(self, tmp_path: Path):
        from lacing import ArtifactStore

        store = ArtifactStore.from_directory(tmp_path, record_type=Artifact)
        a = Artifact.from_bytes(
            b"x", kind="audio", was_generated_by="user:t", was_attributed_to="u",
            rights=Rights(**_STABILITY),
        )
        store[a.asset_id] = a
        reopened = ArtifactStore.from_directory(tmp_path, record_type=Artifact)
        assert reopened[a.asset_id].rights == Rights(**_STABILITY)
        hash(reopened[a.asset_id].rights)  # still hashable (frozen)

    def test_no_restrictions_dumps_as_before(self):
        """An old reader (``extra="forbid"``, no ``restrictions``) still reads a
        record without restrictions; an old record loads with none."""
        dumped = Rights(**_FULL_RIGHTS).model_dump()
        assert "restrictions" not in dumped
        old = _PreRestrictionsRights.model_validate_json(
            Rights(**_FULL_RIGHTS).model_dump_json()
        )
        assert Rights.model_validate_json(old.model_dump_json()) == Rights(**_FULL_RIGHTS)
        assert Rights.model_validate_json(old.model_dump_json()).restrictions == ()
        with pytest.raises(pydantic.ValidationError):
            _PreRestrictionsRights.model_validate_json(
                Rights(**_STABILITY).model_dump_json()
            )

    def test_codes_are_normalised_to_a_tuple(self):
        listed = Restriction(kind=TERRITORY_EXCLUDED, codes=["EU", "GB"])
        tupled = Restriction(kind=TERRITORY_EXCLUDED, codes=("EU", "GB"))
        assert listed == tupled
        assert hash(Rights(provider="p", restrictions=[listed]))
        with pytest.raises(AttributeError):
            listed.codes.append("KR")

    def test_restrictions_round_trip_through_json(self):
        r = Rights(**_STABILITY)
        assert Rights.model_validate_json(r.model_dump_json()) == r
        for restriction in r.restrictions:
            dumped = restriction.model_dump_json()
            assert Restriction.model_validate_json(dumped) == restriction

    def test_extra_params_of_a_known_kind_are_kept(self):
        r = Restriction(kind=REVENUE_CAP, usd=5, currency_note="pre-tax")
        assert r.model_dump() == {
            "kind": REVENUE_CAP,
            "terms": None,
            "usd": 5,
            "currency_note": "pre-tax",
        }

    @pytest.mark.parametrize(
        "bad",
        [
            {"kind": REVENUE_CAP},
            {"kind": REVENUE_CAP, "usd": 0},
            {"kind": REVENUE_CAP, "usd": True},
            {"kind": REVENUE_CAP, "usd": "1000000"},
            {"kind": TERRITORY_EXCLUDED},
            {"kind": TERRITORY_EXCLUDED, "codes": []},
            {"kind": TERRITORY_EXCLUDED, "codes": "EU"},
            {"kind": TERRITORY_EXCLUDED, "codes": ["EU", " "]},
            {"kind": ""},
            {"kind": " "},
            {"kind": "x", "terms": ""},
        ],
    )
    def test_malformed_restrictions_are_refused(self, bad):
        with pytest.raises(pydantic.ValidationError):
            Restriction(**bad)
        with pytest.raises(pydantic.ValidationError):
            Rights(provider="p", restrictions=[bad])

    def test_an_unknown_kind_is_kept_as_given(self):
        r = Restriction(kind="no_ai_training", scope="all", terms="tos-v3")
        assert r.model_dump() == {"kind": "no_ai_training", "terms": "tos-v3", "scope": "all"}
        assert Rights(provider="p", restrictions=[r]).restrictions == (r,)


def test_a_padded_well_known_kind_is_still_checked():
    import pydantic

    with pytest.raises(pydantic.ValidationError):
        Restriction(kind=" revenue_cap ", usd="lots")


def test_no_standalone_redistribution_is_a_parameterless_kind():
    from lacing import NO_STANDALONE_REDISTRIBUTION
    from lacing.restrictions import Use, restriction_breach

    r = Restriction(kind=NO_STANDALONE_REDISTRIBUTION, terms="stability-community")
    assert restriction_breach(r, Use(standalone=False)) is None
    assert "on its own" in restriction_breach(r, Use(standalone=True))
    assert "state whether" in restriction_breach(r)  # unstated fails closed
    with pytest.raises(TypeError):
        Use(standalone="no")


# -- a generated artifact's generator terms (lacing#61, decided in lacing#98) ----------------


def _generated_sound(**rights_kw):
    from lacing import REVENUE_CAP, Restriction, Rights

    rights = Rights(
        provider="stability-ai",
        license="stability-community",
        license_url="https://stability.ai/community-license-agreement",
        restrictions=[Restriction(kind=REVENUE_CAP, usd=1_000_000, terms="stability-community")],
        **rights_kw,
    )
    return Artifact.from_bytes(
        b"generated-wav-bytes",
        kind="audio",
        was_generated_by="agent:stable-audio-open@sha256:9f2c",
        was_attributed_to="user:test",
        rights=rights,
    )


def test_a_generated_artifact_records_its_generators_terms_as_rights():
    art = _generated_sound()
    assert art.rights.provider == "stability-ai"
    assert art.rights.license == "stability-community"
    assert art.rights.restrictions[0].usd == 1_000_000
    assert Artifact.model_validate_json(art.model_dump_json()) == art  # nothing lost on disk


def test_the_ai_disclosure_is_derived_from_provenance_not_stored_beside_rights():
    from lacing import Rights, generated_by_model

    art = _generated_sound()
    assert generated_by_model(art.provenance.was_generated_by) is True
    assert "ai" not in {name.lower() for name in Rights.model_fields}  # no second field to disagree
    ours = Artifact.from_bytes(
        b"ours", kind="audio", was_generated_by="user:test", was_attributed_to="user:test"
    )
    assert ours.rights is None  # "we made it and nothing is owed"
    assert generated_by_model(ours.provenance.was_generated_by) is False


def test_the_revenue_cap_is_enforced_from_the_recorded_restriction():
    from lacing import Use, restriction_breach

    cap = _generated_sound().rights.restrictions[0]
    assert restriction_breach(cap, Use(revenue_usd=10_000)) is None
    assert restriction_breach(cap, Use(revenue_usd=2_000_000)) is not None
    assert restriction_breach(cap, Use()) is not None  # unstated revenue: fail closed


def test_a_provenance_that_does_not_parse_is_disclosed_not_read_as_human_made():
    """lacing#231: "cannot tell" must not read as "not a model"."""
    from lacing import generated_by_model, owes_ai_disclosure

    cannot_tell = (
        "fal-ai/flux",  # not of the shape
        "stable-audio-open",
        "",
        "braidio:ingest",  # an undocumented prefix
        "transform:panel_to_clip.fal@1",  # a transform may call a model
        "server:tts",
        "processor:lacing.tracks.subtitle",  # a processor may wrap ASR
        "fetch:openverse",
    )
    for value in cannot_tell:
        assert generated_by_model(value) is None, value
        assert owes_ai_disclosure(value) is True, value
    assert owes_ai_disclosure("agent:flux@sha256:9f2c") is True
    for not_a_model in ("user:test", "adapter:textgrid", "system:init"):
        assert owes_ai_disclosure(not_a_model) is False
    assert owes_ai_disclosure("tts:x", prefixes={"tts"}) is True
    assert owes_ai_disclosure("tts:x", non_model={"tts"}) is False
    assert generated_by_model("user:x", prefixes={"user"}) is True  # both: a model
