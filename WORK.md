---
this_file: WORK.md
---

## 2026-12-23 — Developer demos (T12)

Moved 155 demos in 16 categories to `examples/demos/`. The source archive contains all 155 and no top-level `Scripts/`. Executable statements match the originals. Added a menu regression test, shortened the README and consolidated 204 open tasks into 103 checks in TODO.md.

`./test.sh -q` with a temporary uv cache and `HATCH_BUILD_NO_HOOKS=1` to avoid writing sibling version files returned 17,134 passes, 22 skips, 228 warnings, 12 failures and 8 errors. All 20 failing test IDs and outcomes match the supplied baseline. Ruff F821 passed. Native installation and Script panel execution remain unverified.

## 2026-11-24 — Release and planning review

`publish.sh` dispatches `release.yml` for the release tag. The PyPI job uses the `pypi` environment and GitHub OIDC. Shell syntax, workflow lint and a simulated release handoff passed. The owner still needs to confirm the publisher on PyPI.

The latest recorded arm64 Python 3.11 run passed 17,153 tests with 22 skips and 227 warnings. The Instamix 1.0.18 installer from `db3c804` is byte-identical in merge `8c48230`. Installed macOS and Windows checks remain open.

Two strict fly-january 0.2.1 builds produced 59 byte-identical files. The last documentation run passed 37 of 38 tests. `test_fly_assets_match_the_published_theme` still expects 0.1.1. Private Pages deployment remains owner-held.
