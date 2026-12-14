"""The aligner registry: text plus audio-side evidence in, an aligned track out (lacing#178).

A dependency-free home for the *seam* every lyric or transcript aligner plugs into, and
for the one aligner that needs nothing: a greedy token match of a known text against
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
>>> "greedy-match" in list_aligners()
True

Forced-alignment services return the whitespace between words as entries of their own
(``{"text": " "}``, ``{"text": "\\n"}``); counting words per line over such a list shifts
every line, so :func:`drop_blank_words` removes them first.
"""

from __future__ import annotations

import importlib
import math
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from lacing.bodies.aligned_track import AlignedSpan, AlignedTrackV1, SpanTime
from lacing.registry import refuse_replacing

#: An aligner: text in, a track out. Evidence arrives as keyword arguments.
Aligner = Callable[..., AlignedTrackV1]

#: Unicode-aware word boundaries: letters and digits of any script (never ``_``), their
#: combining marks (decomposed accents), and apostrophes kept inside a word.
_WORD_RE = re.compile(r"(?:[^\W_]|[\u0300-\u036f]|['’])+")

#: How far ahead in the transcript the greedy walk looks for the next lyric word.
DEFAULT_LOOKAHEAD = 6
#: Confidence of an exact token match and of a one-letter mishear.
EXACT_CONFIDENCE, CLOSE_CONFIDENCE = 0.9, 0.6
#: How many of the next lyric words a skipped transcript word may not match.
MATCH_GUARD = 3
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
        raise KeyError(f"unknown aligner {name!r}; registered: {list_aligners()}") from None


def align_lyrics(
    text: str, *, asset_id: str, aligner: str = "greedy-match", **evidence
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


def _normalize(token: str) -> str:
    return unicodedata.normalize("NFC", token).lower().strip("'’-")


def _tokens(text: str) -> list[str]:
    """The non-empty comparison tokens of a transcript entry (one entry may hold
    several words, or a hyphenated one)."""
    return [t for t in (_normalize(m) for m in _WORD_RE.findall(text)) if t]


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
            out.append((tok, start + (end - start) * k / len(toks),
                        start + (end - start) * (k + 1) / len(toks)))
    return out


# ── the built-in aligner ────────────────────────────────────────────────────


def greedy_match(
    text: str,
    *,
    asset_id: str,
    words: Iterable[Mapping],
    duration_s: float | None = None,
    lookahead: int = DEFAULT_LOOKAHEAD,
    max_words_per_s: float | None = DEFAULT_MAX_WORDS_PER_S,
    max_word_s: float = DEFAULT_MAX_WORD_S,
    source: str = "aligner:greedy-match",
) -> AlignedTrackV1:
    """Greedy token match of ``text`` against transcript ``words``.

    ``words`` are ``{"text", "start", "end"}`` with times in seconds. Each lyric word
    takes the next transcript word, within ``lookahead``, that equals it (case,
    accents composed or not, and punctuation ignored) or is one letter off; the walk
    never goes back, never skips a transcript word that matches one of the next lyric
    words (a repeated chorus), and refuses a match that goes back in time. With a
    ``duration_s``, a matched word is also refused when the lyric after it cannot be
    sung in the time left at ``max_words_per_s`` (``None`` turns that off): the match is
    wrong, however good the token.

    Matched words are ``measured``; the others are spread between their matched
    neighbours, at most ``max_word_s`` each (a long intro or outro is not divided
    among the first words), and marked ``interpolated``. A line is ``measured`` only
    when both its first and last word are. Lines are the non-blank lines of ``text``
    (stripped); word spans cover the word without its punctuation.
    """
    if lookahead < 0:
        raise ValueError(f"lookahead must be >= 0, got {lookahead!r}")
    heard = _heard(words)
    lines: list[tuple[tuple[int, int], list[tuple[int, int, str]]]] = []
    offset = 0
    for raw in text.split("\n"):
        found = [
            (offset + m.start(), offset + m.end(), t)
            for m in _WORD_RE.finditer(raw)
            if (t := _normalize(m.group()))
        ]
        if found:
            lead = len(raw) - len(raw.lstrip())
            lines.append(((offset + lead, offset + len(raw.rstrip())), found))
        offset += len(raw) + 1

    flat = [(li, wi) for li, (_, line) in enumerate(lines) for wi in range(len(line))]
    lyric = [lines[li][1][wi][2] for li, wi in flat]

    matched: dict[int, tuple[float, float, float]] = {}  # flat index -> start, end, conf
    cursor, last_start = 0, 0.0
    for n, tok in enumerate(lyric):
        upcoming = set(lyric[n + 1 : n + 1 + MATCH_GUARD])
        window = range(cursor, min(cursor + lookahead + 1, len(heard)))
        at, exact = None, True
        for test, is_exact in ((lambda h: h == tok, True), (lambda h: _close_enough(h, tok), False)):
            at = next((j for j in window if test(heard[j][0])), None)
            if at is not None:
                exact = is_exact
                break
        if at is None or any(heard[j][0] in upcoming for j in range(cursor, at)):
            continue  # nothing close, or a skipped word is the next lyric word's
        if heard[at][1] < last_start:
            continue  # a match that goes back in time is not one
        matched[n] = (heard[at][1], heard[at][2], EXACT_CONFIDENCE if exact else CLOSE_CONFIDENCE)
        cursor, last_start = at + 1, heard[at][1]

    if duration_s is not None and max_words_per_s is not None:
        if not (math.isfinite(max_words_per_s) and max_words_per_s > 0):
            raise ValueError(f"max_words_per_s must be positive, got {max_words_per_s!r}")
        for n in [n for n in matched if len(lyric) - n - 1 > 0]:
            left, time_left = len(lyric) - n - 1, duration_s - matched[n][0]
            if time_left <= 0 or left / time_left > max_words_per_s:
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
        after = matched[j][0] if j < len(flat) else (end_of if end_of is not None else before)
        after = max(after, before)
        step = min((after - before) / (j - i), max_word_s)
        if i == 0 and j < len(flat):  # a leading gap sits against the first match
            before = max(after - step * (j - i), 0.0)
        for k in range(i, j):
            a = before + (k - i) * step
            times[k] = (a, a + step)
        i = j

    spans: list[AlignedSpan] = []
    for li, ((lo, hi), line) in enumerate(lines):
        keys = [flat.index((li, wi)) for wi in range(len(line))]
        parent = len(spans)
        stamps = [t for k in keys for t in times[k]]
        spans.append(
            AlignedSpan(
                level="line",
                chars=(lo, hi),
                start_ms=_ms(min(stamps)),
                end_ms=_ms(max(stamps)),
                time=SpanTime(
                    kind="measured" if keys[0] in matched and keys[-1] in matched else "interpolated",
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
    "greedy-match",
    greedy_match,
    description="greedy token match of a known text against a word-timestamped transcript",
)

__all__ = [
    "Aligner",
    "AlignerSpec",
    "align_lyrics",
    "aligner_info",
    "drop_blank_words",
    "greedy_match",
    "list_aligners",
    "register_aligner",
]
