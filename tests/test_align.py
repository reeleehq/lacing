"""The aligner registry and its built-in token aligner (lacing#178)."""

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
from lacing.registry import RegistryConflictError
from lacing.tracks.aligned import from_aligned_track, to_aligned_track

LYRIC = "hello big world\nsecond line here"


def _words(*items):
    return [{"text": t, "start": s, "end": e} for t, s, e in items]


def _spans(track, level):
    return [s for s in track.spans if s.level == level]


def test_the_built_in_aligner_is_registered_and_the_default():
    assert "token-match" in list_aligners()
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
    assert [s.time.kind for s in lines] == ["measured", "interpolated"]  # its last word is not


def test_a_one_letter_mishear_matches_with_lower_confidence():
    track = align_lyrics(
        "love", asset_id="a", words=_words(("lave", 1, 2), ("x", 3, 4))
    )
    word = _spans(track, "word")[0]
    assert word.time.kind == "measured" and word.time.confidence == align.CLOSE_CONFIDENCE


def test_the_walk_never_goes_back_and_respects_the_lookahead():
    words = _words(("a", 0, 1), ("b", 1, 2))
    track = align_lyrics("b a", asset_id="a", words=words)
    kinds = {track.text[slice(*s.chars)]: s.time.kind for s in _spans(track, "word")}
    assert sorted(kinds.values()) == ["interpolated", "measured"]  # in order: one of two
    far = _words(*[(f"w{i}", i, i + 1) for i in range(20)], ("target", 30, 31))
    assert align_lyrics("tarqet", asset_id="a", words=far).spans[1].time.kind == (
        "interpolated"  # a one-letter mishear is only looked for nearby
    )
    assert align_lyrics("tarqet", asset_id="a", words=far, lookahead=30).spans[1].time.kind == (
        "measured"
    )
    with pytest.raises(ValueError, match="lookahead"):
        align_lyrics("a", asset_id="a", words=[], lookahead=-1)


def test_a_repeated_word_does_not_jump_over_the_word_that_follows():
    words = _words(("go", 0, 1), ("go", 1, 2), ("now", 3, 4), ("go", 10, 11))
    track = align_lyrics("go go go now", asset_id="a", words=words)
    got = [(track.text[slice(*s.chars)], s.start_ms, s.time.kind) for s in _spans(track, "word")]
    assert ("now", 3000, "measured") in got  # heard at 3 s, not pushed to 11 s


def test_bad_transcript_times_degrade_instead_of_failing():
    words = [
        {"text": "aa", "start": 5, "end": 6},
        {"text": "bb", "start": 1, "end": 2},  # earlier than the one before it
        {"text": "cc", "start": 7, "end": 6.5},  # ends before it starts
        {"text": "dd", "start": float("nan"), "end": 9},
        {"text": "ee", "start": None, "end": 9},
        {"text": "ff"},
    ]
    track = align_lyrics("aa bb cc dd", asset_id="a", words=words)
    kinds = {track.text[slice(*s.chars)]: s.time.kind for s in _spans(track, "word")}
    assert kinds["aa"] == "measured" and kinds["bb"] == "interpolated"
    assert kinds["cc"] == "measured"  # clamped to a zero-length word
    assert all(s.end_ms >= s.start_ms for s in track.spans)


def test_a_match_the_song_has_no_time_for_is_refused_with_a_duration():
    text = " ".join(["la"] * 40)
    words = _words(("la", 6.0, 6.1))
    free = align_lyrics(text, asset_id="a", words=words)
    assert free.spans[1].time.kind == "measured"
    held = align_lyrics(text, asset_id="a", words=words, duration_s=10.0)
    assert {s.time.kind for s in held.spans} == {"interpolated"}
    assert align_lyrics(
        text, asset_id="a", words=words, duration_s=10.0, max_words_per_s=None
    ).spans[1].time.kind == "measured"


def test_a_long_intro_or_outro_is_not_divided_among_the_words():
    track = align_lyrics(
        "la la\nhello",
        asset_id="a",
        words=_words(("hello", 30.0, 30.5)),
        duration_s=60.0,
    )
    la = [s for s in _spans(track, "word") if s.time.kind == "interpolated"]
    assert all(s.end_ms - s.start_ms <= 1000 for s in la)
    assert (la[0].start_ms, la[-1].end_ms) == (28000, 30000)  # against the first match


