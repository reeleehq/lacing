"""Tests for lacing.artifact_store."""

from __future__ import annotations

import hashlib
import os
import stat
import threading
from pathlib import Path

import pytest
from pydantic import BaseModel

from lacing import Artifact, ArtifactStore, hash_bytes


def _artifact(data: bytes = b"png-bytes", kind: str = "image") -> Artifact:
    return Artifact.from_bytes(
        data,
        kind=kind,
        was_generated_by="agent:test",
        was_attributed_to="user:test",
    )


# -- in-memory catalog --------------------------------------------------------


def test_in_memory_save_and_get():
    store = ArtifactStore.in_memory()
    art = _artifact()
    returned = store.save(art.asset_id, art)
    assert returned is None  # a catalog-only save reports no content hash
    assert store[art.asset_id] == art


def test_mapping_surface():
    store = ArtifactStore.in_memory()
    a, b = _artifact(b"one"), _artifact(b"two")
    store.save(a.asset_id, a)
    store.save(b.asset_id, b)
    assert len(store) == 2
    assert a.asset_id in store
    assert set(store) == {a.asset_id, b.asset_id}
    assert store.get("missing") is None
    assert store.get(a.asset_id) == a


def test_index_returns_whole_catalog_as_a_copy():
    store = ArtifactStore.in_memory()
    a = _artifact()
    store.save(a.asset_id, a)
    idx = store.index()
    assert idx == {a.asset_id: a}
    # index() is a snapshot copy: mutating it must not touch the store
    idx.clear()
    assert len(store) == 1


def test_save_is_idempotent_on_id():
    store = ArtifactStore.in_memory()
    a = _artifact()
    store.save(a.asset_id, a)
    store.save(a.asset_id, a)
    assert len(store) == 1


def test_delete_and_clear():
    store = ArtifactStore.in_memory()
    a = _artifact()
    store.save(a.asset_id, a)
    del store[a.asset_id]
    assert a.asset_id not in store
    store.save(a.asset_id, a)
    store.clear()
    assert len(store) == 0


def test_missing_key_raises_keyerror():
    store = ArtifactStore.in_memory()
    with pytest.raises(KeyError):
        _ = store["nope"]


# -- blobs --------------------------------------------------------------------


def test_blob_put_get_has():
    store = ArtifactStore.in_memory()
    data = b"some heavy bytes"
    content_hash = store.put_blob(data)
    assert content_hash == hash_bytes(data)
    assert store.get_blob(content_hash) == data
    assert store.has_blob(content_hash)


def test_save_with_data_writes_blob_and_catalog():
    store = ArtifactStore.in_memory()
    art = _artifact(b"video", kind="video")
    data = b"the-actual-video-bytes"
    content_hash = store.save(art.asset_id, art, data=data)
    assert content_hash == hash_bytes(data)
    assert store.get_blob(content_hash) == data
    assert store[art.asset_id] == art


def test_get_blob_missing_returns_none():
    store = ArtifactStore.in_memory()
    assert store.get_blob("0" * 64) is None
    assert store.has_blob("0" * 64) is False


# -- streaming + path access (Stage 2 heavy-media seams) ---------------------


def test_put_blob_stream_hashes_and_stores():
    store = ArtifactStore.in_memory()
    data = b"hello-streaming-world"
    chunks = [data[:5], data[5:11], data[11:]]
    content_hash = store.put_blob_stream(chunks)
    assert content_hash == hash_bytes(data)
    assert store.get_blob(content_hash) == data


def test_put_blob_stream_handles_empty():
    store = ArtifactStore.in_memory()
    content_hash = store.put_blob_stream(iter(()))
    assert content_hash == hash_bytes(b"")
    assert store.get_blob(content_hash) == b""


def test_put_blob_stream_is_idempotent_on_content():
    store = ArtifactStore.in_memory()
    data = b"identical-bytes"
    h1 = store.put_blob_stream([data])
    h2 = store.put_blob_stream([data[:7], data[7:]])
    assert h1 == h2 == hash_bytes(data)


def test_put_blob_stream_raises_without_blob_store():
    store = ArtifactStore(catalog={})
    with pytest.raises(RuntimeError):
        store.put_blob_stream([b"bytes"])


def test_iter_blob_yields_expected_chunks():
    store = ArtifactStore.in_memory()
    data = b"x" * 1000
    content_hash = store.put_blob(data)
    chunks = list(store.iter_blob(content_hash, chunk_size=300))
    # 300 + 300 + 300 + 100
    assert [len(c) for c in chunks] == [300, 300, 300, 100]
    assert b"".join(chunks) == data


def test_iter_blob_raises_keyerror_for_missing():
    store = ArtifactStore.in_memory()
    with pytest.raises(KeyError):
        list(store.iter_blob("0" * 64))


def test_iter_blob_on_catalog_only_store_raises_keyerror():
    # No blob store at all -> the hash is "missing", same surface.
    store = ArtifactStore(catalog={})
    with pytest.raises(KeyError):
        list(store.iter_blob("0" * 64))


def test_blob_path_returns_none_for_in_memory_backend():
    store = ArtifactStore.in_memory()
    data = b"in-memory-bytes"
    content_hash = store.put_blob(data)
    # dict has no rootdir -> no local path
    assert store.blob_path(content_hash) is None


def test_blob_path_returns_none_when_no_blob_store():
    store = ArtifactStore(catalog={})
    assert store.blob_path("0" * 64) is None


def test_blob_path_returns_path_for_filesystem_backend(tmp_path: Path):
    root = tmp_path / "artifacts"
    store = ArtifactStore.from_directory(root)
    data = b"on-disk-bytes"
    content_hash = store.put_blob(data)
    path = store.blob_path(content_hash)
    assert path is not None
    assert path.is_file()
    assert path.read_bytes() == data


def test_blob_path_returns_none_for_missing_blob(tmp_path: Path):
    root = tmp_path / "artifacts"
    store = ArtifactStore.from_directory(root)
    # An untouched store has the rootdir but nothing in it.
    assert store.blob_path("0" * 64) is None


