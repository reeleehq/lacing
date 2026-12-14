"""The aligner registry: text plus audio-side evidence in, an aligned track out (lacing#178).

A dependency-free home for the *seam* every lyric or transcript aligner plugs into, and
for the one aligner that needs nothing: a token match of a known text against
a word-timestamped transcript. Heavy backends (faster-whisper words, WhisperX, forced
alignment by subprocess or by a paid service) stay in the packages that own their
dependencies and register themselves here, so ``align_lyrics(text, aligner="mine")``
is one call whatever sits behind it.

An aligner is a function ``(text, *, asset_id, **evidence) -> AlignedTrackV1``. What the
evidence is (a transcript's words, an audio path, a service's response) is the aligner's
business; the registry only names it, checks that its ``requires`` import, and calls it.

>>> words = [
...     {"text": "hello", "start": 0.0, "end": 0.4},
...     {"text": "big", "start": 0.5, "end": 0.7},
...     {"text": "world", "start": 0.8, "end": 1.2},
... ]
>>> track = align_lyrics("hello big world\\nbye", asset_id="a.mp3", words=words)
>>> [(s.level, track.text[slice(*s.chars)], s.start_ms, s.end_ms) for s in track.spans
...  if s.level == "line"]
[('line', 'hello big world', 0, 1200), ('line', 'bye', 1200, 1200)]
>>> track.spans[-1].time.kind  # nothing in the transcript matched "bye"
'interpolated'
>>> "token-match" in list_aligners()
True

Forced-alignment services return the whitespace between words as entries of their own
(``{"text": " "}``, ``{"text": "\\n"}``); counting words per line over such a list shifts
every line, so :func:`drop_blank_words` removes them first.
"""

from __future__ import annotations

import importlib
import math
import unicodedata
from difflib import SequenceMatcher
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from lacing.bodies.aligned_track import AlignedSpan, AlignedTrackV1, SpanTime
from lacing.registry import refuse_replacing

#: An aligner: text in, a track out. Evidence arrives as keyword arguments.
Aligner = Callable[..., AlignedTrackV1]

#: How far ahead in the transcript the search looks for a one-letter mishear of a lyric word.
DEFAULT_LOOKAHEAD = 6
#: Confidence of an exact token match and of a one-letter mishear.
EXACT_CONFIDENCE, CLOSE_CONFIDENCE = 0.9, 0.6
#: Confidence of an exact match inside a run of words the lyric repeats (a chorus): the
#: transcript alone cannot say which of the occurrences it caught.
REPEATED_CONFIDENCE = 0.5
#: How much better (as a fraction of the song) an occurrence of a repeated run must fit
#: its time than the one the matcher chose, for the run to be moved there.
RELOCATION_MARGIN = 0.1
#: The shortest run of words whose repetition in the lyric makes its match ambiguous.
MIN_REPEATED_RUN = 2
#: The fastest a lyric is sung, in words a second (above the fastest rap verses): a match
#: that leaves more lyric than the rest of the song could hold at this rate is wrong.
DEFAULT_MAX_WORDS_PER_S = 8.0
#: The longest an unmatched word is given when a gap is spread among its words, seconds.
DEFAULT_MAX_WORD_S = 1.0


@dataclass(frozen=True, kw_only=True)
class AlignerSpec:
    """One row of the registry."""

    name: str
    description: str
    fn: Aligner
    requires: tuple[str, ...] = ()


_ALIGNERS: dict[str, AlignerSpec] = {}


def register_aligner(
    name: str,
    fn: Aligner,
    *,
    description: str,
    requires: Iterable[str] = (),
    force: bool = False,
) -> None:
    """Register ``fn`` under ``name``.

    Registering an identical row again is a no-op (a module imported twice); a different
    one under a taken name raises :class:`lacing.registry.RegistryConflictError` unless
    ``force=True``, so two packages never silently shadow each other's aligner.
    """
    spec = AlignerSpec(
        name=name, description=description, fn=fn, requires=tuple(requires)
    )
    refuse_replacing(_ALIGNERS, name, spec, what="aligner", force=force)
    _ALIGNERS[name] = spec