def test_line_chars_keep_the_punctuation_and_nfd_text_matches():
    track = align_lyrics("  (Oh) yeah!  ", asset_id="a", words=_words(("oh", 0, 1), ("yeah", 1, 2)))
    line = _spans(track, "line")[0]
    assert track.text[slice(*line.chars)] == "(Oh) yeah!"
    nfd = "me\u0302me"
    track = align_lyrics(nfd, asset_id="a", words=_words(("m\u00eame", 0, 1)))
    assert [s.time.kind for s in _spans(track, "word")] == ["measured"]


def test_empty_tokens_are_not_words_and_multiword_entries_are_split():
    track = align_lyrics("' don't stop", asset_id="a", words=_words(("♪", 0, 1), ("don't stop", 2, 4)))
    words = _spans(track, "word")
    assert [track.text[slice(*s.chars)] for s in words] == ["don't", "stop"]
    assert [(s.start_ms, s.end_ms) for s in words] == [(2000, 3000), (3000, 4000)]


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


@pytest.fixture()
def _clean_registry():
    before = dict(align._ALIGNERS)
    yield
    align._ALIGNERS.clear()
    align._ALIGNERS.update(before)


def test_registering_is_idempotent_for_one_row_and_refuses_a_shadow(_clean_registry):
    def mine(text, *, asset_id, **evidence):
        return AlignedTrackV1(asset_id=asset_id, text=text, spans=[])

    register_aligner("test-mine", mine, description="mine")
    register_aligner("test-mine", mine, description="mine")  # identical: no-op
    with pytest.raises(RegistryConflictError):
        register_aligner("test-mine", mine, description="changed")
    with pytest.raises(RegistryConflictError):
        register_aligner("test-mine", lambda *a, **k: None, description="mine")
    register_aligner("test-mine", lambda *a, **k: "x", description="o", force=True)
    assert align_lyrics("t", asset_id="a", aligner="test-mine") == "x"


def test_an_unknown_aligner_and_a_missing_requirement_say_what_to_do(_clean_registry):
    with pytest.raises(KeyError, match="registered"):
        aligner_info("nope")
    register_aligner(
        "test-needs", lambda *a, **k: None, description="d", requires=("no_such_pkg_xyz",)
    )
    with pytest.raises(RuntimeError, match="no_such_pkg_xyz"):
        align_lyrics("t", asset_id="a", aligner="test-needs")


def _measured(track):
    return {
        (track.text[slice(*s.chars)], s.start_ms): s.time.kind == "measured"
        for s in _spans(track, "word")
    }


def test_an_extra_or_a_missing_transcript_word_does_not_shift_the_others():
    heard = _words(("yeah", 0, .2), ("yeah", .3, .5), ("I", 2, 2.2), ("love", 2.3, 2.6), ("you", 2.7, 3))
    track = align_lyrics("yeah I love you", asset_id="a", words=heard)
    got = _measured(track)
    assert got[("I", 2000)] and got[("love", 2300)] and got[("you", 2700)]
    inserted = _words(("I", 0, .2), ("want", .3, .6), ("you", .7, .9), ("you", 1, 1.2), ("to", 1.3, 1.5), ("know", 1.6, 2))
    got = _measured(align_lyrics("I want you to know", asset_id="a", words=inserted))
    assert got[("want", 300)] and got[("to", 1300)] and got[("know", 1600)]


def test_other_scripts_and_line_breaks_split_words_and_lines_correctly():
    text = "नमस्ते दुनिया\rمَرْحَبًا"
    track = align_lyrics(text, asset_id="a", words=_words(("नमस्ते", 0, 1), ("दुनिया", 1, 2), ("مَرْحَبًا", 3, 4)))
    assert [text[slice(*s.chars)] for s in _spans(track, "word")] == ["नमस्ते", "दुनिया", "مَرْحَبًا"]
    assert [text[slice(*s.chars)] for s in _spans(track, "line")] == ["नमस्ते दुनिया", "مَرْحَبًا"]
    assert {s.time.kind for s in _spans(track, "word")} == {"measured"}


