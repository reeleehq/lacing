# About this build

This documentation was built on **2026-12-21 02:12 UTC** from commit 36bb286 on branch main, for **lacing 0.0.153** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 36bb286b14e7614a439485011efaaf3e6ee1aa1f |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/lacing       |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/lacing                                                               |
| Run          | 50712255086                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 36bb286b14e7614a439485011efaaf3e6ee1aa1f (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme pydata_sphinx_theme) |
| accent        | #006e59                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.153, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/lacing && cd lacing
git checkout 36bb286b14e7614a439485011efaaf3e6ee1aa1f
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