def test_from_directory_blob_delete_func_is_the_blob_stores_delete_policy(
    tmp_path: Path,
):
    removed = []

    def remove(path: str) -> None:
        removed.append(path)
        os.remove(path)

    store = ArtifactStore.from_directory(tmp_path / "a", blob_delete_func=remove)
    content_hash = store.put_blob(b"derived")
    path = store.blob_path(content_hash)
    store.delete_blob(content_hash)
    assert len(removed) == 1 and removed[0].endswith(content_hash)
    assert not path.exists()  # freed, not moved to the OS trash


def test_from_directory_catalog_delete_func_is_the_catalogs_delete_policy(
    tmp_path: Path,
):
    removed = []

    def remove(path: str) -> None:
        removed.append(path)
        os.remove(path)

    store = ArtifactStore.from_directory(tmp_path / "a", catalog_delete_func=remove)
    store.save("rec", _artifact())
    path = tmp_path / "a" / "catalog" / "rec.json"
    assert path.exists()
    del store.catalog["rec"]
    assert len(removed) == 1 and removed[0].endswith("rec.json")
    assert not path.exists()  # final, not moved to the OS trash


# -- from_directory(create=False): nothing on disk until a write (lacing#155) --


def _tree(root: Path) -> list[str]:
    return (
        sorted(str(p.relative_to(root)) for p in root.rglob("*"))
        if root.exists()
        else []
    )


def test_a_lazy_store_creates_nothing_and_reads_as_empty(tmp_path: Path):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=False)
    missing = "0" * 64
    assert list(store) == [] and len(store) == 0 and "rec" not in store
    assert store.index() == {} and store.count_refs(missing) == 0
    assert list(store.iter_blobs()) == [] and store.interrupted_writes() == []
    assert not store.has_blob(missing) and store.blob_path(missing) is None
    assert store.get_blob(missing) is None and store.blob_location(missing) is None
    with pytest.raises(KeyError):
        store["rec"]
    assert not root.exists()  # not even the root, after every read


def test_a_lazy_stores_first_save_lays_out_what_it_needs(tmp_path: Path):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=False)
    art = _artifact()
    content_hash = store.save(art.asset_id, art, data=b"png-bytes")
    assert _tree(root) == [
        "blobs",
        f"blobs/{content_hash}",
        "catalog",
        f"catalog/{art.asset_id}.json",
    ]
    reopened = ArtifactStore.from_directory(root, create=False)
    assert reopened[art.asset_id] == art
    assert reopened.get_blob(content_hash) == b"png-bytes"
    assert reopened.count_refs(content_hash) == 1


@pytest.mark.parametrize(
    "write, made",
    [
        (lambda s: s.save("rec", _artifact()), "catalog"),
        (lambda s: s.put_blob(b"bytes"), "blobs"),
        (lambda s: s.put_blob_stream([b"by", b"tes"]), "blobs"),
    ],
)
def test_a_lazy_store_makes_only_the_folder_a_write_needs(tmp_path: Path, write, made):
    root = tmp_path / "x"
    write(ArtifactStore.from_directory(root, create=False))
    assert [p.name for p in root.iterdir()] == [made]


def _failing_chunks():
    yield b"part"
    raise RuntimeError("source died mid-stream")


@pytest.mark.parametrize(
    "write",
    [
        lambda s: s.put_blob_stream(_failing_chunks()),
        lambda s: s.put_blob_stream([b"a", "not bytes"]),
        lambda s: s.save("../escapes", _artifact()),
        lambda s: s.save("dir/", _artifact()),
    ],
)
def test_a_lazy_stores_failed_write_leaves_nothing_behind(tmp_path: Path, write):
    root = tmp_path / "x"
    with pytest.raises(Exception):
        write(ArtifactStore.from_directory(root, create=False))
    assert not root.exists()


def test_a_failed_write_keeps_the_folders_it_did_not_make(tmp_path: Path):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=False)
    (root / "blobs").mkdir(parents=True)  # empty, but not the write's to remove
    with pytest.raises(RuntimeError):
        store.put_blob_stream(_failing_chunks())
    assert _tree(root) == ["blobs"]


def test_a_lazy_store_reads_and_deletes_like_an_empty_one(tmp_path: Path):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=False)
    missing = "0" * 64
    assert store.get("rec") is None and store.pop("rec", None) is None
    with pytest.raises(KeyError):
        list(store.iter_blob(missing))
    store.clear()
    assert not root.exists()


def test_from_directory_creates_both_folders_by_default(tmp_path: Path):
    ArtifactStore.from_directory(tmp_path / "x")
    assert _tree(tmp_path / "x") == ["blobs", "catalog"]


# -- blob reads: containment (lacing#50) --------------------------------------
#
# ``from_directory(root)`` keeps blobs in ``root / "blobs"``, so an escaping
# key must climb out of *that* directory. Each test first asserts the secret
# is genuinely reachable by the raw join (``_reachable``), so a test cannot
# pass vacuously by pointing at a file that does not exist.


def _store_and_secret(tmp_path: Path):
    store = ArtifactStore.from_directory(tmp_path / "artifacts")
    blob_dir = Path(store.blobs.rootdir)
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"do not serve me")
    return store, blob_dir, secret


def _reachable(blob_dir: Path, key: str) -> bool:
    return (blob_dir / key).is_file()


def _assert_refused_everywhere(store: ArtifactStore, key: str):
    assert store.blob_path(key) is None
    assert store.has_blob(key) is False
    assert store.get_blob(key) is None
    assert store.blob_location(key) is None
    with pytest.raises(KeyError):
        b"".join(store.iter_blob(key))


def test_blob_reads_refuse_relative_traversal(tmp_path: Path):
    store, blob_dir, _ = _store_and_secret(tmp_path)
    key = "../../secret.txt"
    assert _reachable(blob_dir, key)
    _assert_refused_everywhere(store, key)


def test_blob_reads_refuse_absolute_path(tmp_path: Path):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    key = str(secret)
    assert _reachable(blob_dir, key)
    _assert_refused_everywhere(store, key)


def test_blob_reads_refuse_symlink_escaping_root(tmp_path: Path):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    key = "0" * 64
    (blob_dir / key).symlink_to(secret)
    assert _reachable(blob_dir, key)
    _assert_refused_everywhere(store, key)