def test_a_bad_duration_or_limit_is_refused_or_read_as_unknown():
    words = _words(("la", 6.0, 6.1))
    text = " ".join(["la"] * 40)
    for unknown in (0, -5):
        track = align_lyrics(text, asset_id="a", words=words, duration_s=unknown)
        assert track.spans[1].time.kind == "measured"
    for bad in (dict(duration_s=float("nan")), dict(max_word_s=-1), dict(max_words_per_s=0)):
        with pytest.raises(ValueError):
            align_lyrics(text, asset_id="a", words=words, **bad)
    late = align_lyrics("go", asset_id="a", words=_words(("go", 50, 51)), duration_s=10)
    assert late.spans[1].time.kind == "interpolated"  # heard after the song ended


def test_curly_apostrophes_match_straight_ones_and_crlf_offsets_are_exact():
    text = "don\u2019t stop\r\nok"
    heard = _words(("don't", 0, 1), ("stop", 1, 2), ("ok", 2, 3))
    track = align_lyrics(text, asset_id="a", words=heard)
    assert {s.time.kind for s in _spans(track, "word")} == {"measured"}
    assert [text[slice(*s.chars)] for s in _spans(track, "line")] == ["don\u2019t stop", "ok"]


def test_a_mishear_is_only_looked_for_between_the_exact_anchors():
    heard = _words(("uh", 0, 1), ("stop", 2, 3), ("lave", 4, 5))
    track = align_lyrics("love stop", asset_id="a", words=heard)
    kinds = {track.text[slice(*s.chars)]: s.time.kind for s in _spans(track, "word")}
    assert kinds == {"love": "interpolated", "stop": "measured"}  # lave is past the anchor


def test_overlapping_transcript_words_keep_siblings_in_start_order():
    heard = _words(("one", 0, 3), ("three", 1, 2))
    track = align_lyrics("one two three", asset_id="a", words=heard)
    starts = [s.start_ms for s in _spans(track, "word")]
    assert starts == sorted(starts)


# ── lacing#248: repeated choruses, unsorted transcripts, sibling order ─────────

_CHORUS = "la la la\nverse one here\nla la la"


def _word_times(track):
    return [
        (track.text[slice(*s.chars)], s.start_ms, s.time.confidence)
        for s in _spans(track, "word")
    ]


def test_a_chorus_heard_only_the_second_time_goes_to_the_second_chorus_with_a_duration():
    words = _words(("la", 20.0, 20.5), ("la", 20.5, 21.0), ("la", 21.0, 21.5))
    track = align_lyrics(_CHORUS, asset_id="a", words=words, duration_s=24.0)
    got = _word_times(track)
    assert [t for _, t, _ in got[-3:]] == [20000, 20500, 21000]
    assert [t for _, t, _ in got[:3]] != [20000, 20500, 21000]  # not the first chorus


def test_a_repeated_run_matches_with_a_lower_confidence_than_a_unique_one():
    chorus = _words(("la", 9, 9.5), ("la", 9.5, 10), ("la", 10, 11))
    got = _word_times(align_lyrics(_CHORUS, asset_id="a", words=chorus))
    assert {c for _, _, c in got if c is not None} == {align.REPEATED_CONFIDENCE}
    verse = _words(("verse", 5, 6), ("one", 6, 7), ("here", 7, 8))
    got = _word_times(align_lyrics(_CHORUS, asset_id="a", words=verse))
    assert {c for _, _, c in got if c is not None} == {align.EXACT_CONFIDENCE}


def test_one_bad_early_time_does_not_remove_every_later_match():
    words = _words(("aa", 50, 51), ("bb", 1, 2), ("cc", 2, 3), ("dd", 3, 4))
    track = align_lyrics("aa bb cc dd", asset_id="a", words=words)
    kinds = {track.text[slice(*s.chars)]: s.time.kind for s in _spans(track, "word")}
    assert kinds == {
        "aa": "interpolated",
        "bb": "measured",
        "cc": "measured",
        "dd": "measured",
    }


