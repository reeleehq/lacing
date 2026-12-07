# lacing.testing

Test helpers that downstream packages can import (lacing#166).

`lacing.testing.postgres` is the per-test Postgres harness’s shared part.
`lacing.testing.alpha_contract` is the contract a Krippendorff’s alpha adapter runs in its
own tests (lacing#115).

### Modules

| [`alpha_contract`](lacing.testing.alpha_contract.html.md#module-lacing.testing.alpha_contract)   | The contract every Krippendorff's alpha adapter must meet (lacing#115).   |
|--------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`postgres`](lacing.testing.postgres.html.md#module-lacing.testing.postgres)               | The shared part of a per-test Postgres harness (lacing#166).              |
