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
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from lacing.bodies.aligned_track import AlignedSpan, AlignedTrackV1, SpanTime

#: An aligner: text in, a track out. Evidence arrives as keyword arguments.
Aligner = Callable[..., AlignedTrackV1]

#: Unicode-aware word boundaries: letters and digits of any script (never ``_``), with
#: apostrophes kept inside a word.
_WORD_RE = re.compile(r"(?:[^\W_]|['’])+")

#: How far ahead in the transcript the greedy walk looks for the next lyric word.
DEFAULT_LOOKAHEAD = 6
#: Confidence of an exact token match and of a one-letter mishear.
EXACT_CONFIDENCE, CLOSE_CONFIDENCE = 0.9, 0.6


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
    replace: bool = False,
) -> None:
    """Register ``fn`` under ``name``.

    Registering the same function again is a no-op (a module imported twice); a
    *different* function under a taken name raises unless ``replace=True``, so two
    packages never silently shadow each other's aligner.
    """
    taken = _ALIGNERS.get(name)
    if taken is not None and taken.fn is not fn and not replace:
        raise ValueError(
            f"aligner {name!r} is already registered ({taken.description}); "
            "pass replace=True to override it"
        )
    _ALIGNERS[name] = AlignerSpec(
        name=name, description=description, fn=fn, requires=tuple(requires)
    )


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
    return token.lower().strip("'’-")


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


# ── the built-in aligner ────────────────────────────────────────────────────


def greedy_match(
    text: str,
    *,
    asset_id: str,
    words: Iterable[Mapping],
    lookahead: int = DEFAULT_LOOKAHEAD,
    source: str = "aligner:greedy-match",
) -> AlignedTrackV1:
    """Greedy token match of ``text`` against transcript ``words``.

    ``words`` are ``{"text", "start", "end"}`` with times in seconds (blank entries are
    dropped). Each lyric word takes the next transcript word, within ``lookahead``,
    that equals it (case and punctuation ignored) or is one letter off; the walk never
    goes back. Matched words are ``measured``; the others are spread evenly between
    their matched neighbours and marked ``interpolated``, as is a line with no
    match at all. Lines are the non-blank lines of ``text``; their span runs from
    the first word's start to the last word's end.
    """
    heard = drop_blank_words(words)
    tokens = [_normalize(" ".join(_WORD_RE.findall(w["text"].lower()))) for w in heard]
    lines: list[list[tuple[int, int, str]]] = []  # per line: (start, end, token)
    offset = 0
    for raw in text.split("\n"):
        found = [
            (offset + m.start(), offset + m.end(), _normalize(m.group().lower()))
            for m in _WORD_RE.finditer(raw)
        ]
        if found:
            lines.append(found)
        offset += len(raw) + 1
    # codepoint offsets: str indices are already code points in Python

    matched: dict[tuple[int, int], tuple[float, float, float]] = {}
    cursor = 0
    for li, line in enumerate(lines):
        for wi, (_, _, tok) in enumerate(line):
            window = range(cursor, min(cursor + lookahead + 1, len(tokens)))
            at = next((j for j in window if tokens[j] == tok), None)
            exact = at is not None
            if at is None:
                at = next((j for j in window if _close_enough(tokens[j], tok)), None)
            if at is None:
                continue
            w = heard[at]
            matched[(li, wi)] = (
                float(w["start"]),
                float(w["end"]),
                EXACT_CONFIDENCE if exact else CLOSE_CONFIDENCE,
            )
            cursor = at + 1

    flat = [(li, wi) for li, line in enumerate(lines) for wi in range(len(line))]
    times: dict[tuple[int, int], tuple[float, float]] = {}
    kinds: dict[tuple[int, int], str] = {}
    last_end = 0.0
    i = 0
    while i < len(flat):
        if flat[i] in matched:
            start, end, _ = matched[flat[i]]
            times[flat[i]], kinds[flat[i]] = (start, end), "measured"
            last_end = end
            i += 1
            continue
        j = i
        while j < len(flat) and flat[j] not in matched:
            j += 1
        gap_end = matched[flat[j]][0] if j < len(flat) else last_end
        gap_end = max(gap_end, last_end)
        step = (gap_end - last_end) / (j - i)
        for k in range(i, j):
            a = last_end + (k - i) * step
            times[flat[k]], kinds[flat[k]] = (a, a + step), "interpolated"
        i = j

    spans: list[AlignedSpan] = []
    for li, line in enumerate(lines):
        keys = [(li, wi) for wi in range(len(line))]
        line_kind = (
            "measured" if any(k in matched for k in keys) else "interpolated"
        )
        parent = len(spans)
        spans.append(
            AlignedSpan(
                level="line",
                chars=(line[0][0], line[-1][1]),
                start_ms=_ms(times[keys[0]][0]),
                end_ms=_ms(times[keys[-1]][1]),
                time=SpanTime(kind=line_kind, source=source),
            )
        )
        for key, (cs, ce, _) in zip(keys, line):
            confidence = matched[key][2] if key in matched else None
            spans.append(
                AlignedSpan(
                    level="word",
                    chars=(cs, ce),
                    start_ms=_ms(times[key][0]),
                    end_ms=_ms(times[key][1]),
                    parent=parent,
                    time=SpanTime(
                        kind=kinds[key], confidence=confidence, source=source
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
