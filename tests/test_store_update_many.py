"""``update_many`` is all or nothing on the stores that need no server."""

from uuid import uuid4

import pytest

from lacing.model import Annotation, MediaRef
from lacing.server.operations import default_provenance
from lacing.store.mapping import MappingStore
from lacing.store.memory import MemoryStore
from lacing.store.sqlite import SqliteStore
from lacing.tier import Tier
from lacing.time import RationalTime, TimeInterval


def _annotation(start: int) -> Annotation:
    interval = TimeInterval(
        start=RationalTime(value=start, rate=1),
        end=RationalTime(value=start + 1, rate=1),
    )
    return Annotation(
        id=uuid4(),
        tier="words",
        reference=MediaRef(asset_id="a", interval=interval),
        body={"n": start},
        body_schema_uri="annot://schema/test/v1",
        provenance=default_provenance(),
    )


@pytest.fixture(params=["memory", "mapping", "sqlite"])
def store(request, tmp_path):
    made = {
        "memory": MemoryStore,
        "mapping": lambda: MappingStore({}),
        "sqlite": lambda: SqliteStore(str(tmp_path / "a.sqlite")),
    }[request.param]()
    made.add_tier(Tier("words"))
    return made


def _bodies(store):
    return sorted(a.body["n"] for a in store.all())


def test_update_many_is_all_or_nothing(store):
    first, second = _annotation(0), _annotation(10)
    store.add(first)
    store.add(second)
    moved = [a.model_copy(update={"body": {"n": a.body["n"] + 1}}) for a in (first, second)]
    store.update_many(moved)
    assert _bodies(store) == [1, 11]

    stranger = _annotation(20)
    again = moved[0].model_copy(update={"body": {"n": 99}})
    with pytest.raises(KeyError):
        store.update_many([again, stranger])
    assert _bodies(store) == [1, 11]
