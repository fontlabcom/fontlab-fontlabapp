---
this_file: WORK.md
---

## 2026-12-23 — Issue 280, T16 group A

Reviewed 43 Scriptmix commands at `904edba6`. The external `T16-a.tsv`
lists 40 REMOVE recommendations and three KEEP decisions. The two
background commands still need the Scriptmix checklist to call the App
clear operations. Sticker scope, confirmation, skips and counts also
belong to that checklist. No menu entries changed.

Anchor Studio, Anchor Transfer and Mark Attachment now check the displayed
targets before editing. The full duplicate finder and live rings open from
Anchor Studio. Component Studio and Nested Finder show up to 500 rows and
refuse filtered or over-limit writes. Component Audit rechecks reports and
opens bracket proofs. Glyph Labels shows whole-font candidates separately
from visible additions.

The focused run passed 1,336 tests and skipped 12 older Scriptmix hash
checks. Of eight fixtures for these rows, seven matched the requested
revision byte for byte. All eight retained Make Lower Unicase functions
matched by syntax tree. Independent review, Ruff F821 and diff checks
passed. Native drawing, Undo and hidden-cell selection remain unverified.

The single Python 3.11 `./test.sh -q` run finished before the disk
interruption with 17,503 passes, 22 skips, 20 failures and 8 errors.
The demo layers now expose the lock flag, legacy selection reads the
package ID only when required, and Anchor Studio opens both panels
through core scripting. Updated the API map for the affected modules.

All 14 regressions passed on targeted reruns. The demo and selection
suites passed 169 tests. The import boundary, both launchers and two
offscreen window checks passed after resuming in the existing UV cache.
Of the 14 remaining failures and errors, 11 match the supplied baseline.
The other three also failed on unmodified `eded8df` — the missing
`proof.reports.layer_links` API entry and both Vertical Metrics Refresh
button checks. Nine baseline failures did not recur. No second full run.

## 2026-12-23 — Issue 280, T06 shared masks

Scale, Shift and Replace check all owners of a separate mask, including
unselected layers. Clear uses the same protection rule on its captured
owners. A protected auxiliary keeps the shared mask intact in master-only
mode. Only requested foregrounds count as skipped. For example, the report
can say “a (Regular) — shares its background with locked layer Bold”.

FontLab window observers can change modification dates during notification.
Both writers keep the final date update and warn that recovery may leave
one Undo step without effect. Native history remains unverified.

The new checks failed before the fixes. All 352 focused App checks passed
on Python 3.11 with 97% statement coverage across the five changed modules.
Ruff F821 and independent review passed. The two Scriptmix commands were
checked in a temporary copy against this App source. All 158 G1 tests
passed there. The separate checkout was left unchanged.
Full Python 3.14 `./test.sh -q` returned 17,262 passes, 22 skips, 227 warnings,
12 failures and 8 errors. The sorted failure and error lines matched
`baseline-app-failures.txt` byte for byte.

## 2026-12-23 — Issue 280, T06 batch follow-up

Scale, Shift, Replace and both Clear scopes leave locked and automatic
targets out of a batch. Results list each skipped foreground once, including
owners of shared masks. The summary gives the count and first three reasons.
A protected single target gets a named refusal. An all-skipped batch writes
nothing. Clear previews the eligible rows. Mixed numeric edits require a
second click and reject a changed selection. App's immediate Replace reports
skips in the status bar. The separate Scriptmix panel has its own writer.

Eligible writes share one notification after checking the active Undo scope.
Clear now retains original layer order and embedded shapes for rollback.
All writers attempt recovery on write and finalization errors, restore
modification dates and retain recovery errors. Native Undo, Redo, layer
metadata, cache state and save/reopen still require live verification.

Regression checks failed before implementation, including a changed preview,
shared masks and notification failure. Python 3.11 passed 296 focused tests
with 97% statement coverage across 11 changed modules (minimum 92%).
Independent review and Ruff F821 passed. GitNexus rated the change critical.
Full Python 3.14 `./test.sh -q` returned 17,248 passes, 22 skips, 227 warnings,
12 failures and 8 errors. The sorted failure and error lines matched
`baseline-app-failures.txt` byte for byte.

## 2026-12-23 — Issue 280, T06 App review round 1

- Scale, Shift and Selection To All Backgrounds check the actual history
  layer for automatic generation. An embedded view reports `autoLayer=False`
  even when its owner is automatic. Replacement also checks new masks.
- Capture and the pre-write recapture reject locked foregrounds and masks,
  including unselected replacement destinations. Both Clear scopes check
  every mapped owner of a separate mask. Removing an emptied view again
  leaves any separate mask intact.
- Paste Glyph Order uses the first selected name. Deliver and Twins keep
  every distinct selected name in order, even with no displayed layers.
  Reports describe missing layers without guessing the cause.
- Updated the TGlyph, TMetrics, Text Holder and Glyph Browser directions.

Before the fixes, 17 background checks and four selection checks failed.
The editing refusal also mislabelled a missing layer without a location.
Focused Python 3.11 runs passed 930 tests with 10 pinned-source skips.
Statement coverage ranged from 84% to 100% across the 13 changed modules.
Ruff F821 and independent review passed. GitNexus rated the shared change
critical. No live FontLab, Undo/Redo or saved-font checks ran in this round.