def list_aligners() -> list[str]:
    """The registered aligner names, sorted."""
    return sorted(_ALIGNERS)


def aligner_info(name: str) -> AlignerSpec:
    """The registry row for ``name``; ``KeyError`` names what is registered."""
    try:
        return _ALIGNERS[name]
    except KeyError:
        raise KeyError(
            f"unknown aligner {name!r}; registered: {list_aligners()}"
        ) from None


def align_lyrics(
    text: str, *, asset_id: str, aligner: str = "token-match", **evidence
) -> AlignedTrackV1:
    """Align ``text`` to the media ``asset_id`` with the named aligner.

    ``evidence`` is passed through to the aligner (the built-in one takes ``words``).
    A missing ``requires`` import is reported with what to install.
    """
    spec = aligner_info(aligner)
    for module in spec.requires:
        try:
            importlib.import_module(module)
        except ImportError as error:
            raise RuntimeError(
                f"aligner {aligner!r} requires {module!r}; install it first"
            ) from error
    return spec.fn(text, asset_id=asset_id, **evidence)


# ── transcript words ────────────────────────────────────────────────────────


def drop_blank_words(words: Iterable[Mapping]) -> list[dict]:
    """The words of a service response without its whitespace-only entries."""
    return [dict(w) for w in words if str(w.get("text", "")).strip()]


#: The apostrophes a word may hold (straight, curly, modifier letter); all compare as ``'``.
_APOSTROPHES = "'’‘ʼ"


def _normalize(token: str) -> str:
    text = unicodedata.normalize("NFC", token).lower()
    for mark in _APOSTROPHES[1:]:
        text = text.replace(mark, "'")
    return text.strip("'-")


def _word_spans(text: str) -> list[tuple[int, int]]:
    """``(start, end)`` of each word of ``text``: a run of letters and digits of any
    script, their combining marks (decomposed accents, Devanagari or Arabic signs) and
    apostrophes, holding at least one letter or digit."""
    spans: list[tuple[int, int]] = []
    start = None
    for i, ch in enumerate(text + " "):
        inside = (
            ch.isalnum()
            or ch in _APOSTROPHES
            or (
                start is not None and unicodedata.category(ch)[0] == "M"
            )  # a mark continues
        )
        if inside and start is None:
            start = i
        elif not inside and start is not None:
            if any(c.isalnum() for c in text[start:i]):
                spans.append((start, i))
            start = None
    return spans


def _tokens(text: str) -> list[str]:
    """The non-empty comparison tokens of a transcript entry (one entry may hold
    several words, or a hyphenated one)."""
    return [t for t in (_normalize(text[a:b]) for a, b in _word_spans(text)) if t]


def _lev1(a: str, b: str) -> bool:
    """Whether ``a`` and ``b`` differ by at most one substitution, insert or delete."""
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _close_enough(a: str, b: str) -> bool:
    """A sung-versus-written variant: same first and last letter, one letter off."""
    if min(len(a), len(b)) < 3 or abs(len(a) - len(b)) > 1:
        return False
    return a[0] == b[0] and a[-1] == b[-1] and _lev1(a, b)


def _ms(seconds: float) -> int:
    return max(0, round(float(seconds) * 1000))


