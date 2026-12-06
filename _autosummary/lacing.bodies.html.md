# lacing.bodies

Built-in body schemas.

Each module in this package defines one body schema (Pydantic v2 model)
and registers it under an `annot://schema/<name>/v<major>` URI.

These are the seed schemas users can reach for; they’re not authoritative
beyond demonstrating the pattern. Custom packages should register their
own under their own names.

Importing this package registers every built-in body schema.

### Modules

| [`aligned_track`](lacing.bodies.aligned_track.html.md#module-lacing.bodies.aligned_track)               | The aligned-track wire model and its store body (lacing#107).                   |
|-----------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`character_voice`](lacing.bodies.character_voice.html.md#module-lacing.bodies.character_voice)           | Body schema for per-character voice profiles — the shared voice vocabulary.     |
| [`continuity_violation`](lacing.bodies.continuity_violation.html.md#module-lacing.bodies.continuity_violation) | Body schema for continuity violations — generic, cross-media.                   |
| [`lyric_line`](lacing.bodies.lyric_line.html.md#module-lacing.bodies.lyric_line)                     | Body schema for one line of lyrics or subtitles on a lines tier.                |
| [`named_entity`](lacing.bodies.named_entity.html.md#module-lacing.bodies.named_entity)                 | Body schemas for named-entity (NER) annotations.                                |
| [`reference_lock`](lacing.bodies.reference_lock.html.md#module-lacing.bodies.reference_lock)             | Body schema for a *locked reference* — a first-class “this is canonical”.       |
| [`review`](lacing.bodies.review.html.md#module-lacing.bodies.review)                             | Body schema for review notes — the edit-loop's communication channel.           |
| [`review_candidate`](lacing.bodies.review_candidate.html.md#module-lacing.bodies.review_candidate)         | Body schema for review *candidates* — "this needs a human's eyes".              |
| [`song_section`](lacing.bodies.song_section.html.md#module-lacing.bodies.song_section)                 | Body schema for a section of a song (intro, verse, chorus) on a sections tier.  |
| [`subject_placement`](lacing.bodies.subject_placement.html.md#module-lacing.bodies.subject_placement)       | Body schema for *subject placement* — who is in a shot, and where.              |
| [`word`](lacing.bodies.word.html.md#module-lacing.bodies.word)                                 | Body schema for word-level annotations (e.g., transcription, forced alignment). |