def test_the_store_round_trip_keeps_a_zero_length_word_before_one_that_starts_with_it():
    from lacing.bodies.aligned_track import AlignedSpan, SpanTime

    time = SpanTime(kind="measured", source="t")
    spans = [
        AlignedSpan(level="line", chars=(0, 5), start_ms=0, end_ms=500, time=time),
        AlignedSpan(
            level="word", chars=(0, 2), start_ms=0, end_ms=0, parent=0, time=time
        ),
        AlignedSpan(
            level="word", chars=(3, 5), start_ms=0, end_ms=500, parent=0, time=time
        ),
    ]
    track = AlignedTrackV1(asset_id="a", text="ab cd", spans=spans)
    assert to_aligned_track(from_aligned_track(track), asset_id="a") == track


def test_a_relocated_chorus_never_overtakes_the_unique_run_after_it():
    words = _words(
        ("la", 15, 16), ("la", 16, 17), ("la", 17, 18), ("uh", 17.5, 17.9),
        ("verse", 18, 19), ("one", 19, 20), ("here", 20, 21),
    )  # fmt: skip
    track = align_lyrics(_CHORUS, asset_id="a", words=words, duration_s=24.0)
    kinds = {
        (track.text[slice(*s.chars)], s.start_ms): s.time.kind
        for s in _spans(track, "word")
    }
    assert kinds[("verse", 18000)] == kinds[("one", 19000)] == "measured"


def test_a_chorus_heard_each_time_it_is_sung_keeps_its_full_confidence():
    words = _words(
        ("la", 1, 2), ("la", 2, 3), ("la", 3, 4), ("verse", 5, 6), ("one", 6, 7),
        ("here", 7, 8), ("la", 9, 10), ("la", 10, 11), ("la", 11, 12),
    )  # fmt: skip
    got = _word_times(align_lyrics(_CHORUS, asset_id="a", words=words, duration_s=13.0))
    assert {c for _, _, c in got} == {align.EXACT_CONFIDENCE}


def test_the_second_repro_a_chorus_does_not_steal_the_first_verses_words():
    text = "oh my love\nfirst verse words\noh my love\nsecond verse words\noh my love"
    words = _words(
        ("oh", 30, 31), ("my", 31, 31.5), ("love", 31.5, 32), ("hmm", 33, 33.5),
        ("first", 34, 35), ("verse", 35, 35.5), ("words", 35.5, 36),
    )  # fmt: skip
    track = align_lyrics(text, asset_id="a", words=words, duration_s=60.0)
    first = [s for s in _spans(track, "word") if track.text[slice(*s.chars)] == "first"]
    assert first[0].start_ms == 34000 and first[0].time.kind == "measured"


def test_a_missed_first_chorus_does_not_pull_the_next_chorus_onto_it():
    text = "la la la\nverse one\nla la la\nverse two\nla la la"
    words = _words(
        ("la", 40, 41), ("la", 41, 42), ("la", 42, 43), ("uh", 44, 45),
        ("verse", 60, 61), ("two", 61, 62),
        ("la", 80, 81), ("la", 81, 82), ("la", 82, 83),
    )  # fmt: skip
    track = align_lyrics(text, asset_id="a", words=words, duration_s=100.0)
    starts = [(track.text[slice(*s.chars)], s.start_ms) for s in _spans(track, "word")]
    assert starts[5:8] == [("la", 40000), ("la", 41000), ("la", 42000)]  # the second chorus
    assert starts[8:10] == [("verse", 60000), ("two", 61000)]
    assert starts[10][1] == 80000  # the third chorus


def test_a_near_tie_in_time_leaves_the_matchers_choice_alone():
    text = "oh la la\nx1 x2\nwe\noh la la\nx3 x4"
    words = _words(("oh", 7.1, 7.5), ("la", 7.5, 8.0), ("la", 8.0, 8.5))
    track = align_lyrics(text, asset_id="a", words=words, duration_s=27.0)
    # both occurrences fit the time about equally: the first one, as without a duration
    assert [s.start_ms for s in _spans(track, "word")][:3] == [7100, 7500, 8000]


def test_choruses_that_follow_each_other_all_keep_a_place():
    text = "la la\nla la\nla la"  # one chorus sung three times: three runs of two words
    words = _words(("la", 80, 81), ("la", 81, 82), ("la", 90, 91), ("la", 91, 92))
    track = align_lyrics(text, asset_id="a", words=words, duration_s=100.0)
    measured = [s for s in _spans(track, "word") if s.time.kind == "measured"]
    assert len(measured) == 4  # the later heard run is not thrown out by the earlier one
