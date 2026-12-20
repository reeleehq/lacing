# lacing.bodies.subject_placement

Body schema for *subject placement* — who is in a shot, and where.

URI: `annot://schema/subject-placement/v1`

A shot with two locked characters in frame has two independent
`reference-lock/v1` annotations and nothing that says which reference
conditions which figure, or where each figure is. A **subject placement** is
that relation, one per shot (or panel):

- `shot_ref` names the annotation (the shot / panel) the subjects are placed in;
- `placements` has one entry per subject: its `subject_kind` and `subject_id`
  (as in the lock), optionally the `lock_id` of the reference-lock annotation
  that anchors it in this shot, optionally a `region` (a box in normalised
  frame coordinates, 0..1, origin top left), a `depth_order` (0 is nearest the
  camera) and a free `role` (`"speaker"`, `"foreground"`, …).

A placement without a region still says “this subject is in this shot”, which
is what a reference-capable image model needs to pick the right references;
a region lets a model that takes per-region conditioning (masks, boxes) use it.

The lock stays single-subject and unchanged (no migration): the lock answers
“what is canonical for X”, the placement “who is where in this shot”, which
changes per shot while the lock does not. This is a wire contract with no
consumer in this repository yet; the first is reelee’s verifier
(reeleehq/reelee#173).

Reference: lacing #193; sibling of [`lacing.bodies.reference_lock`](lacing.bodies.reference_lock.html.md#module-lacing.bodies.reference_lock).

```pycon
>>> body = SubjectPlacementBodyV1(
...     shot_ref="shot:12",
...     placements=(
...         PlacementV1(subject_kind="character", subject_id="char:alex",
...                     region=RegionV1(x=0.1, y=0.2, w=0.3, h=0.6), depth_order=0),
...         PlacementV1(subject_kind="character", subject_id="char:sam"),
...     ),
... )
>>> [p.subject_id for p in body.placements], body.placement_of("char:alex").depth_order
(['char:alex', 'char:sam'], 0)
```

### Classes

| [`PlacementV1`](#lacing.bodies.subject_placement.PlacementV1)(\*, subject_kind, subject_id[, ...])   | One subject in the shot.                                                                                                                                                                                                                              |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`RegionV1`](#lacing.bodies.subject_placement.RegionV1)(\*, x, y, w, h)                           | A box in normalised frame coordinates: `x`, `y` the top left corner, `w`, `h` its size, all in 0..1 of the frame, inside the frame (`x + w` and `y + h` at most 1, a rule JSON Schema cannot express: a mirror in another language checks it itself). |
| [`SubjectPlacementBodyV1`](#lacing.bodies.subject_placement.SubjectPlacementBodyV1)(\*, shot_ref, placements)   | Body of a subject-placement annotation: the subjects of `shot_ref` and where they are.                                                                                                                                                                |

### *class* lacing.bodies.subject_placement.PlacementV1(`*`, subject_kind, subject_id, lock_id=None, region=None, depth_order=None, role=None)

Bases: `SchemaModel`

One subject in the shot.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.subject_placement.RegionV1(`*`, x, y, w, h)

Bases: `SchemaModel`

A box in normalised frame coordinates: `x`, `y` the top left corner, `w`,
`h` its size, all in 0..1 of the frame, inside the frame (`x + w` and `y + h` at
most 1, a rule JSON Schema cannot express: a mirror in another language checks it itself).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* lacing.bodies.subject_placement.SubjectPlacementBodyV1(`*`, shot_ref, placements)

Bases: `SchemaModel`

Body of a subject-placement annotation: the subjects of `shot_ref` and where they are.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### placement_of(subject_id, `*`, subject_kind=None)

The placement of `subject_id` (of `subject_kind`, when given), or `None`
when it is not in the shot; `ValueError` when the id is placed under more than
one kind and no `subject_kind` says which.

```pycon
>>> b = SubjectPlacementBodyV1(shot_ref="s", placements=(
...     PlacementV1(subject_kind="character", subject_id="x"),
...     PlacementV1(subject_kind="prop", subject_id="x")))
>>> b.placement_of("x", subject_kind="prop").subject_kind
'prop'
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`PlacementV1`](#lacing.bodies.subject_placement.PlacementV1)]
