# lacing.align

The aligner registry: text plus audio-side evidence in, an aligned track out (lacing#178).

A dependency-free home for the *seam* every lyric or transcript aligner plugs into, and
for the one aligner that needs nothing: a token match of a known text against
a word-timestamped transcript. Heavy backends (faster-whisper words, WhisperX, forced
alignment by subprocess or by a paid service) stay in the packages that own their
dependencies and register themselves here, so `align_lyrics(text, aligner="mine")`
is one call whatever sits behind it.

An aligner is a function `(text, *, asset_id, **evidence) -> AlignedTrackV1`. What the
evidence is (a transcript’s words, an audio path, a service’s response) is the aligner’s
business; the registry only names it, checks that its `requires` import, and calls it.

```pycon
>>> words = [
...     {"text": "hello", "start": 0.0, "end": 0.4},
...     {"text": "big", "start": 0.5, "end": 0.7},
...     {"text": "world", "start": 0.8, "end": 1.2},
... ]
>>> track = align_lyrics("hello big world\nbye", asset_id="a.mp3", words=words)
>>> [(s.level, track.text[slice(*s.chars)], s.start_ms, s.end_ms) for s in track.spans
...  if s.level == "line"]
[('line', 'hello big world', 0, 1200), ('line', 'bye', 1200, 1200)]
>>> track.spans[-1].time.kind  # nothing in the transcript matched "bye"
'interpolated'
>>> "token-match" in list_aligners()
True
```

Forced-alignment services return the whitespace between words as entries of their own
(`{"text": " "}`, `{"text": "\n"}`); counting words per line over such a list shifts
every line, so [`drop_blank_words()`](#lacing.align.drop_blank_words) removes them first.

### Module Attributes

| [`Aligner`](#lacing.align.Aligner)   | text in, a track out.   |
|------------------------------------------------------------|-------------------------|

### Functions

| [`align_lyrics`](#lacing.align.align_lyrics)(text, \*, asset_id[, aligner])        | Align `text` to the media `asset_id` with the named aligner.         |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`aligner_info`](#lacing.align.aligner_info)(name)                                 | The registry row for `name`; `KeyError` names what is registered.    |
| [`drop_blank_words`](#lacing.align.drop_blank_words)(words)                            | The words of a service response without its whitespace-only entries. |
| [`token_match`](#lacing.align.token_match)(text, \*, asset_id, words[, ...])      | Token match of `text` against transcript `words`.                    |
| [`list_aligners`](#lacing.align.list_aligners)()                                    | The registered aligner names, sorted.                                |
| [`register_aligner`](#lacing.align.register_aligner)(name, fn, \*, description[, ...]) | Register `fn` under `name`.                                          |

### Classes

| [`AlignerSpec`](#lacing.align.AlignerSpec)(\*, name, description, fn[, requires])   | One row of the registry.   |
|-------------------------------------------------------------------------------------------------------|----------------------------|

### lacing.align.Aligner

text in, a track out. Evidence arrives as keyword arguments.

* **Type:**
  An aligner

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[…], [`AlignedTrackV1`](lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)]

### *class* lacing.align.AlignerSpec(`*`, name, description, fn, requires=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One row of the registry.

### lacing.align.align_lyrics(text, `*`, asset_id, aligner='token-match', \*\*evidence)

Align `text` to the media `asset_id` with the named aligner.

`evidence` is passed through to the aligner (the built-in one takes `words`).
A missing `requires` import is reported with what to install.

* **Return type:**
  [`AlignedTrackV1`](lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)

### lacing.align.aligner_info(name)

The registry row for `name`; `KeyError` names what is registered.

* **Return type:**
  [`AlignerSpec`](#lacing.align.AlignerSpec)

### lacing.align.drop_blank_words(words)

The words of a service response without its whitespace-only entries.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### lacing.align.list_aligners()

The registered aligner names, sorted.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.align.register_aligner(name, fn, `*`, description, requires=(), force=False)

Register `fn` under `name`.

Registering an identical row again is a no-op (a module imported twice); a different
one under a taken name raises [`lacing.registry.RegistryConflictError`](lacing.registry.html.md#lacing.registry.RegistryConflictError) unless
`force=True`, so two packages never silently shadow each other’s aligner.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.align.token_match(text, `*`, asset_id, words, duration_s=None, lookahead=6, max_words_per_s=8.0, max_word_s=1.0, source='aligner:token-match')

Token match of `text` against transcript `words`.

`words` are `{"text", "start", "end"}` with times in seconds (an entry with a
missing or non-finite time is ignored). The lyric words are matched to the transcript
tokens exactly and in order, globally (`difflib`: an extra or a missing transcript
word cannot drag a later word onto the wrong one; case, accents composed or not, and
punctuation are ignored); then, inside the gaps between those matches, a lyric word
takes a transcript word within `lookahead` that is one letter off. A match that goes
back in time is refused. With a `duration_s` (`None` or 0: unknown), a matched
word is also refused when the lyric after it cannot be sung in the time left at
`max_words_per_s` (`None` turns that off): the match is wrong, however good the
token.

Matched words are `measured`; the others are spread between their matched
neighbours, at most `max_word_s` each (a long intro or outro is not divided
among the first words), and marked `interpolated`. A line is `measured` only
when both its first and last word are. Lines are the non-blank lines of `text`
(stripped); word spans cover the word without its punctuation.

* **Return type:**
  [`AlignedTrackV1`](lacing.bodies.aligned_track.html.md#lacing.bodies.aligned_track.AlignedTrackV1)
