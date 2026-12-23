---
this_file: WORK.md
---

## 2026-12-23 — Issue 280, T25 linked sidebearings

- `src/fontlabapp/core/linked_metrics.py` reads the three metric links and checks the planned geometry in glyph coordinates. Its `shift` function allows a finite advance change and a single horizontal translation shared by nodes, anchors and components within the caller's tolerance. Structure, vertical position and the other component matrix fields remain checked. Unlinked layers keep their existing checks. Direct spacing edits retain their linked-target safeguards.
- `masters/layers/writer.py` checks the write before FontLab updates a linked layer and checks the settled layer afterwards. Reflect Horizontally, Reflect Vertically, Rotate Selection and Overlap Nodes use this path. Transform Studio, Align & Nudge, Outline Doctor and the other native writers share the comparison and messages. Rotate and Simplify explain missing selections and no-op plans.
- The initial scale, slant, Rotate Selection and shared contour regressions reproduced the false failures with fakes that restore linked metrics during update. Tests also cover unequal shifts, vertical drift, unlinked movement, partial movement, rounding, changed metadata and advance-only updates.
- The resumed focused run passed 741 tests with 6 skips. The Filter dialog follow-up passed all 25 tests in `tests/plugmix/test_plugmix_filter.py`.
- One `./test.sh -q` run passed 17,693 tests with 22 skips, 8 failures and 8 errors. Compared by test ID with `WORK/issue280/baseline-app-failures.txt`, 3 failures and all 8 errors matched. Nine baseline failures did not recur. Of 5 failures outside the baseline, the new helper's demo reference and the writer's public export were fixed after the run. All 4 focused demo and writer checks then passed. The full suite was not repeated.
- Three other failures outside the supplied baseline concern unchanged code. `test_guide_studio.py` expects “discard” where the UI says “revert”. `test_public_surface.py` reports three missing exports in `glyphs.names.model`. `test_wp07_behaviour_g14.py` expects “Refresh” where the connection panel says “Reload”.
- Offline checks only. Native FontLab, Undo and Redo remain unverified. Some legacy panels decide whether to preview the note from the operation's ability to change horizontal bounds, so a symmetric outline may get a note even when its bounds stay fixed.

<details>
<summary>Changed files — 64 source files, 23 test files, the demo, API map and this work log</summary>

- `examples/demos/Contours/` — `Transform Studio Demo.py`
- `src/fontlabapp/anchors/crossfont/` — `native.py`, `ui.py`
- `src/fontlabapp/anchors/panel/` — `ui.py`
- `src/fontlabapp/anchors/` — `writer.py`
- `src/fontlabapp/components/panel/` — `ui.py`
- `src/fontlabapp/components/` — `writer.py`
- `src/fontlabapp/contours/angularizzle/` — `_native_records.py`, `native.py`, `ui.py`
- `src/fontlabapp/contours/nodes/duplicator/` — `_write.py`, `native.py`, `ui.py`
- `src/fontlabapp/contours/panel/` — `model.py`, `ui.py`
- `src/fontlabapp/contours/raise_ascender/` — `_geometry.py`, `native.py`, `ui.py`
- `src/fontlabapp/contours/transform/` — `ui.py`
- `src/fontlabapp/core/` — `linked_metrics.py`
- `src/fontlabapp/fontui/node_editor/` — `ui.py`
- `src/fontlabapp/fontui/` — `outline_editing.py`, `outline_order.py`
- `src/fontlabapp/fontui/outline_routes/` — `add_extremes.py`, `align_and_distribute.py`, `correct_contour_direction.py`, `curve_all_straights.py`, `delete_close_points.py`, `delete_duplicate_contours.py`, `fix_zero_handles.py`, `interpolated_nudge.py`, `optimize_start_points.py`, `reflect_vertically.py`, `retract_handles.py`, `round_coordinates.py`
- `src/fontlabapp/fontui/teaching_painter/` — `polygon.py`
- `src/fontlabapp/fontui/teaching_writers/` — `node_slope_and_handles.py`, `node_table.py`
- `src/fontlabapp/masters/layers/` — `writer.py`
- `src/fontlabapp/metrics/panel/` — `model.py`
- `src/fontlabapp/plugins/filters/` — `apply.py`, `host.py`
- `src/fontlabapp/studios/` — `_contours.py`
- `src/fontlabapp/studios/advance_widths/` — `widths.py`
- `src/fontlabapp/studios/align_nudge/` — `tabs.py`
- `src/fontlabapp/studios/anchor_studio/` — `session.py`
- `src/fontlabapp/studios/anchor_transfer/` — `transfer.py`
- `src/fontlabapp/studios/component_studio/` — `_shared.py`
- `src/fontlabapp/studios/derived_glyphs/` — `_component_sets.py`, `_shared.py`, `default_figures.py`, `unicase.py`
- `src/fontlabapp/studios/mark_attachment/` — `_shared.py`
- `src/fontlabapp/studios/outline_doctor/` — `checks.py`, `model.py`, `session.py`, `tabs.py`
- `src/fontlabapp/studios/shape_generators/` — `angular.py`, `panel.py`
- `src/fontlabapp/studios/spacing_studio/` — `session.py`
- `src/fontlabapp/studios/transform_studio/` — `geometry.py`, `model.py`, `native.py`, `session.py`, `tabs.py`
- `src_docs/md/guides/` — `api-map.md`
- `tests/` — `_contour_fakes.py`, `test_anchor_writer.py`, `test_angularizzle_dialog.py`, `test_angularizzle_native.py`, `test_crossfont_anchors_native.py`, `test_linked_metrics.py`, `test_node_duplicator_dialog.py`, `test_node_duplicator_native.py`, `test_raise_ascender_backend.py`, `test_studio_advance_widths.py`, `test_studio_align_nudge.py`, `test_studio_anchor_studio.py`, `test_studio_component_studio.py`, `test_studio_contours.py`, `test_studio_derived_glyphs.py`, `test_studio_outline_doctor.py`, `test_studio_transform_studio.py`, `test_teaching_painter_polygon.py`, `test_wp05_outline_editing.py`, `test_wp05_route_behaviour_g16.py`, `test_wp05_shape_panel.py`
- `tests/plugmix/` — `test_filter_coordinates.py`, `test_plugmix_filter.py`
- `WORK.md`

