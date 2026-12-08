"""``remove_tier`` on the stores that need no server."""

import pytest

from lacing.store.mapping import MappingStore
from lacing.store.memory import MemoryStore
from lacing.store.sqlite import SqliteStore
from lacing.tier import Tier, TierInUseError, TierStereotype


@pytest.fixture(params=["memory", "mapping", "sqlite"])
def reopen(request, tmp_path):
    """A factory giving the same store again, as after a restart."""
    memory, backing = MemoryStore(), {}
    return {
        "memory": lambda: memory,
        "mapping": lambda: MappingStore(backing),
        "sqlite": lambda: SqliteStore(str(tmp_path / "a.sqlite")),
    }[request.param]


def test_remove_tier_persists(reopen):
    store = reopen()
    store.add_tier(Tier("words"))
    store.add_tier(Tier("notes"))
    assert store.remove_tier("words").name == "words"
    assert store.remove_tier("words") is None
    assert [t.name for t in reopen().tiers()] == ["notes"]


def test_a_tier_in_use_is_refused_by_the_store(reopen):
    store = reopen()
    store.add_tier(Tier("words"))
    store.add_tier(
        Tier("phones", parent="words", stereotype=TierStereotype.INCLUDED_IN)
    )
    with pytest.raises(TierInUseError, match="phones"):
        store.remove_tier("words")
    assert store.get_tier("words") is not None