The first full run caught a changed Raise Ascender refusal and four ignored
bytecode files under the old top-level `Scripts/`. Restored the legacy
wording and moved the cache intact outside the checkout. All 1,228 rechecks
passed. The final Python 3.14 `./test.sh -q` run with a temporary uv cache
and `HATCH_BUILD_NO_HOOKS=1` returned 17,212 passes, 22 skips, 227 warnings,
12 failures and 8 errors. All 20 test IDs and outcomes matched
`baseline-app-failures.txt` exactly.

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
| `plugins/snapshot.py:225–226` | Read the displayed layer for palettes and painting. Compare instance coordinates, shape IDs and width before refreshing. Bypass component and master caches for instances. |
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

### Fix round 2 — App selection audit

The shared reader and Near Miss keep readable occurrences in order and name
skipped glyphs in the status bar. An all-intermediate selection reports why
there is no layer to read. Writers refuse before mutation. Navigation needs
a location matching a master. Raise Ascender's All layers mode excludes the
generated `#instance` and still checks the stored targets.

The table groups repeated reads in the same operation. Paths are relative to
`src/fontlabapp`. All 20 callers using the default mode read the captured
occurrences. A separate destination or an exported file does not change the
selected layer.

| Default reader | Use |
| --- | --- |
| `components/recipes/model.py:108,112,114` | Component recipes |
| `contours/point_counts/native.py:126,130,132` | Contour point counts |
| `contours/svg_path/native.py:71,75,79` | SVG path export |
| `fonts/identity_tools/encoding_order/paste.py:97` | Insertion name for the order file |
| `fontui/contour_selection.py:32` | Preview before a separately guarded selection change |
| `fontui/teaching_writers/layer_metric_comparison.py:84,86,88` | Layer metrics comparison |
| `fontui/teaching_writers/node_slope_and_handles.py:346` | Copy node data |
| `masters/layers/compatibility/native.py:100,104,106` | Compatibility report |
| `masters/layers/show_all/native.py:82,84` | Show All Layers proof |
| `masters/node_report/native.py:100,104,106` | Node Report |
| `masters/point_counts/native.py:56,58,60` | Master point counts |
| `metrics/offset/capture.py:60,64,66` | Margin preview |
| `metrics/tabular_width/model.py:124,128,130` | Tabular Width report |
| `metrics/worksheet/capture.py:20,24,26` | Advance worksheet draft |
| `proof/context.py:90,94` | Context proofs |
| `studios/kerning_studio/selected_steal.py:245` | Default height only |
| `studios/layer_manager/deliver.py:453` | Source names for another font |
| `studios/layer_manager/twins.py:345` | Names for separately chosen masters |
| `studios/mark_attachment/cursive.py:325` | Export a cursive sample |
| `studios/proof_studio/session.py:37` | Selected names for Proof Studio |

| Writer using `editing=True` | Use |
| --- | --- |
| `masters/background/native.py:32` | Scale and shift. Replace checks its first source in `masters/background/selection.py`. |
| `contours/angularizzle/native.py:126`, `contours/nodes/duplicator/_capture.py:233`, `contours/selection/native.py:78` | Angularizzle, duplication, contour selection |
| `fontui/node_editor/duplicate.py:210`, `fontui/outline_editing.py:210,321` | Node and outline edits |
| `fontui/outline_routes/` | `align_and_distribute.py:362`, `curve_all_straights.py:163`, `overlap_nodes.py:196`, `reflect_horizontally.py:221`, `reflect_vertically.py:221`, `rotate_selection.py:219`, `straighten_all_curves.py:159` |
| `plugins/snapshot.py:310` | Filter targets |
| `studios/kerning_studio/` | `current_pair.py:29`, `selected_delete.py:23`, `selected_steal.py:141` |

Regression tests failed before each fix. Background scale and shift failed
the lock check while replace already passed. Tests now cover mixed and
all-null reports, stored-layer writes with a generated instance present,
unchanged and changed palette polls, and master versus intermediate navigation.

The focused App gate passed 3,736 tests with one Qt deprecation warning.
Full `./test.sh` exited 1 with 17,170 passed, 22 skipped, 227 warnings,
3 failures and 8 errors. All 11 IDs occur in `baseline-app-failures.txt`.
The remaining failures concern API names, the lifecycle source comparison
and shim generation. The eight errors concern the UI reader source comparison.
Nine baseline failures did not recur. No new failures or errors appeared.
Independent review passed. The sandbox blocked the requested graph path,
so the audit used the older `lanes-c` index and current source searches.
Live FontLab status display and instance invalidation remain unverified.
## 2026-12-23 — Developer demos (T12)

Moved 155 demos in 16 categories to `examples/demos/`. The source archive contains all 155 and no top-level `Scripts/`. Executable statements match the originals. Added a menu regression test, shortened the README and consolidated 204 open tasks into 103 checks in TODO.md.

`./test.sh -q` with a temporary uv cache and `HATCH_BUILD_NO_HOOKS=1` to avoid writing sibling version files returned 17,134 passes, 22 skips, 228 warnings, 12 failures and 8 errors. All 20 failing test IDs and outcomes match the supplied baseline. Ruff F821 passed. Native installation and Script panel execution remain unverified.

## 2026-11-24 — Release and planning review

`publish.sh` dispatches `release.yml` for the release tag. The PyPI job uses the `pypi` environment and GitHub OIDC. Shell syntax, workflow lint and a simulated release handoff passed. The owner still needs to confirm the publisher on PyPI.

The latest recorded arm64 Python 3.11 run passed 17,153 tests with 22 skips and 227 warnings. The Instamix 1.0.18 installer from `db3c804` is byte-identical in merge `8c48230`. Installed macOS and Windows checks remain open.

Two strict fly-january 0.2.1 builds produced 59 byte-identical files. The last documentation run passed 37 of 38 tests. `test_fly_assets_match_the_published_theme` still expects 0.1.1. Private Pages deployment remains owner-held.