def _heard(words: Iterable[Mapping]) -> list[tuple[str, float, float]]:
    """``(token, start, end)`` per transcript token, in seconds. An entry with a missing
    or non-finite time is dropped and an end before its start is clamped to it, so one
    bad entry cannot fail the whole alignment; an entry of several tokens shares its
    time between them."""
    out: list[tuple[str, float, float]] = []
    for w in words:
        try:
            start, end = float(w["start"]), float(w["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(start) and math.isfinite(end)):
            continue
        toks = _tokens(str(w.get("text", "")))
        end = max(end, start)
        for k, tok in enumerate(toks):
            out.append(
                (
                    tok,
                    start + (end - start) * k / len(toks),
                    start + (end - start) * (k + 1) / len(toks),
                )
            )
    return out


def _longest_increasing(values: list[float], *, strict: bool = False) -> list[int]:
    """Indices of a longest increasing (``strict``) or non-decreasing subsequence of
    ``values``: one bad value drops itself, not every value after it."""
    tails: list[int] = []  # index of the smallest tail of a run of each length
    previous: list[int | None] = [None] * len(values)
    for i, v in enumerate(values):
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if values[tails[mid]] < v or (not strict and values[tails[mid]] == v):
                lo = mid + 1
            else:
                hi = mid
        previous[i] = tails[lo - 1] if lo else None
        if lo == len(tails):
            tails.append(i)
        else:
            tails[lo] = i
    out: list[int] = []
    at = tails[-1] if tails else None
    while at is not None:
        out.append(at)
        at = previous[at]
    return out[::-1]


def _occurrences(lyric: list[str], run: list[str]) -> list[int]:
    """Where in ``lyric`` the words of ``run`` occur one after the other, without
    overlapping ("la la" occurs once in "la la la")."""
    size, at, found = len(run), 0, []
    while at <= len(lyric) - size:
        if lyric[at : at + size] == run:
            found.append(at)
            at += size
        else:
            at += 1
    return found


def _runs(pairs: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """``pairs`` (lyric index, transcript index) split into runs of consecutive words."""
    runs: list[list[tuple[int, int]]] = []
    for n, j in pairs:
        if runs and runs[-1][-1] == (n - 1, j - 1):
            runs[-1].append((n, j))
        else:
            runs.append([(n, j)])
    return runs


def _place_repeats(
    pairs: list[tuple[int, int]],
    lyric: list[str],
    heard: list[tuple[str, float, float]],
    duration_s: float | None,
) -> tuple[list[tuple[int, int]], set[int]]:
    """Resolve the runs of ``pairs`` that the lyric holds more than once (lacing#248).

    The matcher gives such a run to the earliest occurrence. With ``duration_s`` it goes
    instead to the occurrence whose lyric position fits its time in the song, unless
    another run holds those words. Returns the pairs, in lyric order with increasing
    transcript positions, and the lyric indices whose match stays ambiguous."""
    runs = _runs(pairs)
    placed: list[tuple[int, int]] = []
    ambiguous: set[int] = set()
    # how often each repeated run was heard
    heard_times: dict[tuple[str, ...], int] = {}
    candidates: list[tuple[list[tuple[int, int]], list[int]]] = []
    for run in runs:
        found = (
            _occurrences(lyric, [lyric[n] for n, _ in run])
            if len(run) >= MIN_REPEATED_RUN
            else []
        )
        candidates.append((run, found if len(found) > 1 else []))
        if len(found) > 1:
            key = tuple(lyric[n] for n, _ in run)
            heard_times[key] = heard_times.get(key, 0) + 1
    fixed = {n for run, found in candidates if not found for n, _ in run}
    for at, (run, found) in enumerate(candidates):
        if found:
            key = tuple(lyric[n] for n, _ in run)
            if duration_s is not None:
                # between the run before it and the next run that is not itself a
                # repeat, in the lyric, so a relocated chorus never overtakes a run
                # that pins it (a later chorus is placed after it, in its turn)
                lo = placed[-1][0] + 1 if placed else 0
                later = candidates[at + 1 :]
                hi = next((c[0][0][0] for c in later if not c[1]), len(lyric))
                for c in later:  # leave room for the repeats that follow, before it
                    if not c[1]:
                        break
                    hi -= len(c[0])
                when = heard[run[0][1]][1] / duration_s
                fits = [
                    f
                    for f in found
                    if lo <= f
                    and f + len(run) <= hi
                    and not set(range(f, f + len(run))) & fixed
                ]
                misfit = lambda f: abs(f / len(lyric) - when)  # noqa: E731
                best = min(fits, key=misfit, default=None)
                if (
                    best is not None
                    and misfit(run[0][0]) - misfit(best) > RELOCATION_MARGIN
                ):
                    run = [(best + k, j) for k, (_, j) in enumerate(run)]
            # a chorus heard as often as it is sung is not in doubt
            if heard_times[key] < len(found):
                ambiguous.update(n for n, _ in run)
        placed.extend(run)
    placed.sort()
    kept: list[tuple[int, int]] = []
    for i in _longest_increasing([j for _, j in placed], strict=True):
        if not kept or placed[i][0] > kept[-1][0]:  # one transcript word per lyric word
            kept.append(placed[i])
    return kept, ambiguous & {n for n, _ in kept}


# ── the built-in aligner ────────────────────────────────────────────────────


def token_match(
    text: str,
    *,
    asset_id: str,
    words: Iterable[Mapping],
    duration_s: float | None = None,
    lookahead: int = DEFAULT_LOOKAHEAD,
    max_words_per_s: float | None = DEFAULT_MAX_WORDS_PER_S,
    max_word_s: float = DEFAULT_MAX_WORD_S,
    source: str = "aligner:token-match",
) -> AlignedTrackV1:
    """Token match of ``text`` against transcript ``words``.

    ``words`` are ``{"text", "start", "end"}`` with times in seconds (an entry with a
    missing or non-finite time is ignored). The lyric words are matched to the transcript
    tokens exactly and in order, globally (``difflib``: an extra or a missing transcript
    word cannot drag a later word onto the wrong one; case, accents composed or not, and
    punctuation are ignored); then, inside the gaps between those matches, a lyric word
    takes a transcript word within ``lookahead`` that is one letter off. A match that goes
    back in time is refused. With a ``duration_s`` (``None`` or 0: unknown), a matched
    word is also refused when the lyric after it cannot be sung in the time left at
    ``max_words_per_s`` (``None`` turns that off): the match is wrong, however good the
    token.

    Matched words are ``measured``; the others are spread between their matched
    neighbours, at most ``max_word_s`` each (a long intro or outro is not divided
    among the first words), and marked ``interpolated``. A line is ``measured`` only
    when both its first and last word are. Lines are the non-blank lines of ``text``
    (stripped); word spans cover the word without its punctuation.
    """
    if lookahead < 0:
        raise ValueError(f"lookahead must be >= 0, got {lookahead!r}")
    if not (math.isfinite(max_word_s) and max_word_s > 0):
        raise ValueError(f"max_word_s must be a positive number, got {max_word_s!r}")
    if max_words_per_s is not None and not (
        math.isfinite(max_words_per_s) and max_words_per_s > 0
    ):
        raise ValueError(f"max_words_per_s must be positive, got {max_words_per_s!r}")
    if duration_s is not None and not math.isfinite(duration_s):
        raise ValueError(f"duration_s must be finite, got {duration_s!r}")
    if duration_s is not None and duration_s <= 0:
        duration_s = None  # not known
    heard = _heard(words)
    lines: list[tuple[tuple[int, int], list[tuple[int, int, str]]]] = []
    offset = 0
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029")
        found = [
            (offset + a, offset + b, t)
            for a, b in _word_spans(body)
            if (t := _normalize(body[a:b]))
        ]
        if found:
            lead = len(body) - len(body.lstrip())
            lines.append(((offset + lead, offset + len(body.rstrip())), found))
        offset += len(raw)

    flat: list[tuple[int, int]] = []
    firsts: list[int] = []  # flat index of each line's first word
    for li, (_, line) in enumerate(lines):
        firsts.append(len(flat))
        flat.extend((li, wi) for wi in range(len(line)))
    lyric = [lines[li][1][wi][2] for li, wi in flat]

    matched: dict[
        int, tuple[float, float, float]
    ] = {}  # flat index -> start, end, conf
    tokens = [h[0] for h in heard]
    pairs, ambiguous = _place_repeats(
        [
            (n, j)
            for block in SequenceMatcher(
                None, lyric, tokens, autojunk=False
            ).get_matching_blocks()
            for n, j in zip(
                range(block.a, block.a + block.size),
                range(block.b, block.b + block.size),
            )
        ],
        lyric,
        heard,
        duration_s,
    )
    # exact matches in order, globally (an extra or missing transcript word cannot pull a
    # later word onto the wrong one); then one-letter mishears inside the gaps between them
    anchors = [(-1, -1), *pairs, (len(lyric), len(tokens))]
    for (n0, j0), (n1, j1) in zip(anchors, anchors[1:]):
        cursor = j0 + 1
        for n in range(n0 + 1, n1):
            window = range(cursor, min(cursor + lookahead + 1, j1))
            at = next((j for j in window if _close_enough(tokens[j], lyric[n])), None)
            if at is not None:
                matched[n] = (*heard[at][1:], CLOSE_CONFIDENCE)
                cursor = at + 1
        if 0 <= n1 < len(lyric):
            matched[n1] = (
                *heard[j1][1:],
                REPEATED_CONFIDENCE if n1 in ambiguous else EXACT_CONFIDENCE,
            )
    order = sorted(matched)  # keep the longest run that never goes back in time
    # (run from the end, so that on a tie the earlier match is the one kept)
    negated = [-matched[n][0] for n in reversed(order)]
    kept = {order[len(order) - 1 - at] for at in _longest_increasing(negated)}
    for n in order:
        if n not in kept:
            del matched[n]

    if duration_s is not None and max_words_per_s is not None:
        for n in list(matched):
            left, time_left = len(lyric) - n - 1, duration_s - matched[n][0]
            if time_left <= 0 or (left and left / time_left > max_words_per_s):
                del matched[n]

    end_of = duration_s if duration_s is not None else None
    times: dict[int, tuple[float, float]] = {}
    i = 0
    while i < len(flat):
        if i in matched:
            times[i] = matched[i][:2]
            i += 1
            continue
        j = i
        while j < len(flat) and j not in matched:
            j += 1
        before = times[i - 1][1] if i else 0.0
        if j < len(flat):
            after = matched[j][0]
            before = min(
                before, after
            )  # overlapping words: never start past the next one
        else:
            after = max(end_of if end_of is not None else before, before)
        step = min((after - before) / (j - i), max_word_s)
        if i == 0 and j < len(flat):  # a leading gap sits against the first match
            before = max(after - step * (j - i), 0.0)
        for k in range(i, j):
            a = before + (k - i) * step
            times[k] = (a, a + step)
        i = j

    spans: list[AlignedSpan] = []
    for li, ((lo, hi), line) in enumerate(lines):
        keys = [firsts[li] + wi for wi in range(len(line))]
        parent = len(spans)
        stamps = [t for k in keys for t in times[k]]
        spans.append(
            AlignedSpan(
                level="line",
                chars=(lo, hi),
                start_ms=_ms(min(stamps)),
                end_ms=_ms(max(stamps)),
                time=SpanTime(
                    kind="measured"
                    if keys[0] in matched and keys[-1] in matched
                    else "interpolated",
                    source=source,
                ),
            )
        )
        for k, (cs, ce, _) in zip(keys, line):
            spans.append(
                AlignedSpan(
                    level="word",
                    chars=(cs, ce),
                    start_ms=_ms(times[k][0]),
                    end_ms=_ms(times[k][1]),
                    parent=parent,
                    time=SpanTime(
                        kind="measured" if k in matched else "interpolated",
                        confidence=matched[k][2] if k in matched else None,
                        source=source,
                    ),
                )
            )
    return AlignedTrackV1(asset_id=asset_id, text=text, spans=spans)


register_aligner(
    "token-match",
    token_match,
    description="token match of a known text against a word-timestamped transcript",
)

__all__ = [
    "Aligner",
    "AlignerSpec",
    "align_lyrics",
    "aligner_info",
    "drop_blank_words",
    "token_match",
    "list_aligners",
    "register_aligner",
]