def test_blob_reads_refuse_sibling_dir_sharing_the_root_prefix(tmp_path: Path):
    # ``<root>-evil`` string-prefix-matches ``<root>`` but is not inside it.
    store, blob_dir, _ = _store_and_secret(tmp_path)
    evil = blob_dir.parent / (blob_dir.name + "-evil")
    evil.mkdir()
    (evil / "x").write_bytes(b"evil")
    key = f"../{evil.name}/x"
    assert _reachable(blob_dir, key)
    _assert_refused_everywhere(store, key)


@pytest.mark.parametrize("key", ["", ".", "..", "a\x00b"])
def test_blob_reads_refuse_degenerate_keys_without_raising(tmp_path: Path, key):
    store, _, _ = _store_and_secret(tmp_path)
    _assert_refused_everywhere(store, key)


def test_blob_reads_still_serve_legitimate_blob(tmp_path: Path):
    store, _, _ = _store_and_secret(tmp_path)
    data = b"legit-bytes"
    content_hash = store.put_blob(data)
    path = store.blob_path(content_hash)
    assert path is not None and path.read_bytes() == data
    assert store.has_blob(content_hash)
    assert store.get_blob(content_hash) == data
    assert b"".join(store.iter_blob(content_hash)) == data
    assert store.blob_location(content_hash) == path


def test_blob_reads_serve_nested_and_in_root_symlinked_keys(tmp_path: Path):
    # Containment must not break keys that stay inside the root: a nested key
    # (an injected backend that shards by prefix) and an in-root symlink.
    store, blob_dir, _ = _store_and_secret(tmp_path)
    (blob_dir / "ab").mkdir()
    (blob_dir / "ab" / "cdef").write_bytes(b"nested")
    (blob_dir / "alias").symlink_to(blob_dir / "ab" / "cdef")
    for key in ("ab/cdef", "ab/../ab/cdef", "alias"):
        assert store.has_blob(key), key
        assert store.get_blob(key) == b"nested", key
        assert store.blob_path(key) == (blob_dir / "ab" / "cdef").resolve(), key


def test_blob_reads_on_dict_backend_are_not_filtered(tmp_path: Path):
    # No rootdir, no filesystem to escape: keys are opaque and pass through.
    store = ArtifactStore(catalog={}, blobs={"../odd": b"x"})
    assert store.has_blob("../odd")
    assert store.get_blob("../odd") == b"x"


# -- blob reads: check-then-open race (lacing#50, second round) ---------------
#
# The containment check resolves the key; the read then opens it. An attacker
# who can write into the blob directory can swap the checked entry for a
# symlink in between. These tests hit that window deterministically: they
# wrap the check so the swap happens right after it has passed.

_needs_openat = pytest.mark.skipif(
    not (getattr(os, "O_NOFOLLOW", 0) and os.open in os.supports_dir_fd),
    reason="no openat/O_NOFOLLOW on this OS (Windows): the race window stays open",
)


def _swap_after_check(monkeypatch, swap):
    from lacing import artifact_store

    real_check = artifact_store._resolve_within

    def check_then_swap(rootdir, key):
        resolved = real_check(rootdir, key)
        swap()
        return resolved

    monkeypatch.setattr(artifact_store, "_resolve_within", check_then_swap)


@_needs_openat
def test_blob_reads_refuse_symlink_swapped_in_after_the_check(
    tmp_path: Path, monkeypatch
):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    key = "ab" * 32
    (blob_dir / key).write_bytes(b"benign")

    def swap():
        link = blob_dir / ".swap"
        if not link.is_symlink():
            link.symlink_to(secret)
        os.replace(link, blob_dir / key)

    _swap_after_check(monkeypatch, swap)
    assert _reachable(blob_dir, key)  # the raw join now leads to the secret
    _assert_refused_everywhere(store, key)


@_needs_openat
def test_blob_reads_refuse_directory_swapped_for_symlink_after_the_check(
    tmp_path: Path, monkeypatch
):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    (blob_dir / "ab").mkdir()
    (blob_dir / "ab" / "secret.txt").write_bytes(b"benign")

    def swap():
        if not (blob_dir / "ab").is_symlink():
            (blob_dir / "ab").rename(blob_dir / ".ab-old")
            (blob_dir / "ab").symlink_to(secret.parent, target_is_directory=True)

    _swap_after_check(monkeypatch, swap)
    key = "ab/secret.txt"
    _assert_refused_everywhere(store, key)
    assert _reachable(blob_dir, key)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs on this OS")
def test_blob_reads_refuse_fifo_without_blocking(tmp_path: Path):
    # Opening a FIFO for reading blocks until a writer appears; a FIFO planted
    # under a blob's name must read as absent, not hang the server.
    store, blob_dir, _ = _store_and_secret(tmp_path)
    key = "cd" * 32
    os.mkfifo(blob_dir / key)
    done = threading.Event()

    def read_all():
        _assert_refused_everywhere(store, key)
        done.set()

    threading.Thread(target=read_all, daemon=True).start()
    assert done.wait(timeout=10), "blob read blocked on a FIFO"


def test_blob_reads_refuse_directory_key(tmp_path: Path):
    store, blob_dir, _ = _store_and_secret(tmp_path)
    (blob_dir / "somedir").mkdir()
    _assert_refused_everywhere(store, "somedir")


def test_blob_reads_serve_through_a_symlinked_root(tmp_path: Path):
    # The store's own directory may itself be a symlink (e.g. a mounted volume).
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "linked").symlink_to(real, target_is_directory=True)
    store = ArtifactStore.from_directory(tmp_path / "linked")
    content_hash = store.put_blob(b"via-link")
    assert store.has_blob(content_hash)
    assert store.get_blob(content_hash) == b"via-link"
    assert store.blob_path(content_hash).read_bytes() == b"via-link"


# -- blob_location: the generalized servable-location probe -------------------


def test_blob_location_returns_path_for_filesystem_backend(tmp_path: Path):
    store = ArtifactStore.from_directory(tmp_path / "artifacts")
    content_hash = store.put_blob(b"on-disk")
    location = store.blob_location(content_hash)
    assert isinstance(location, Path)
    assert location.read_bytes() == b"on-disk"


def test_blob_location_returns_none_for_in_memory_and_missing():
    store = ArtifactStore.in_memory()
    content_hash = store.put_blob(b"x")
    assert store.blob_location(content_hash) is None  # dict: no path, no url
    assert store.blob_location("0" * 64) is None  # missing blob