</details>

## 2026-12-23 — Issue 280, T15 fix round 1

1. Both studios now place controls above results, followed by status and footer.
2. Selection to all glyphs explains replacement for every editable glyph in the current master by default or all masters by choice.
3. Preview counts use singular and plural forms. Background Tools reports each refusal once and restores the count on tab changes.
4. Create offers Grid and Perpendicular guides. Grid rows identify the glyph, master, guide name, action and coordinates.
5. Empty Copy and Edit tables show hints. Replace still lists removals when the source has no guides.
6. Selection-only contexts explain how to open a glyph and select nodes, components or whole contours for the chosen action.
7. Both windows have a 560 px minimum width and keep the shared studio text sizing.

All 581 focused checks passed. Four additional offscreen Qt checks covered all nine tabs with a dark palette. Ruff and git diff --check passed. No live FontLab session or full suite ran in this round.

## 2026-12-23 — Issue 280, T15 Guide Studio and Background Tools

Open either studio with `show()` from `fontlabapp.studios.guide_studio` or
`fontlabapp.studios.background_tools`. The two demo launchers use Fly.
The scripts and menu in Scriptmix remain unchanged.

| Old script | Studio and tab | Action and result checked | Test |
| --- | --- | --- | --- |
| Copy Guides Between Masters | Guide Studio · Copy | Copy guides to checked masters, add or replace, scale by width and skip invalid widths | [test_copy_merge_replace_and_width_refusal](tests/test_guide_studio.py) |
| Guide List Editor | Guide Studio · Edit | Apply edits to the first glyph, including adding and deleting rows across masters | [test_edit_first_glyph_all_masters_and_stale_refusal](tests/test_guide_studio.py) |
| Grid Generator | Guide Studio · Create | Grid Generator → Add guides leaves existing matches and refuses unsafe dependants | [test_grid_skips_matches_and_refuses_automatic_dependants](tests/test_guide_studio.py) |
| Perpendicular Guides | Guide Studio · Create | Perpendicular Guides → Add guides creates both the node perpendicular and component centres | [test_perpendicular_selected_nodes_and_component](tests/test_guide_studio.py) |
| Clear Glyph Guides | Guide Studio · Clear | Remove guides filters by name and direction and leaves hints in place | [test_clear_matches_name_direction_and_keeps_hints](tests/test_guide_studio.py) |
| Copy Outline To Mask | Background Tools · Copy to background | Copy replaces or appends contours in either mask form and leaves the foreground intact | [test_copy_when_masks_exist_then_replace_or_append_without_touching_body](tests/test_background_outline.py) |
| Selection To All Backgrounds | Background Tools · Selection to all masters | Replace backgrounds copies only whole selected contours to eligible glyphs in the current master | [test_whole_contours_replace_backgrounds_in_current_master_in_one_step](tests/test_background_broadcast.py) |
| Transform Background | Background Tools · Transform | Scale or Shift → Transform moves contours, components and separate mask anchors once | [test_transform_moves_only_masks_once_including_components_and_own_anchors](tests/test_background_transform_studio.py) |

The tests check expected results and history notifications with native-shaped
fakes. The grid preview lists line coordinates and counts in place of the old
outline overlay. Edits and perpendicular guides require a preview. Background
Tools rechecks the preview, names protected targets and writes shared masks
once. Selection keeps the original current-master default and adds an explicit
all-masters choice across the font. Transform refuses unchanged values and
anchor moves to the origin that would break Redo.

Offscreen Qt checks covered all nine tabs, including About, with no missing
help. The shell can size a window narrower than its footer. These pages give
the previews enough width for all buttons. The shared shell could account for
the widest footer when sizing other studios. The module map and demo references
also cover the existing `fontui.outline_group` omission. Existing studios were
left alone.

### Verification and shared issues

The initial 1,677 focused checks passed. The one full `./test.sh -q` run on
Python 3.14 returned 17,437 passes, 22 skips, 18 failures and 16 errors.
The run used a temporary uv cache, disabled bytecode writes and set
`HATCH_BUILD_NO_HOOKS=1` to prevent editable installs from writing generated
version files into read-only sibling repositories.

The run matched all 20 known failures and errors and added 14. T15 caused
one package-boundary failure. Both launchers now use the public
`fontui.identity_panel` factory to build their pages lazily. The guide
planner lives in `guides.rewrite.studio`. After the fix, 1,697 repository
checks and an additional temporary Qt teardown check passed. The full
suite ran only once, before this fix.

The 14 cases were run separately on the corrected tree and against the
same sources and tests extracted from commit `6d5f765` without T15. The
boundary test passed on both. Both runs gave the same 13 other failures
and errors outside the supplied baseline. These need attention in the
corresponding shared work.

- One lazy-import test fails because `features.identity_tools` loads
  `qt.help` and `qt.properties` when imported.
- Eight outline compatibility tests fail during setup when the help
  dictionary lacks `make_compatible`.
- Four encoding panel tests fail because the strict Qt fake rejects
  `setProperty` when help marks a label.

No FontLab session was used. Native Quick Help, Undo, Redo, rounding,
save and reopen, and the menu transition remain unverified.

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
