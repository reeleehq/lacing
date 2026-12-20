# lacing.generator_id

The grammar of `Provenance.was_generated_by`, and an advisory check of it.

A generator identifier names the activity that produced an annotation or
artifact:

```default
<prefix>:<name>[@<version>]
```

`prefix` is lower-case kebab (`user`, `agent`, `adapter` …), `name`
is anything without whitespace or `@` (model names carry `/` and `.`), and
`version`, after the one `@`, is what pins the generator: a weights or
version digest, a dated snapshot, or a probe digest. For `agent:` it is the
slot a model-drift defence depends on (lacing#17), so the convention asks for it.

`@` is reserved: it is the version separator under every prefix, so a name
never contains one. `user:a@b.com` parses as name `a`, version `b.com`;
a handle that is an e-mail address has to be written without its `@`.

The check is **advisory** (lacing#17): writers already in production disagree
with the documented convention (`agent:` with no `@`, an application slug in
the `@` slot, prefixes nobody documented), and real data has to show the
census before anything starts rejecting. So:

- a value that is not of the `<prefix>:<name>[@<version>]` shape at all makes
  [`lacing.Provenance`](lacing.html.md#lacing.Provenance) emit a [`GeneratorIdWarning`](#lacing.generator_id.GeneratorIdWarning) at construction.

  Escalate it to an error with the warnings filter
  (`-W error::lacing.GeneratorIdWarning`), silence it the same way. Escalating
  also rejects *reads* of legacy rows, since the stores rebuild a `Provenance`
  on every read: it is a census tool, not a write gate;
- the convention-level findings (an undocumented prefix, an `agent:` without a
  version) are only reported by [`generator_id_findings()`](#lacing.generator_id.generator_id_findings), for a census:
  ```default
  Counter(f for a in annotations
          for f in generator_id_findings(a.provenance.was_generated_by))
  ```

Whether the `@` slot holds a digest or a slug cannot be told from the string
(a dated snapshot is neither hex nor a slug), so it is not checked here.

### Module Attributes

| [`GENERATOR_ID_SHAPE`](#lacing.generator_id.GENERATOR_ID_SHAPE)   | The shape every `was_generated_by` is checked against.                                          |
|-----------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`GENERATOR_PREFIXES`](#lacing.generator_id.GENERATOR_PREFIXES)   | The documented prefixes, each with what follows it.                                             |
| [`VERSIONED_PREFIXES`](#lacing.generator_id.VERSIONED_PREFIXES)   | Prefixes whose convention asks for an `@<version>`.                                             |
| [`MODEL_PREFIXES`](#lacing.generator_id.MODEL_PREFIXES)       | Prefixes whose generator is a model or service, so the output is AI-generated for a disclosure. |
| [`NON_MODEL_PREFIXES`](#lacing.generator_id.NON_MODEL_PREFIXES)   | a person, a format converter, the application's bookkeeping.                                    |

### Functions

| [`parse_generator_id`](#lacing.generator_id.parse_generator_id)(value)                         | Parse `value`, or return `None` when it is not of the generator-id shape.                                                                                                        |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`generated_by_model`](#lacing.generator_id.generated_by_model)(was_generated_by, \*[, ...])   | Whether `was_generated_by` names a model or service, or `None` when it cannot be told.                                                                                           |
| [`generator_id_findings`](#lacing.generator_id.generator_id_findings)(value, \*[, prefixes, ...]) | What `value` does differently from the documented convention; empty if nothing.                                                                                                  |
| [`owes_ai_disclosure`](#lacing.generator_id.owes_ai_disclosure)(was_generated_by, \*[, ...])   | Whether an artifact with this provenance must be disclosed as AI-made.                                                                                                           |
| [`warn_if_malformed`](#lacing.generator_id.warn_if_malformed)(value)                          | Emit a [`GeneratorIdWarning`](#lacing.generator_id.GeneratorIdWarning), pointed at the caller outside lacing, when `value` is not of the generator-id shape; return `value`. |

### Classes

| [`GeneratorId`](#lacing.generator_id.GeneratorId)(prefix, name[, version])   | A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.   |
|-----------------------------------------------------------------------------------------|---------------------------------------------------------------|

### Exceptions

| [`GeneratorIdWarning`](#lacing.generator_id.GeneratorIdWarning)   | A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.   |
|-----------------------------------------------------------------------|--------------------------------------------------------------------------------|

### lacing.generator_id.GENERATOR_ID_SHAPE *= '<prefix>:<name>[@<version>]'*

The shape every `was_generated_by` is checked against.

### lacing.generator_id.GENERATOR_PREFIXES *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'adapter': 'an import/export format adapter: \`\`adapter:<format>@<version>\`\`', 'agent': 'a model or service: \`\`agent:<model>@<version digest or snapshot>\`\`', 'fetch': 'a retrieval from an external source: \`\`fetch:<source>\`\`', 'processor': 'a lacing processor: \`\`processor:<name>\`\`', 'server': 'a server-side operation: \`\`server:<service>\`\`', 'system': "the application's own bookkeeping (project init, seeds, migrations): \`\`system:<operation>\`\`", 'transform': 'a pipeline transform: \`\`transform:<name>@<version>\`\`', 'user': 'a person acting through a UI or API: \`\`user:<handle>\`\`'}*

The documented prefixes, each with what follows it. `transform`, `server`,
`fetch` and `system` were in production before they were documented
(lacing#17).

### *class* lacing.generator_id.GeneratorId(prefix, name, version=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A parsed `was_generated_by`: `<prefix>:<name>[@<version>]`.

### *exception* lacing.generator_id.GeneratorIdWarning

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

A `was_generated_by` that is not of the `<prefix>:<name>[@<version>]` shape.

### lacing.generator_id.MODEL_PREFIXES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'agent'})*

Prefixes whose generator is a model or service, so the output is AI-generated
for a disclosure.

### lacing.generator_id.NON_MODEL_PREFIXES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'adapter', 'system', 'user'})*

a person, a format
converter, the application’s bookkeeping. Every other prefix (`transform:`,
`server:`, `fetch:`, `processor:` and undocumented ones) can name a model
call or not, so the string cannot tell (lacing#231).

* **Type:**
  Prefixes whose generator is known not to be a model

### lacing.generator_id.VERSIONED_PREFIXES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'agent'})*

Prefixes whose convention asks for an `@<version>`.

### lacing.generator_id.generated_by_model(was_generated_by, `*`, prefixes=frozenset({'agent'}), non_model=frozenset({'adapter', 'system', 'user'}))

Whether `was_generated_by` names a model or service, or `None` when it
cannot be told. A generated artifact’s AI disclosure is derived from this,
read from provenance rather than stored beside it (lacing#98, #61).

`True` for a model prefix (`prefixes`), `False` for a prefix known not to
be one (`non_model`), and `None` for anything else: a value not of the
generator-id shape (written before the convention, or by a tool that ignores
it: `"fal-ai/flux"`, `""`), and a prefix that may or may not wrap a model
call (`transform:`, `server:`, an undocumented one). So “cannot tell” never
reads as “no” (lacing#231). A prefix in both sets reads as a model (fail
closed). `None` is falsy: to decide whether to disclose, use
[`owes_ai_disclosure()`](#lacing.generator_id.owes_ai_disclosure), which fails closed, not `if`. A caller that knows
its own `fetch:` or `server:` sources are not models widens `non_model`.

```pycon
>>> generated_by_model("agent:stable-audio-open@sha256:9f2c")
True
>>> generated_by_model("user:thor")
False
>>> generated_by_model("fal-ai/flux") is None  # a model, maybe: cannot tell
True
>>> generated_by_model("transform:panel_to_clip.fal@1") is None
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.generator_id.generator_id_findings(value, `*`, prefixes={'adapter': 'an import/export format adapter: \`\`adapter:<format>@<version>\`\`', 'agent': 'a model or service: \`\`agent:<model>@<version digest or snapshot>\`\`', 'fetch': 'a retrieval from an external source: \`\`fetch:<source>\`\`', 'processor': 'a lacing processor: \`\`processor:<name>\`\`', 'server': 'a server-side operation: \`\`server:<service>\`\`', 'system': "the application's own bookkeeping (project init, seeds, migrations): \`\`system:<operation>\`\`", 'transform': 'a pipeline transform: \`\`transform:<name>@<version>\`\`', 'user': 'a person acting through a UI or API: \`\`user:<handle>\`\`'}, versioned=frozenset({'agent'}))

What `value` does differently from the documented convention; empty if nothing.

Advisory: nothing here rejects. `prefixes` is the set of known prefixes and
`versioned` the ones that ask for an `@<version>`; pass your own to check
against a wider or stricter convention.

```pycon
>>> generator_id_findings("agent:flux@sha256:9f2c")
[]
>>> generator_id_findings("agent:nw.graph")
["prefix 'agent' expects an @<version>"]
>>> generator_id_findings("test:doctest")
["undocumented prefix 'test'"]
>>> generator_id_findings("t")
["not of the shape '<prefix>:<name>[@<version>]'"]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### lacing.generator_id.owes_ai_disclosure(was_generated_by, `*`, prefixes=frozenset({'agent'}), non_model=frozenset({'adapter', 'system', 'user'}))

Whether an artifact with this provenance must be disclosed as AI-made.

Fails closed: `True` unless [`generated_by_model()`](#lacing.generator_id.generated_by_model) can tell it was not
made by a model, so a provenance that does not parse, or whose prefix may wrap
a model call (`transform:`, `server:`), is disclosed (lacing#231).

```pycon
>>> owes_ai_disclosure("agent:flux@sha256:9f2c"), owes_ai_disclosure("fal-ai/flux")
(True, True)
>>> owes_ai_disclosure("user:thor")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### lacing.generator_id.parse_generator_id(value)

Parse `value`, or return `None` when it is not of the generator-id shape.

```pycon
>>> parse_generator_id("agent:fal-ai/flux@sha256:9f2c")
GeneratorId(prefix='agent', name='fal-ai/flux', version='sha256:9f2c')
>>> parse_generator_id("adapter:textgrid")
GeneratorId(prefix='adapter', name='textgrid', version=None)
>>> parse_generator_id("thor") is None
True
```

* **Return type:**
  [`GeneratorId`](#lacing.generator_id.GeneratorId) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.generator_id.warn_if_malformed(value)

Emit a [`GeneratorIdWarning`](#lacing.generator_id.GeneratorIdWarning), pointed at the caller outside lacing,
when `value` is not of the generator-id shape; return `value`.

The advisory check [`lacing.Provenance`](lacing.html.md#lacing.Provenance) runs on `was_generated_by`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
