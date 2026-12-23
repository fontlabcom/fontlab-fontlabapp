---
this_file: WORK.md
---

## 2026-12-23 — Issue 260, per-glyph location

The editor uses the layer resolved by `flGlyphInfo`, including a null result.
Editing commands check `isEditable` before writing. Older hosts retain the
previous fallback at each site. Line numbers below refer to the original files
under `src/fontlabapp`, except for Plugmix.

| Site | Decision |
| --- | --- |
| `core/scripting.py` | Share `presented_layer`, `editable_layer` and `set_layer_override`. |
| `masters/layers/selection.py:144–145` | Read displayed layers by default. Writers request `editing=True` for both reads. |
| `masters/background/selection.py:50–51` | Check the first selected foreground occurrence only. |
| `guides/perpendicular/selection.py:60–61` | Check the first selected guide target only. |
| `masters/layers/navigation/native.py:81,141` | Compare public layer names and location coordinates separately from native data codes 96, 97 and 99. Verify the copied symbol and its neighbours. |
| `plugins/snapshot.py:225–226` | Read the displayed layer for palettes and painting. Refresh reused instance layers on each poll and bypass the component and master caches for them. |
| Plugmix `src/fontlab_plugmix/snapshot.py:116` | Resolve the same slot for palettes and painting. Use the displayed master's metrics and omit another master's zones. |
| Both packages, `tool.py`, `general.py`, `palettes/apply.py` | Check editability before tool selection, edit planning and Step and Repeat. |
| `contours/raise_ascender/_capture.py:36` | Check the displayed slot in Selected mode and the stored targets in All mode. Retain the old unnamed-slot refusal on legacy hosts. |
| `objects/json_data.py:436` | Unchanged. CurrentGlyph supplies a FontGate glyph to wrap, without a text slot. |
| `anchors/edit.py:158` | Unchanged. Dependency notification checks package glyphs by name, without text slots. |
| `fontui/teaching_writers/node_table.py:92` | Unchanged. The context maps a FontGate ID to a package glyph. |
| `fontui/teaching_painter/polygon.py:170` | Unchanged. The drawing context receives CurrentGlyph and its package only. |
| `fontui/teaching/host.py:107` | Unchanged. The preview target is a package glyph without an occurrence. |
| `masters/layers/navigation/native.py:145` | Unchanged. This saves the shared layer for restoration after replacing text. |
| `contours/near_miss/native.py:39` | Carry the displayed layer through geometry and master checks. Keep layer zero for Font windows and older hosts. |
| `proof/tabs/named.py:38,107,218` | Clear locations for master, single-row and multirow symbols. |
| `masters/text/proof.py:71` | Clear locations on master comparison symbols. |
| `masters/layers/brackets/native.py:44` | Clear locations on bracket proof symbols. |
| `masters/layers/show_all/native.py:107` | Clear locations for each named layer. |
| `kerning/group_proof/native.py:130` | Clear locations for the proof master. |
| `glyphs/case_coverage/proof.py:56` | Clear locations for each font's proof master. |

Fix round 1 reproduced the reported failures before each change. Coverage
includes Point Counts on a read-only occurrence, navigation with QPointF
data and a changed neighbour, reused instance geometry, and locked stored
targets. Tool bridges show every expected refusal in the status bar. Step
and Repeat returns refusal text without starting an edit.

Focused `./test.sh -q -rs` passed 3,708 tests with one Qt deprecation warning.
Python 3.11 used a temporary uv cache and `HATCH_BUILD_NO_HOOKS=1` to avoid
writes to read-only siblings. Independent review passed for all seven fixes.
Live FontLab verification remains open.

## 2026-11-24 — Release and planning review

`publish.sh` dispatches `release.yml` for the release tag. The PyPI job uses the `pypi` environment and GitHub OIDC. Shell syntax, workflow lint and a simulated release handoff passed. The owner still needs to confirm the publisher on PyPI.

The latest recorded arm64 Python 3.11 run passed 17,153 tests with 22 skips and 227 warnings. The Instamix 1.0.18 installer from `db3c804` is byte-identical in merge `8c48230`. Installed macOS and Windows checks remain open.

Two strict fly-january 0.2.1 builds produced 59 byte-identical files. The last documentation run passed 37 of 38 tests. `test_fly_assets_match_the_published_theme` still expects 0.1.1. Private Pages deployment remains owner-held.
