# About this build

This documentation was built on **2026-12-20 15:40 UTC** from commit 04474e5 on branch main, for **lacing 0.0.151** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.151) is behind the latest release on PyPI (0.0.152): `pip install lacing` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 04474e50d56974942b94d392c803397dcbcbbc2f |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/lacing       |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/lacing                                                               |
| Run          | 50644935422                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 04474e50d56974942b94d392c803397dcbcbbc2f (in the history of the built commit) |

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

Latest release: 0.0.152, newer than the documented version (0.0.151).

## Reproduce

```bash
git clone https://github.com/reeleehq/lacing && cd lacing
git checkout 04474e50d56974942b94d392c803397dcbcbbc2f
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
