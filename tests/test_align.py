"""The aligner registry and its built-in greedy aligner (lacing#178)."""

import pytest

from lacing import align
from lacing.align import (
    align_lyrics,
    aligner_info,
    drop_blank_words,
    list_aligners,
    register_aligner,
)
from lacing.bodies.aligned_track import AlignedTrackV1
from lacing.tracks.aligned import from_aligned_track, to_aligned_track

LYRIC = "hello big world\nsecond line here"


def _words(*items):
    return [{"text": t, "start": s, "end": e} for t, s, e in items]


def _spans(track, level):
    return [s for s in track.spans if s.level == level]


def test_the_built_in_aligner_is_registered_and_the_default():
    assert "greedy-match" in list_aligners()
    track = align_lyrics(LYRIC, asset_id="a.mp3", words=[])
    assert isinstance(track, AlignedTrackV1)
    assert {s.time.kind for s in track.spans} == {"interpolated"}


def test_matched_words_are_measured_and_the_rest_interpolated_between_them():
    words = _words(("Hello,", 0, 0.4), ("world", 0.8, 1.2), ("second", 2.0, 2.4))
    track = align_lyrics(LYRIC, asset_id="a.mp3", words=words)
    got = {
        track.text[slice(*s.chars)]: (s.start_ms, s.end_ms, s.time.kind)
        for s in _spans(track, "word")
    }
    assert got["hello"] == (0, 400, "measured")
    assert got["big"] == (400, 800, "interpolated")  # the gap between neighbours
    assert got["world"] == (800, 1200, "measured")
    assert got["second"] == (2000, 2400, "measured")
    lines = _spans(track, "line")
    assert [(s.start_ms, s.end_ms) for s in lines][0] == (0, 1200)
    assert all(s.time.kind == "measured" for s in lines)


def test_a_one_letter_mishear_matches_with_lower_confidence():
    track = align_lyrics(
        "love", asset_id="a", words=_words(("lave", 1, 2), ("x", 3, 4))
    )
    word = _spans(track, "word")[0]
    assert word.time.kind == "measured" and word.time.confidence == align.CLOSE_CONFIDENCE


def test_the_walk_never_goes_back_and_respects_the_lookahead():
    words = _words(("b", 0, 1), ("a", 1, 2))
    track = align_lyrics("a b", asset_id="a", words=words)
    kinds = {track.text[slice(*s.chars)]: s.time.kind for s in _spans(track, "word")}
    assert kinds == {"a": "measured", "b": "interpolated"}  # b is behind the cursor
    far = _words(*[(f"w{i}", i, i + 1) for i in range(20)], ("target", 30, 31))
    assert align_lyrics("target", asset_id="a", words=far).spans[1].time.kind == (
        "interpolated"
    )


def test_blank_service_entries_are_dropped_before_matching():
    words = _words(("hello", 0, 1), (" ", 1, 1.1), ("\n", 1.1, 1.2), ("world", 1.2, 2))
    assert [w["text"] for w in drop_blank_words(words)] == ["hello", "world"]
    track = align_lyrics("hello\nworld", asset_id="a", words=words)
    assert {s.time.kind for s in _spans(track, "word")} == {"measured"}


def test_the_track_round_trips_through_a_store():
    words = _words(("hello", 0, 0.4), ("big", 0.5, 0.7), ("world", 0.8, 1.2))
    track = align_lyrics(LYRIC, asset_id="a.mp3", words=words)
    assert to_aligned_track(from_aligned_track(track), asset_id="a.mp3") == track


def test_unicode_text_gets_code_point_offsets():
    track = align_lyrics("même ô", asset_id="a", words=_words(("même", 0, 1), ("ô", 1, 2)))
    assert [track.text[slice(*s.chars)] for s in _spans(track, "word")] == ["même", "ô"]


def test_registering_is_idempotent_for_one_function_and_refuses_a_shadow():
    def mine(text, *, asset_id, **evidence):
        return AlignedTrackV1(asset_id=asset_id, text=text, spans=[])

    register_aligner("test-mine", mine, description="mine")
    register_aligner("test-mine", mine, description="mine")  # same function: no-op
    with pytest.raises(ValueError, match="already registered"):
        register_aligner("test-mine", lambda *a, **k: None, description="other")
    register_aligner("test-mine", lambda *a, **k: "x", description="o", replace=True)
    assert align_lyrics("t", asset_id="a", aligner="test-mine") == "x"
    align._ALIGNERS.pop("test-mine")


def test_an_unknown_aligner_and_a_missing_requirement_say_what_to_do():
    with pytest.raises(KeyError, match="registered"):
        aligner_info("nope")
    register_aligner(
        "test-needs", lambda *a, **k: None, description="d", requires=("no_such_pkg_xyz",)
    )
    try:
        with pytest.raises(RuntimeError, match="no_such_pkg_xyz"):
            align_lyrics("t", asset_id="a", aligner="test-needs")
    finally:
        align._ALIGNERS.pop("test-needs")