def test_blob_location_returns_presigned_url_when_backend_supports_it():
    """An object-store backend exposing ``url_for(key)`` → a URL string the
    HTTP layer 302-redirects to (S3/R2 presigned-URL serving path)."""

    class _S3ish(dict):
        def url_for(self, key: str) -> str:
            return f"https://bucket.example/{key}?sig=abc"

    store = ArtifactStore(catalog={}, blobs=_S3ish())
    content_hash = store.put_blob(b"video-bytes")
    location = store.blob_location(content_hash)
    assert location == f"https://bucket.example/{content_hash}?sig=abc"
    # A missing blob still returns None even with url_for present.
    assert store.blob_location("0" * 64) is None


# -- catalog-only store (the Stage-1 shape: no blob store) --------------------


def test_catalog_only_save_works_but_rejects_bytes():
    store = ArtifactStore(catalog={})  # blobs is None
    art = _artifact()
    store.save(art.asset_id, art)  # metadata-only save is fine
    assert store[art.asset_id] == art
    # a save carrying bytes must fail loudly, never silently drop them
    with pytest.raises(RuntimeError):
        store.save(art.asset_id, art, data=b"bytes")


def test_catalog_only_blob_methods_are_safe():
    store = ArtifactStore(catalog={})
    assert store.get_blob("0" * 64) is None
    assert store.has_blob("0" * 64) is False
    with pytest.raises(RuntimeError):
        store.put_blob(b"bytes")


# -- catalog ids: containment (lacing#55) --------------------------------------
#
# ``from_directory`` files each record as ``catalog/<id>.json``. An id must not
# be a path out of ``catalog/``: not for writes, reads, deletes or ``in``.


def _catalog_store(tmp_path: Path):
    store = ArtifactStore.from_directory(tmp_path / "artifacts")
    return store, tmp_path / "artifacts" / "catalog"


_ESCAPING_IDS = [
    "../../pwned",  # relative traversal
    "../catalog-evil/pwned",  # sibling sharing the root's name as a prefix
    "a\x00b",  # NUL
]


@pytest.mark.parametrize("artifact_id", _ESCAPING_IDS)
def test_catalog_refuses_escaping_ids_on_save(tmp_path: Path, artifact_id):
    store, _ = _catalog_store(tmp_path)
    (tmp_path / "artifacts" / "catalog-evil").mkdir()
    with pytest.raises(KeyError):
        store.save(artifact_id, _artifact())
    assert list(tmp_path.rglob("pwned*")) == []  # nothing written anywhere
    assert list(store) == []


def test_catalog_refuses_absolute_ids(tmp_path: Path):
    store, _ = _catalog_store(tmp_path)
    target = tmp_path / "abs"
    with pytest.raises(KeyError):
        store.save(str(target), _artifact())
    assert not (tmp_path / "abs.json").exists()


def test_catalog_refuses_escaping_ids_on_read_and_delete(tmp_path: Path):
    store, _ = _catalog_store(tmp_path)
    outside = tmp_path / "victim.json"
    outside.write_text(_artifact().model_dump_json())  # parses as a record
    for artifact_id in ("../../victim", str(tmp_path / "victim")):
        assert artifact_id not in store
        assert artifact_id not in store.catalog
        assert store.get(artifact_id) is None
        with pytest.raises(KeyError):
            store[artifact_id]
        with pytest.raises(KeyError):
            del store[artifact_id]
    assert outside.exists()


def test_catalog_refuses_symlinks_escaping_the_catalog(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "leak.json").write_text(_artifact(b"leak").model_dump_json())
    (catalog_dir / "linkdir").symlink_to(outside)
    (catalog_dir / "linkfile.json").symlink_to(outside / "leak.json")

    assert list(store) == []  # listing does not follow either link out
    for artifact_id in ("linkdir/leak", "linkfile"):
        assert artifact_id not in store
        with pytest.raises(KeyError):
            store[artifact_id]
        with pytest.raises(KeyError):
            store.save(artifact_id, _artifact())
        with pytest.raises(KeyError):
            del store[artifact_id]
    assert (outside / "leak.json").read_text().startswith("{")


def test_catalog_keeps_ids_that_stay_inside(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    art = _artifact()
    (catalog_dir / "nested").mkdir()
    for artifact_id in ("art-image-abc_123", "with.dots", "nested/deeper"):
        store.save(artifact_id, art)
        assert artifact_id in store
        assert store[artifact_id] == art
    assert sorted(store) == sorted(
        ["art-image-abc_123", "with.dots", os.path.join("nested", "deeper")]
    )
    del store["nested/deeper"]
    assert "nested/deeper" not in store
    assert len(store) == 2


def test_catalog_refuses_dotdot_segments_instead_of_aliasing(tmp_path: Path):
    # "n/../b" would normalise to "b" and overwrite that record: refused.
    store, _ = _catalog_store(tmp_path)
    original = _artifact(b"b")
    store.save("b", original)
    with pytest.raises(KeyError):
        store.save("n/../b", _artifact(b"other"))
    assert "n/../b" not in store
    assert store["b"] == original


def test_catalog_refuses_parent_escaping_even_if_target_points_back(tmp_path: Path):
    # "linkdir/b" resolves back inside, but acting on that *name* would touch
    # a file in the outside directory.
    store, catalog_dir = _catalog_store(tmp_path)
    store.save("inside", _artifact())
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "b.json").symlink_to(catalog_dir / "inside.json")
    (catalog_dir / "linkdir").symlink_to(outside)
    with pytest.raises(KeyError):
        del store["linkdir/b"]
    with pytest.raises(KeyError):
        store.save("linkdir/b", _artifact(b"x"))
    assert (outside / "b.json").is_symlink()


def test_catalog_delete_of_in_root_symlink_removes_the_link_only(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    target = _artifact(b"target")
    store.save("b", target)
    (catalog_dir / "a.json").symlink_to(catalog_dir / "b.json")
    assert store["a"] == target
    del store["a"]
    assert not (catalog_dir / "a.json").is_symlink()
    assert store["b"] == target


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs on this OS")
def test_catalog_refuses_to_write_over_a_fifo(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    os.mkfifo(catalog_dir / "fifo.json")
    with pytest.raises(KeyError):
        store.save("fifo", _artifact())  # would otherwise block forever


def test_catalog_refuses_absolute_ids_even_inside_the_root(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    (catalog_dir / "sub").mkdir()
    store.save("sub/x", _artifact())
    absolute = str(catalog_dir / "sub" / "x")
    assert absolute not in store
    with pytest.raises(KeyError):
        del store[absolute]
    assert "sub/x" in store


def test_catalog_over_long_id_is_a_key_error(tmp_path: Path):
    store, _ = _catalog_store(tmp_path)
    with pytest.raises(KeyError):
        store.save("x" * 300, _artifact())


# -- blob delete and listing: containment (lacing#55) --------------------------


def test_delete_blob_removes_a_stored_blob(tmp_path: Path):
    store, _, _ = _store_and_secret(tmp_path)
    content_hash = store.put_blob(b"to be deleted")
    store.delete_blob(content_hash)
    assert not store.has_blob(content_hash)
    with pytest.raises(KeyError):
        store.delete_blob(content_hash)  # already gone


@pytest.mark.parametrize(
    "key_of",
    [
        lambda blob_dir, secret: "../../secret.txt",
        lambda blob_dir, secret: str(secret),
        lambda blob_dir, secret: "a\x00b",
    ],
    ids=["relative", "absolute", "nul"],
)
def test_delete_blob_refuses_escaping_keys(tmp_path: Path, key_of):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    with pytest.raises(KeyError):
        store.delete_blob(key_of(blob_dir, secret))
    assert secret.read_bytes() == b"do not serve me"


def test_delete_blob_refuses_symlinks_escaping_root(tmp_path: Path):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    (blob_dir / ("0" * 64)).symlink_to(secret)
    (blob_dir / "linkdir").symlink_to(secret.parent)
    for key in ("0" * 64, f"linkdir/{secret.name}"):
        assert _reachable(blob_dir, key)
        with pytest.raises(KeyError):
            store.delete_blob(key)
    assert secret.read_bytes() == b"do not serve me"


def test_delete_blob_of_in_root_alias_keeps_the_blob(tmp_path: Path):
    store, blob_dir, _ = _store_and_secret(tmp_path)
    content_hash = store.put_blob(b"keep me")
    (blob_dir / "alias").symlink_to(blob_dir / content_hash)
    store.delete_blob("alias")
    assert not (blob_dir / "alias").is_symlink()
    assert store.get_blob(content_hash) == b"keep me"


def test_iter_blobs_lists_only_contained_blobs(tmp_path: Path):
    store, blob_dir, secret = _store_and_secret(tmp_path)
    content_hash = store.put_blob(b"legit")
    (blob_dir / ("0" * 64)).symlink_to(secret)  # escaping file link
    (blob_dir / "linkdir").symlink_to(secret.parent)  # escaping dir link
    (blob_dir / "loop").symlink_to(blob_dir)  # a cycle must not hang
    (blob_dir / ".blob-inflight.part").write_bytes(b"partial")  # spool file
    assert list(store.iter_blobs()) == [content_hash]
    assert all(store.has_blob(key) for key in store.iter_blobs())


def test_blob_delete_and_listing_on_other_backends(tmp_path: Path):
    store = ArtifactStore(catalog={}, blobs={"../odd": b"x", "h": b"y"})
    assert sorted(store.iter_blobs()) == ["../odd", "h"]  # opaque keys
    store.delete_blob("../odd")
    assert list(store.iter_blobs()) == ["h"]
    with pytest.raises(KeyError):
        store.delete_blob("missing")

    catalog_only = ArtifactStore(catalog={})
    assert list(catalog_only.iter_blobs()) == []
    with pytest.raises(KeyError):
        catalog_only.delete_blob("h")


# -- filesystem persistence ---------------------------------------------------


def test_from_directory_creates_layout(tmp_path: Path):
    root = tmp_path / "artifacts"
    ArtifactStore.from_directory(root)
    assert (root / "catalog").is_dir()
    assert (root / "blobs").is_dir()


def test_from_directory_persists_across_reopen(tmp_path: Path):
    root = tmp_path / "artifacts"
    store = ArtifactStore.from_directory(root)
    art = _artifact(b"persist-me")
    store.save(art.asset_id, art)

    reopened = ArtifactStore.from_directory(root)
    assert len(reopened) == 1
    assert reopened[art.asset_id] == art


def test_from_directory_blob_persists_across_reopen(tmp_path: Path):
    root = tmp_path / "artifacts"
    store = ArtifactStore.from_directory(root)
    data = b"heavy-bytes-on-disk"
    content_hash = store.put_blob(data)

    reopened = ArtifactStore.from_directory(root)
    assert reopened.get_blob(content_hash) == data


def test_from_directory_ignores_stray_non_json_files(tmp_path: Path):
    root = tmp_path / "artifacts"
    store = ArtifactStore.from_directory(root)
    art = _artifact()
    store.save(art.asset_id, art)
    # a stray file (e.g. a macOS .DS_Store) in catalog/ must not break iteration
    (root / "catalog" / ".DS_Store").write_bytes(b"junk")

    reopened = ArtifactStore.from_directory(root)
    assert set(reopened) == {art.asset_id}


# -- generic over the record type --------------------------------------------


class _CustomRecord(BaseModel):
    """A non-Artifact record, to prove the store does not assume Artifact."""

    id: str
    kind: str
    url: str
    content_hash: str | None = None


def test_store_is_generic_over_record_type(tmp_path: Path):
    """Identity is an explicit string id and the record schema is the caller's.

    This is a locked design decision: the catalog key is an opaque id (not
    assumed to be a content hash) and any pydantic model can be the record —
    so a consumer like ``reelee`` files artifacts under their own opaque ids
    with their own record schema.
    """
    root = tmp_path / "artifacts"
    store = ArtifactStore.from_directory(root, record_type=_CustomRecord)
    rec = _CustomRecord(id="art-image-abc123", kind="image", url="https://x/i.png")
    store.save(rec.id, rec)

    reopened = ArtifactStore.from_directory(root, record_type=_CustomRecord)
    got = reopened[rec.id]
    assert isinstance(got, _CustomRecord)
    assert got == rec
    assert got.content_hash is None


class TestStreamingBlobWrites:
    """lacing#25: spool + hash-while-streaming + atomic rename."""

    def test_streaming_peaks_at_chunk_size_not_twice_the_payload(self, tmp_path):
        import tracemalloc

        store = ArtifactStore.from_directory(tmp_path / "store")
        payload_mb = 8
        chunk = b"x" * 1024

        tracemalloc.start()
        content_hash = store.put_blob_stream(chunk for _ in range(payload_mb * 1024))
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        assert store.get_blob(content_hash) is not None
        # The buffered implementation peaked at ~2x payload (16 MB here);
        # spooling must stay well under half the payload.
        assert peak < payload_mb * 1024 * 1024 / 2

    def test_no_partial_blob_is_ever_observable_under_a_content_address(self, tmp_path):
        import re

        blob_dir = tmp_path / "store" / "blobs"
        store = ArtifactStore.from_directory(tmp_path / "store")
        observed: list[list[str]] = []

        def chunks():
            for i in range(3):
                yield f"part-{i}".encode()
                if blob_dir.exists():
                    observed.append(
                        [
                            p.name
                            for p in blob_dir.iterdir()
                            if re.fullmatch(r"[0-9a-f]{64}", p.name)
                        ]
                    )

        content_hash = store.put_blob_stream(chunks())

        assert all(names == [] for names in observed)  # nothing mid-write
        assert store.has_blob(content_hash)
        leftovers = [p for p in blob_dir.iterdir() if p.name.endswith(".part")]
        assert leftovers == []

    def test_a_failed_stream_leaves_nothing_behind(self, tmp_path):
        blob_dir = tmp_path / "store" / "blobs"
        store = ArtifactStore.from_directory(tmp_path / "store")

        def explodes():
            yield b"some bytes"
            raise RuntimeError("upstream died mid-download")

        with pytest.raises(RuntimeError, match="mid-download"):
            store.put_blob_stream(explodes())

        assert list(blob_dir.iterdir()) == [] if blob_dir.exists() else True

    def test_put_blob_rides_the_same_atomic_path(self, tmp_path):
        store = ArtifactStore.from_directory(tmp_path / "store")

        content_hash = store.put_blob(b"tiny")

        assert store.get_blob(content_hash) == b"tiny"
        assert store.blob_path(content_hash).exists()

    def test_the_in_memory_fallback_still_round_trips(self):
        store = ArtifactStore.in_memory()

        content_hash = store.put_blob_stream((b"a", b"b", b"c"))

        assert store.get_blob(content_hash) == b"abc"


def test_catalog_save_creates_missing_parent_of_nested_id(tmp_path: Path):
    # lacing#84: dol's Files does not mkdir parents; the store must.
    store, catalog_dir = _catalog_store(tmp_path)
    art = _artifact()
    store.save("n/deeper/x", art)
    assert (catalog_dir / "n" / "deeper" / "x.json").is_file()
    assert store["n/deeper/x"] == art


def test_catalog_nested_id_is_listed(tmp_path: Path):
    store, _ = _catalog_store(tmp_path)
    store.save("n/deeper/x", _artifact())
    assert os.path.join("n", "deeper", "x") in list(store)


def test_catalog_failed_nested_write_leaves_no_directory_and_raises_keyerror(
    tmp_path: Path,
):
    store, catalog_dir = _catalog_store(tmp_path)
    for artifact_id in ("d1/" + "a" * 300 + "/x", "d2/" + "a" * 300):
        with pytest.raises(KeyError):
            store.save(artifact_id, _artifact())
    assert not (catalog_dir / "d1").exists()
    assert not (catalog_dir / "d2").exists()


def test_catalog_refuses_id_ending_in_separator(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    with pytest.raises(KeyError):
        store.save("d4/", _artifact())
    assert "d4/" not in store
    assert not (catalog_dir / "d4").exists()


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_catalog_symlinked_dir_out_of_root_creates_nothing_outside(tmp_path: Path):
    store, catalog_dir = _catalog_store(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (catalog_dir / "ln").symlink_to(outside, target_is_directory=True)
    with pytest.raises(KeyError):
        store.save("ln/sub/x", _artifact())
    assert list(outside.iterdir()) == []


# --- interrupted writes (lacing#104) -------------------------------------------

_KILLED_MID_WRITE = """
import os, sys
from lacing import ArtifactStore

store = ArtifactStore.from_directory(sys.argv[1])

def chunks():
    yield b"half of a video"
    os._exit(0)  # dies mid-write: no exception, no cleanup, like SIGKILL

store.put_blob_stream(chunks())
"""


def test_a_write_killed_mid_way_leaves_a_file_interrupted_writes_lists(tmp_path):
    import subprocess
    import sys

    root = tmp_path / "store"
    subprocess.run(
        [sys.executable, "-c", _KILLED_MID_WRITE, str(root)],
        check=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    store = ArtifactStore.from_directory(root)
    [left] = store.interrupted_writes()
    assert left.parent == root / "blobs"
    assert left.is_file()  # its bytes may not have been flushed: a kill's state
    assert list(store.iter_blobs()) == []  # never a key


def test_interrupted_writes_are_absolute_for_a_relative_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    store = ArtifactStore.from_directory("rel")
    (tmp_path / "rel" / "blobs" / ".blob-abc.part").write_bytes(b"x")
    [left] = store.interrupted_writes()
    assert left.is_absolute() and left.is_file()


def test_completed_and_failed_writes_leave_nothing(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    store.put_blob(b"whole")

    def failing():
        yield b"part"
        raise RuntimeError("upstream broke")

    with pytest.raises(RuntimeError):
        store.put_blob_stream(failing())
    assert store.interrupted_writes() == []


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_interrupted_writes_lists_only_regular_spool_files(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    blobs = tmp_path / "blobs"
    (blobs / ".blob-abc.part").write_bytes(b"x")
    (blobs / ".blob-dir.part").mkdir()
    (blobs / ".blob-link.part").symlink_to(tmp_path / "elsewhere")
    (blobs / ".other.tmp").write_bytes(b"x")
    (blobs / "blob-abc.part").write_bytes(b"x")
    assert [p.name for p in store.interrupted_writes()] == [".blob-abc.part"]


def test_interrupted_writes_lists_dols_temp_name_too(tmp_path):
    """Blobs now stage under dol's temp name; the older ``.blob-*.part`` is still listed."""
    store = ArtifactStore.from_directory(tmp_path)
    blobs = tmp_path / "blobs"
    (blobs / ".0123abcd.deadbeef.tmp").write_bytes(b"x")
    (blobs / ".blob-old.part").write_bytes(b"x")
    assert sorted(p.name for p in store.interrupted_writes()) == [
        ".0123abcd.deadbeef.tmp",
        ".blob-old.part",
    ]


def test_a_blob_is_private_and_an_identical_one_is_kept(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    content_hash = store.put_blob_stream(iter([b"he", b"llo"]))
    path = tmp_path / "blobs" / content_hash
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    before = path.stat().st_ino
    assert store.put_blob_stream(iter([b"hello"])) == content_hash
    assert path.stat().st_ino == before  # same size, same name: kept, not replaced
    assert not [p for p in (tmp_path / "blobs").iterdir() if p.name.startswith(".")]


def test_interrupted_writes_raises_when_a_root_cannot_be_listed(tmp_path):
    """Nothing known means nothing to delete: a root that exists but cannot be
    listed raises rather than reporting no interrupted writes."""
    import shutil

    store = ArtifactStore.from_directory(tmp_path)
    blobs = Path(store.blobs.rootdir)
    shutil.rmtree(blobs, ignore_errors=True)
    blobs.write_bytes(b"")  # the blob root is a file
    with pytest.raises(OSError):
        store.interrupted_writes()


def test_interrupted_writes_is_empty_off_the_filesystem():
    assert ArtifactStore.in_memory().interrupted_writes() == []
    assert ArtifactStore(catalog={}).interrupted_writes() == []


# --- atomic catalog saves (lacing#118) -----------------------------------------

_KILLED_MID_SAVE = """
import os, sys
import dol.atomic
from lacing import Artifact, ArtifactStore

store = ArtifactStore.from_directory(sys.argv[1])
art = Artifact.from_bytes(b"v2", kind="text", was_generated_by="user:t",
                          was_attributed_to="u")
dol.atomic.os.replace = lambda *a: os._exit(0)  # dies after the temp is written
store.save("a", art)
"""


def test_a_save_killed_mid_way_keeps_the_old_record(tmp_path):
    import subprocess
    import sys

    root = tmp_path / "store"
    store = ArtifactStore.from_directory(root)
    old = Artifact.from_bytes(
        b"v1", kind="text", was_generated_by="user:t", was_attributed_to="u"
    )
    store.save("a", old)
    subprocess.run(
        [sys.executable, "-c", _KILLED_MID_SAVE, str(root)],
        check=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    assert ArtifactStore.from_directory(root)["a"] == old  # not truncated
    [left] = store.interrupted_writes()
    assert left.parent == (root / "catalog").absolute()
    assert left.name.startswith(".a.json.") and left.name.endswith(".tmp")
    assert list(store) == ["a"]


def test_catalog_saves_leave_no_temp(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    for n in range(3):
        art = Artifact.from_bytes(
            bytes([n]), kind="text", was_generated_by="user:t", was_attributed_to="u"
        )
        store.save(f"dir/a{n}", art)
        store.save(f"dir/a{n}", art)  # overwrite too
    assert store.interrupted_writes() == []
    assert sorted(store) == ["dir/a0", "dir/a1", "dir/a2"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_catalog_temps_are_found_in_folders_but_not_through_symlinks(tmp_path):
    store = ArtifactStore.from_directory(tmp_path / "s")
    catalog = tmp_path / "s" / "catalog"
    (catalog / "dir").mkdir()
    (catalog / "dir" / ".x.json.0123abcd.tmp").write_bytes(b"")
    (catalog / ".y.json.0123abcd.tmp").symlink_to(tmp_path / "elsewhere")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / ".z.json.0123abcd.tmp").write_bytes(b"")
    (catalog / "linked").symlink_to(outside, target_is_directory=True)
    (catalog / "x.json.0123abcd.tmp").write_bytes(b"")  # not hidden: not dol's
    assert [p.name for p in store.interrupted_writes()] == [".x.json.0123abcd.tmp"]


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0, reason="needs POSIX permissions, non-root"
)
def test_an_unreadable_catalog_folder_does_not_hide_the_other_temps(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    (tmp_path / "blobs" / ".blob-x.part").write_bytes(b"")
    locked = tmp_path / "catalog" / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        assert [p.name for p in store.interrupted_writes()] == [".blob-x.part"]
    finally:
        locked.chmod(0o700)


# -- a refused save writes nothing, not even the blob (lacing#160) -----------


@pytest.mark.parametrize("create", [True, False])
@pytest.mark.parametrize("bad_id", ["../x", "d/", "/abs", "a\0b"])
def test_a_refused_id_leaves_no_blob_and_no_folder(tmp_path: Path, create, bad_id):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=create)
    before = _tree(root)
    with pytest.raises(KeyError):
        store.save(bad_id, _artifact(), data=b"png-bytes")
    assert _tree(root) == before
    assert list(store.iter_blobs()) == []


@pytest.mark.parametrize("create", [True, False])
def test_an_unserialisable_record_leaves_no_blob(tmp_path: Path, create):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=create)
    before = _tree(root)
    with pytest.raises(AttributeError):
        store.save("rec", object(), data=b"png-bytes")  # type: ignore[arg-type]
    assert _tree(root) == before


@pytest.mark.parametrize("create", [True, False])
@pytest.mark.parametrize("bad_id", ["z" * 300, "ok/" + "z" * 300])
def test_a_name_too_long_for_the_filesystem_leaves_no_blob(tmp_path, create, bad_id):
    root = tmp_path / "x"
    store = ArtifactStore.from_directory(root, create=create)
    before = _tree(root)
    with pytest.raises(KeyError):
        store.save(bad_id, _artifact(), data=b"png-bytes")
    assert _tree(root) == before


def test_a_catalog_without_check_write_saves_as_before():
    store = ArtifactStore.in_memory()
    art = _artifact()
    assert not hasattr(store.catalog, "check_write")
    assert store.save(art.asset_id, art, data=b"png-bytes") == hash_bytes(b"png-bytes")


# --- verify and repair a blob whose bytes went bad (lacing#232) -----------------


def test_verify_finds_a_same_size_corrupt_blob_and_repair_fixes_it(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    good = store.put_blob(b"bytes that matter")
    bad = store.put_blob(b"zeroed by a power loss")
    blob_file = tmp_path / "blobs" / bad
    blob_file.write_bytes(b"\0" * blob_file.stat().st_size)
    assert store.put_blob(b"zeroed by a power loss") == bad  # a re-put keeps it bad
    assert list(store.verify_blobs()) == [bad]

    blob_file.chmod(0o644)  # so the mode check below tests repair's own
    assert store.repair_blob(bad, b"zeroed by a power loss") is True
    assert store.get_blob(bad) == b"zeroed by a power loss"
    if os.name == "posix":
        assert stat.S_IMODE(blob_file.stat().st_mode) == 0o600
    assert list(store.verify_blobs()) == []
    assert store.repair_blob(good, b"bytes that matter") is False
    assert store.interrupted_writes() == []


def test_repair_refuses_bytes_that_do_not_hash_to_the_name(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    h = store.put_blob(b"right")
    with pytest.raises(ValueError):
        store.repair_blob(h, b"wrong")
    assert store.get_blob(h) == b"right"


def test_repair_puts_back_a_missing_blob(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    h = hashlib.sha256(b"lost").hexdigest()
    assert store.repair_blob(h, b"lost") is True
    assert store.get_blob(h) == b"lost"


@pytest.mark.skipif(os.name != "posix", reason="symlinks")
def test_repair_replaces_a_link_without_writing_through_it(tmp_path):
    """A link under a blob's name to another blob: the other blob is left alone."""
    store = ArtifactStore.from_directory(tmp_path)
    other = store.put_blob(b"the other blob")
    h = hashlib.sha256(b"mine").hexdigest()
    (tmp_path / "blobs" / h).symlink_to(tmp_path / "blobs" / other)
    assert list(store.verify_blobs()) == [h]

    assert store.repair_blob(h, b"mine") is True
    assert not (tmp_path / "blobs" / h).is_symlink()
    assert store.get_blob(h) == b"mine"
    assert store.get_blob(other) == b"the other blob"
    assert list(store.verify_blobs()) == []


def test_verify_skips_a_blob_deleted_before_it_is_hashed(tmp_path, monkeypatch):
    """Missing is not corrupt: a repair loop must not bring back a deleted blob."""
    store = ArtifactStore.from_directory(tmp_path)
    h = store.put_blob(b"about to go")
    listed = list(store.iter_blobs())
    store.delete_blob(h)
    monkeypatch.setattr(store, "iter_blobs", lambda: iter(listed))
    assert list(store.verify_blobs()) == []


@pytest.mark.skipif(os.name != "posix", reason="symlinks")
def test_repair_replaces_a_link_pointing_outside_the_store(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"not yours")
    store = ArtifactStore.from_directory(tmp_path / "store")
    store.put_blob(b"x")  # the blob folder exists
    h = hashlib.sha256(b"mine").hexdigest()
    (tmp_path / "store" / "blobs" / h).symlink_to(outside)
    assert store.repair_blob(h, b"mine") is True
    assert outside.read_bytes() == b"not yours"
    assert store.get_blob(h) == b"mine"


def test_verify_reports_a_blob_it_cannot_read(tmp_path, monkeypatch):
    """There but unreadable (refused, an I/O error) is damage, not a deletion."""
    import lacing.artifact_store as artifact_store

    store = ArtifactStore.from_directory(tmp_path)
    h = store.put_blob(b"locked away")
    monkeypatch.setattr(artifact_store, "_open_within", lambda root, key: None)
    assert list(store.verify_blobs()) == [h]


def test_repair_recreates_a_blob_folder_that_is_gone(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    (tmp_path / "blobs").rmdir()
    h = hashlib.sha256(b"back").hexdigest()
    assert store.repair_blob(h, b"back") is True
    assert store.get_blob(h) == b"back"


def test_repair_streams_chunks_through_the_one_write_path(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    payload = b"a video, in pieces" * 1000
    h = store.put_blob(payload)
    (tmp_path / "blobs" / h).write_bytes(b"\0" * len(payload))
    chunks = (payload[i : i + 7] for i in range(0, len(payload), 7))  # a generator
    assert store.repair_blob(h, chunks) is True
    assert store.get_blob(h) == payload and list(store.verify_blobs()) == []
    assert store.interrupted_writes() == []
    consumed = []
    assert store.repair_blob(h, (consumed.append(c) or c for c in [payload])) is False
    assert consumed == []  # a good blob: the stream is never read


def test_a_chunk_stream_that_hashes_to_something_else_writes_nothing(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    h = store.put_blob(b"right")
    (tmp_path / "blobs" / h).write_bytes(b"wrong")
    with pytest.raises(ValueError, match="does not hash"):
        store.repair_blob(h, iter([b"not", b" it"]))
    assert (tmp_path / "blobs" / h).read_bytes() == b"wrong"  # untouched
    assert sorted(p.name for p in (tmp_path / "blobs").iterdir()) == [h]  # no stray blob or temp
    assert store.interrupted_writes() == []


def test_repair_works_without_a_filesystem_too():
    store = ArtifactStore.in_memory()
    h = store.put_blob(b"hello")
    store.blobs[h] = b"hellO"
    with pytest.raises(ValueError):
        store.repair_blob(h, iter([b"nope"]))
    assert store.blobs[h] == b"hellO"  # a wrong stream leaves the bad blob as it was
    assert store.repair_blob(h, iter([b"he", b"llo"])) is True and store.get_blob(h) == b"hello"


def test_an_error_of_the_callers_own_stream_comes_out_unchanged(tmp_path):
    store = ArtifactStore.from_directory(tmp_path)
    h = store.put_blob(b"right")
    (tmp_path / "blobs" / h).write_bytes(b"wrong")

    def failing():
        yield b"ri"
        raise ValueError("decoder said no")

    with pytest.raises(ValueError, match="decoder said no"):
        store.repair_blob(h, failing())
    assert (tmp_path / "blobs" / h).read_bytes() == b"wrong" and store.interrupted_writes() == []
