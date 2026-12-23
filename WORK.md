---
this_file: WORK.md
---

## 2026-12-23 — 1.2.44 release preparation

The branch adds Guide Studio and Background Tools, expands the other studios,
and updates editing for FontLab 9.2 masks, locked layers and linked metrics.
Developer demos moved to `examples/demos/`. The release notes cover the
changes since v1.2.43.

The T40 record below reports 1,299 focused passes and six skips. Its broader
run reported 18,421 passes, 22 skips, 13 failures and eight setup errors.
All 85 tests in the four files affected by the additional Markdown and batch
failures passed separately in the cached App test environment. Later commits
include offline regression cases for the Qt window-list crash and macOS
hotkey lifecycle and restore pinned bytes for the shim, lifecycle and batch
checks. No application tests were rerun for this documentation pass.

Release-heading, historical-entry and checklist checks passed. The
documentation suite did not pass under the default Python 3.9 environment.
It lacked the locked dependencies and reported a checksum mismatch for the
existing generated JavaScript bundle. A read-only rerun of two site tests on
Python 3.13 passed the search check against the checked-in output, but the
rendered API map lacked modules already present in the source map. The search
test still expects the old module count. Repeat in the locked environment
against freshly built output after reconciling that expectation.

CI at the release commit, GitHub release files, PyPI, the published site,
installed FontLab behavior, Windows and the light theme still need
verification. See [TODO](TODO.md).

## 2026-12-23 — Issue 280, T40

Align and Overlap bind selected background views directly. A foreground
preview followed by a switch to an embedded background stops before history.
Master-only outline actions, Angularizzle and all-layer duplication require
foreground. Duplicate Nodes and Two Handles compare the captured view on
Apply. Unicase uses the shared plural helper for glyphs and layers.

Offline regressions failed before the fixes. The focused run passed 1,299
tests with six skips. All 19 targeted cases passed after the final adjustment.
Independent review, Ruff F821 and diff checks passed.

Ran `./test.sh -q` once with existing Python 3.11 and editable sources on
PYTHONPATH in place of uv editable installs. 18,421 passed, 22 skipped,
13 failed and eight setup errors. Lifecycle, shim generation and the eight
B09 reader errors match T38. Eleven additional failures involved Markdown
and isolated batch children. All 85 tests across the four affected files
passed in the cached App test environment. Native behavior remains untested.

## 2026-12-23 — Issue 280, T38, review 15 findings 5–8

Source paths start at `src/fontlabapp/`. Test files are in `tests/`.

### 5. Existing anchors at the origin

Seven linked writes reported success after moving an existing pin to (0, 0).
The writers now check surviving pins before subtracting the linked shift.
They use native IDs or the fixed pin order in Transform Studio snapshots.
New pins and pins that stayed at the origin are allowed. Transform refuses
a move that rounds both axes to zero before history. An unexpected move
after settlement names the pin and advises Undo.

- Files include `core/linked_metrics.py`, `anchors/writer.py`,
  `masters/layers/writer.py`, `studios/anchor_studio/session.py`,
  `studios/outline_doctor/session.py` and
  `studios/transform_studio/{geometry,session}.py`.
- Eleven cases passed in `test_anchor_writer.py`, `test_studio_anchor_studio.py`,
  `test_studio_layer_manager.py`, `test_studio_outline_doctor.py`,
  `test_studio_transform_studio.py` and `test_wp05_route_behaviour_s6.py`.
  They cover Twins, Deliver, both rounding routes, unselected pins,
  diagonal rounding and the unchanged origin found in independent review.

### 6. Rotate and Reflect on a background

All three commands wrote to the foreground after switching to a mask with
the same layer name and ID. They now reject geometry views before resolving
names. All three cases passed without a write or history call.

- Files are `fontui/outline_routes/{rotate_selection,reflect_horizontally,reflect_vertically}.py`.
- Tests are in `test_wp05_route_behaviour_g16.py`.

### 7. Round Coordinates and locks

T36 already blocked the reported writes through existing locks. Four cases
still blocked valid work because a locked attachment or an unchanged outline
was present. Both planners now check the actual edits after excluding attached
offsets. A locked target skips the named layer. Other layers still round.

- Files are `contours/writer.py`, `core/outline.py`,
  `fontui/outline_routes/round_coordinates.py`,
  `studios/outline_doctor/{fixes,session}.py` and
  `studios/transform_studio/session.py`.
- Seven cases passed in `test_wp05_outline_editing.py` and
  `test_wp05_route_behaviour_s6.py`, including mixed batches and repeat Apply.

### 8. Whole-layer previews

Transform, Slant and Smart Slant now retain the immutable plan for explicit
previews. A changed outline, hint exclusion or master scope requires a new
preview before writing. Immediate actions still work without a preview.

- The change is in `studios/transform_studio/tabs.py`.
- Five cases failed before the fix and passed afterwards in
  `test_studio_transform_studio.py`.

### Offline checks

All 26 regression cases passed. The wider run passed 2,098 tests with 10
skips. Statement coverage ranged from 87% to 100% across 15 changed modules
(96% combined). Ruff 0.14.10 F821 and diff checks passed. The lane's existing
GitNexus index predates this checkout. Its change analysis reported critical
impact across 31 processes. Caller checks used the current source.

Full offscreen arm64 Python 3.11 results with `python -B -m pytest -q -p no:cacheprovider`

| Run | Passed | Failed | Setup errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Before | 18,386 | 2 | 8 | 22 |
| After | 18,411 | 2 | 8 | 22 |

An intermediate run caught an API map mismatch. The new helpers are now
private. All 42 API facade checks passed. The final run matched all ten
baseline failure and error IDs and their assertion details. They concern
the lifecycle source hash, generated shim and B09 reader hash. The 22 pinned
source checks passed separately with the Scriptmix and Examples paths set.
Native FontLab Undo, Redo and saved reopen remain untested.

## 2026-12-23 — Issue 280, T35b Angularizzle retained elements

Linked previews now reset every retained element to its opening transform
before settlement. Shape IDs distinguish retained elements from replacement
outlines. Cancel checks retained elements against the exact opening record.
Failed previews still use the previous verified placements for rollback.

The rounded T35 double passed Process 100 followed by 16 or 80. The original
fractional double still failed both with a common shift discrepancy of
2.84 × 10⁻¹⁴ units. Angularizzle now allows 1e-12 units in the linked Process
displacement check. Cancel and ordinary readback remain exact.

Four native-double tests failed before the fix. All 95 passed afterwards.
Offscreen dialog clicks with both doubles kept Cancel enabled and returned
the empty element from 268 through 506 and 506 to 268. The focused run
passed 607 tests, with 96% and 98% statement coverage on the two changed
modules. Ruff 0.14.10 F821, formatting and diff checks passed. Live FontLab
verification remains open.

Full offscreen arm64 Python 3.11 runs went from 18,279 to 18,284 passes.
Both had 22 skips, two failures and eight setup errors. All ten test IDs
and assertion details matched. The failures concern the lifecycle source
hash and generated shim. The setup errors concern the UI B09 reader hash.

## 2026-12-23 — Issue 280, T35 Angularizzle on stored outlines

Angularizzle compares generated segments in order and maps each position
difference through the owning shape's inverse linear transform. Only new
geometry may differ by half a local unit per axis plus 1e-9. After publication
it checks the staged paths and fingerprint exactly, allowing the existing
common horizontal shift for linked metrics. The next Process checks the
verified stored snapshot and samples the original input. Restore uses the
opening clone even when the last preview has identical coordinates but
different raw flags. The colour mark remains.

The shared shape record ignores regenerated component contour and node IDs.
It retains component coordinates, flags, names, references and placement,
including on linked layers. Real outline IDs remain in the fingerprint.
The Background tools consume the same record.

### Audit of both failure modes

Paths are relative to `src/fontlabapp/`.

| Place | Verdict |
|---|---|
| `contours/angularizzle/` | Fixed staging, readback, repeat Process, exact Restore and component fingerprints. |
| `studios/shape_generators/angular.py` | Refresh counts from stored results after Process, discard and Restore. |
| `studios/shape_generators/app.py`, `panel.py` | Host and dispatch to operation-specific editors. No separate node comparison. |
| `studios/shape_generators/comb.py`, `sandblast.py` | Both already compare contour sizes, on-curve status and local coordinates within half a unit per axis. |
| `studios/shape_generators/medial.py`, `myanmar.py` | The shared glyph copy writer checks contour counts and widths. |
| `studios/shape_generators/sansomatic.py` | Checks shape and contour counts and advance. |
| `studios/_contours.py` | Already checks local axes separately and component matrices independently. |
| `studios/transform_studio/` | Fixed scaled and diagonal rounding for node moves and baked transforms. Capture local positions before linked updates, then verify placement. Component snapshots exclude derived contours. Align & Nudge shares this route. |
| `studios/outline_doctor/` | Checks counts, flags, grid positions or coincident handles. Delete Close Points compares surviving originals exactly. No component contour identities. |
| `contours/raise_ascender/` | Fixed exact fractional setter comparison. Skip unchanged nodes and verify moved nodes locally. The existing final check already uses the staged clone. |
| `contours/nodes/duplicator/` | Restores captured coordinates after insertion rounds them. Keep exact copy verification and own-node identities. |
| `contours/transform/` | Already checks baked positions per axis. Component transforms are checked separately. |
| `contours/selection/`, including its panel | Selection changes only. Identity checks use own paths. |
| `contours/affine.py`, `extent.py`, `reflect.py` | Detached computation or measurement only. |
| `contours/copy.py`, `writer.py`, `panel/` | Copy construction, metadata repair and shared dispatch. No separate exact fractional readback. |
| `contours/dangerous_offcurves/`, `near_miss/`, `point_counts/`, `svg_path/` | Inspect own geometry and skip component contours in repeat reads. |
| `contours/nodes/coordinates.py`, `nodes_near_zones/`, `open_contours/` | Measurements, reports or glyph selection only. |

### Offline verification

Rounding new nodes and regenerating component IDs in the doubles exposed
31 failures before the fix. All 90 Angularizzle native-double tests passed
afterwards. A separate Qt affine check covered the reported S coordinate,
four transforms including shear and reflection, and both half-unit limits.
The two focused runs passed 1,904 and 196 tests. Statement coverage reached
96–100% on all nine changed production modules. Ruff 0.14.10 F821 passed.
Independent review found no remaining blockers. Live FontLab verification
on S and quotesinglbase remains open.

Full offscreen arm64 Python 3.11 runs used the same existing environment
with `python -B -m pytest -q -p no:cacheprovider --tb=short`. Passes rose
from 18,251 to 18,266. Both runs had 15 failures, 8 errors and 22 skips.
All 23 failing test IDs and causes matched. Eleven passed separately with
Markdown and editable Fontport in an existing cached environment. The
other failures concern the Geometry Audit API map and tab width, lifecycle
source hash and generated shim. All eight errors concern the UI B09 reader
source hash.

## 2026-12-23 — Issue 280, T37 review R15

Each finding reproduced before its fix. Source paths below start at
`src/fontlabapp/`. Test files are in `tests/`.

- **3** · `studios/_records.py` and `studios/layer_manager/{_shared,deliver,twins}.py`
  freeze the chosen source and target content and the Unicode assignments.
  `test_studio_layer_manager.py` covers changed Unicode, outlines, advance,
  anchors, notes, shape IDs, style and node positions before creation or history.
- **4** · `studios/component_studio/build.py` uses `studios/_records.py`
  to compare Check with Build before calling the builder.
  `test_studio_component_studio.py` covers a new target, changed glyph and
  layer IDs, contours, width and fresh wrappers with matching IDs.
  The first full run after the fix exposed one shared fixture mismatch.
  In `test_wp05_derived_outline.py` a replacement now gets a new ID so
  it differs from a rewrapped layer. Both cases passed in a 65-test run.
- **9** · `guides/rewrite/studio.py` checks all expected guides after
  notification. `test_guide_studio.py` injects lost and duplicate guides
  for Clear, Copy and Edit. Each mismatch names the layer and advises Undo.
- **10** · `guides/rewrite/{studio,model}.py` skip locked targets in the
  preview and refuse a changed lock before history. `test_guide_studio.py`
  covers mixed targets, lock changes and Perpendicular.
  `test_guide_rewrite.py` checks both writer entry points.
- **11** · `studios/component_studio/{_shared,build}.py` recheck All masters.
  `test_studio_component_studio.py` adds Heavy after Decompose or Build preview.
- **12** · `studios/kerning_browser/pairs.py` rechecks the font and the
  selected master's stored pair on row selection. `test_studio_kerning_tools.py`
  covers another font, a changed pair and zero kerning reads while typing
  in either filter.

Offscreen arm64 Python 3.11 passed 684 focused tests with the sibling
Scriptmix and Examples checkouts. Statement coverage ranged from 90% to
100% across the nine changed modules. Ruff 0.14.10 F821 and diff checks
passed. GitNexus rated the changes high risk using the older `ac08453`
index. Current source and focused tests supplied the caller checks.

The full suite went from 18,264 to 18,302 passes with 22 skips on both
runs. Both failures (lifecycle source hash and generated shim) and all
eight setup errors (UI B09 reader source hash) matched by test ID and
assertion text. Native FontLab and Undo/Redo were outside this run.

## 2026-12-23 — Issue 280, T36 menu command fixes

The same 24 regression cases failed on clean source at `5738e6f87f78`
and passed on the patched source. The two pytest processes used the same
updated doubles and loaded App from different verified paths. The original
tree was an existing clean checkout at the same commit.

1. **Native identity.** `core/scripting.py` compares native IDs across reads.
   Fixed `fontui/outline_studios.py`, `fontui/raise_ascender.py` and
   `studios/spacing_studio/staged.py`. The search also covered identity,
   membership, index lookup and Python IDs across App. Related fixes reached
   Outline Doctor, Node Editor preview, Transform Studio, kerning, widths,
   anchor transfer, linked metrics, derived components, background rollback,
   Raise Ascender history and filter and palette plugins. Python-only
   records and retained Qt receivers keep their own identity rules.
   `_contour_fakes.py` issues fresh wrappers for packages through nodes
   and anchors. `test_outline_wrapper_identity.py`, `test_wp05_outline_studios.py`,
   `test_wp05_raise_tab.py`, `test_studio_spacing_studio.py`, `test_linked_metrics.py`
   and the plugin tests exercise re-reads, changed targets and previews.
   The shared shell ran all four Align and Nudge actions and all three
   shared Transform Studio actions with panel doubles.

2. **Protected targets.** `masters/layers/selection.py`, `contours/writer.py`,
   the outline routes, `fontui/outline_editing.py`, the Outline, Interpolation
   and Transform studio sessions and tabs, Node Duplicator and Raise Ascender
   now keep protected targets out of edits and name skips. Compatibility
   checks skip the entire glyph. Glyph history also excludes owners of
   automatic layers, including ones outside the chosen master. A write
   that would rebuild an automatic dependant can still be refused.
   Align keeps free selected shapes editable beside a locked shape.
   Mixed and fully protected selections, changed locks and history targets
   are covered in `test_wp05_outline_editing.py`, `test_wp05_outline_compatibility.py`,
   `test_studio_interpolation_doctor.py`, the outline panel and writer tests,
   `test_raise_ascender_backend.py` and the node duplicator tests. The
   selection contract tests include `test_layer_selection.py` and
   `test_wp07_behaviour_g8.py`.

3. **Plain results.** `fontui/node_editor/ui.py` and `session.py` report
   insertions, skips, linked metrics and pending updates. Other raw
   error responses surfaced in Component Studio builds and locks
   (`core/scripting.py`), `glyphs/creation.py` and `font_file_drop_shelf.py`.
   Covered by `test_fontui_node_editor.py`, `test_node_editor_session.py`,
   `test_studio_component_studio.py`, `test_glyph_creation.py` and
   `test_profile_drag_panels.py`.

4. **Confirmation.** `studios/derived_glyphs/unicase.py` uses the trimmed
   family name, the file name or “this font”. `test_studio_derived_glyphs.py`
   checks all three and cancellation. The App search found no other
   confirmation with this font-name problem.

5. **Empty previews.** The outline, compatibility and node tab controllers
   withhold Apply and give the available reason. The WP05 outline tests
   cover Short curves, Simplify, Nodes, Clean up, Zero handles and
   Make Compatible with unequal contour counts. `test_fontui_node_editor.py`
   checks Duplicate nodes and Two handles after an earlier valid preview.
   Raise Ascender also rejects an empty preview. The UI tests cover F1 help.

Offscreen arm64 Python 3.11, with the existing App and sibling sources,
ran `python -B -m pytest -q -p no:cacheprovider --tb=short`. The patched
run used a dedicated temporary test directory. The full suite gained
64 passes. The failing test IDs and assertion text matched after normalizing
the two checkout paths.

| Source | Passed | Skipped | Failed | Setup errors |
| --- | ---: | ---: | ---: | ---: |
| Clean | 18,262 | 22 | 4 | 8 |
| T36 | 18,326 | 22 | 4 | 8 |

Existing failures concern the Geometry Audit API map and tab width,
the lifecycle source hash and the generated shim. All eight setup errors
come from the worker hash in `test_ui_b09.py`. Public names matched the
original source in all 49 touched production files. The focused run with
Scriptmix passed 2,952 tests. Statement coverage was 95.3% overall and
87–100% per changed module. Ruff 0.14.10 F821 and diff checks passed.
Independent review checked protected writes and empty previews. The
existing GitNexus index predates this checkout, so the impact report
was checked against source. Native FontLab and real Undo remain untested.

## 2026-12-23 — Issue 280, T34 element transform history

After history initialisation, `core.history.glyphs.commit` now captures stale
layers and their owners together before mutation. The empty `Before <title>`
step preserves the transforms missing from font-level history records.
Angularizzle uses the same helper before its first live preview. Repeated
previews and Cancel keep their existing history calls.

Transform Studio, Outline Doctor and Component Studio use App Shell history.
The component and contour writers and the four selection and rounding routes
use the shared layer writer. Both paths already reach `commit`. The standalone
`studios._contours.write_selection` has no App command caller, and
`core.scripting` does not write element transforms.

Component Studio reports edited components and distinct glyphs in a sentence.
Build counts successful layers when the builder omits resolved components.
Undo labels stay unchanged.

Offscreen arm64 Python 3.11 passed 721 focused tests including the API map,
public exports and pinned Scriptmix checks. Statement coverage ranged from
96% to 100% across the nine changed production modules. Ruff 0.14.10 F821
and diff checks passed. Native Undo and Redo were outside this source run.

The full suite went from 18,252 to 18,263 passes with 22 skips on both
runs. Both failures and all eight errors matched by test ID and assertion
cause. The existing failures concern the lifecycle source hash and generated
shim. The eight setup errors concern the UI B09 reader source hash.

## 2026-12-23 — Issue 280, T32 nine-master previews

Mark Attachment and Anchor Cloud share Contour Order’s wrapping layout,
common scale and full master names on hover. Width Chart fits labels to
the axis spacing. Show ink area wraps the legend. Component Audit shows
the master count for complete matches and names for partial matches.

Offscreen focused tests passed 401 with six Scriptmix hash checks skipped.
The single test.sh invocation stopped before pytest when the sandbox
blocked the sibling Pens version write. Direct pytest in the existing
Python 3.14 environment passed 18,118 and skipped 22. All 12 failures
and eight errors matched the baseline by test ID. Ruff F821 and diff
checks passed. Native FontLab was outside this round.

## 2026-12-23 — Issue 280, T33c review R14

The adjacent `T33c.tsv` lists the assigned reproductions, fixes and test
names. Component Studio and the standalone panel compare the complete
reviewed plan before history, including hidden component identities,
placements and formula slots. Offsets also compares the source, scale and
master choices. Its attachment message distinguishes unchanged components.

Linked read-back rejects a reverted move supported only by the moved
object. A width-only link needs multiple objects moving together and a
matching advance change. Fractional points can round before and after the
move. A moved pin that settles at the origin triggers Undo guidance.
Background transforms verify all masks together after notification.

Anchor deletion checks the editable layers for ticked names and the full
master set. Whole font ignores edits to the unused glyph list. From glyph
waits 250 ms before planning and reads completions on Refresh. An unrelated
new glyph no longer blocks Copy. The census test now checks both counts.

- Initial focused gate passed 657 with six optional hash checks skipped.
- One `./test.sh -q` run passed 18,155 with 22 skips, five failures and
  eight errors. The supplied baseline accounts for two failures and all
  eight errors. The other failures exposed the cross-font common shift,
  missing Undo guidance for a distorted rotation, and public names for
  internal snapshot helpers.
- After those three fixes, all three failing cases passed. The expanded
  focused run passed 955 with the same six skips. No second full run.
  No live FontLab, Undo or Redo verification.

## 2026-12-23 — Issue 280, T33d independent review R14

All five assigned findings reproduced before the fixes.

- **1 · Fixed.** Angularizzle stages linked previews from the opening
  placements. Both passes leave the component x, anchor x and advance at
  (506, 528, 1106). Cancel verifies restoration to (268, 290, 868), with
  the intentional mark retained. If the host moves an unsettled layer on
  Cancel, verification reports the difference.
  `test_linked_apply_repeat_and_cancel_preserve_fences`
- **7 · Fixed.** Transform Studio, the standalone selection panels and
  Outline Doctor check live targets, scope, skips and planned changes
  against preview values before opening history. Unchanged inputs and
  immediate angle presets still work.
  `test_rotation_only_writes_reviewed_selection`,
  `test_rotate_rejects_new_node_with_same_attached_mark`,
  `test_round_refuses_an_extra_off_grid_node_since_preview`,
  `test_rotate_preset_with_same_angle_uses_current_selection`
- **8 · Fixed.** Embedded Round Coordinates checks component identity,
  base, source and hint state. Only proposed offset moves require
  unlocked components.
  `test_round_refuses_retargeted_or_newly_eligible_offset`,
  `test_round_when_locked_attachment_is_on_grid_then_round_free_offset`
- **Outline Doctor · Fixed.** Five linked bases share one count of
  component users. The preview reuses the plan and matches native IDs.
  `test_linked_preview_reuses_one_component_user_count`,
  `test_linked_preview_matches_component_id_across_wrappers`
- **Transform Studio · Fixed.** Skipped marks show the base and the
  component number, excluding outlines from the count.
  `test_attached_mark_row_names_base_and_occurrence`

The focused Python 3.11 run passed 809 tests. The single offscreen
`./test.sh -q` run used the existing Python 3.14 environment. A temporary
launcher reused the four verified editable installs without reinstalling.
18,141 passed, 22 skipped, 13 failed and 8 errored. Eleven failures and
all eight errors matched the supplied baseline. Its API map failure did
not recur. The other two failures were Angularizzle canvas cases whose
fixture lacked the opening record. After adding the empty unlinked record
to that fixture, all 174 canvas and Angularizzle tests passed in the same
environment. The full suite was not repeated. Ruff F821 and
`git diff --check` passed. No FontLab session.

## 2026-12-23 — Issue 280, T33f

Guide Studio checks stored additions after notification, reuses preview data
and limits Create to 500 displayed rows while checking the full plan. Layer
Manager checks reviewed metric links, distinguishes mask views and backs up
unassociated body layers. Vertical Metrics checks deadlines within both glyph
readers. The displayed-layer suffix test confirms T28c already addressed R14
finding 17. See `../T33f.md` for the individual reproductions and tests.

Focused tests passed 705 with one optional source check that passed separately.
One offscreen full run using the existing editable UV environment passed 18,171
and skipped 22. All 11 failures and 8 errors matched the baseline. No FontLab
session was used.

## 2026-12-23 — Issue 280, T28a component and anchor tools

Component Studio and Component Audit > Nested show the first 500 rows
and report the scope of Apply. They recheck the complete plan, including
the hidden tail. Active filters still block writes. The shared writer
keeps one Undo step. Build lists the first error for a large recipe set
and keeps FontLab’s own builder history after adding missing layers.

Cloud View redraws when the anchor changes. Both drawing tabs check
their live inputs before painting. From glyph clears stale rows and
completion and disables Copy even if the source changes during planning.
Rename waits 250 ms after typing before the font scan and lists automatic
glyphs that block a rename. No new controls.

- With nine masters and 8,800 components, median times for three offscreen
  refreshes including scan, plan and table fill were 46 ms for Decompose,
  75 ms for Set locations, 107 ms for Copy offsets and 300 ms for Unnest.
  The first three used 489 composites with two components per layer.
  The nested fixture had 8,784 nested components. Unnest including live
  checks and reload took 550 ms. These are fake-font measurements.
- Regression tests failed first. The focused run passed 577 and skipped
  six optional hash checks for an earlier Scriptmix revision. All 32
  ported definitions for the nine component scripts matched 623a5f64.
- One `./test.sh -q` run passed 18,089 and skipped 22. Both failures
  (font UI lifecycle and shim generation) and all eight test_ui_b09
  errors matched the supplied baseline by ID. No new failures.
- The adjacent `T28a.tsv` lists all 13 menu recommendations. No live
  FontLab session or native Undo verification.

## 2026-12-23 — Issue 280, T28c

Layer Manager now reuses automatic-layer facts while typing a backup suffix
and checks them again before writing. Six keystrokes cause one delayed preview
and zero additional full scans. Anchor Transfer, Guide Studio, Derived Glyphs
and Kerning Browser also delay expensive reads or filter captured results.
Studio completion messages use action verbs and counts. Component Studio
remains with its owner. See `../T28c.md` for the handoff and menu verdict.

Focused tests passed 1,209 with one skip. The single offscreen full run in
the existing editable UV environment passed 18,084 with 22 skips, 12 failures
and 8 errors. Nineteen matched the baseline. The new studio import failure
was fixed by sharing a studio count formatter. The expanded focused run
including package boundaries and the API map passed 1,226 with one skip.

## 2026-12-23 — Issue 280, T26m merge with issue280

Attached components stay out of individual moves. The remaining edits
retain linked sidebearing previews, result notes, tooltips and read-back.
A mixed Position test verifies a common shift without a direct write to
the attached mark. The older component panel clears the previous linked
glyph tooltip when the new preview contains only attached components.

- Resolved `components/panel/ui.py`, `fontui/outline_editing.py`,
  `studios/component_studio/_shared.py` and both `session.py` and `tabs.py`
  in `studios/outline_doctor` and `studios/transform_studio` under `src/fontlabapp`.
- Kept both sets of tests in `tests/test_wp05_route_behaviour_g16.py`.
  Added coverage in `tests/test_component_panel.py` and
  `tests/test_studio_component_studio.py`. Both logs follow. The API map
  matches the integration version at `604eac2` pending regeneration.
- 896 focused tests passed. One `./test.sh -q` run had 18,019 passes,
  22 skips, 3 failures and 8 errors. All 11 IDs matched the supplied
  baseline. The API map check reports the four T26 attachment names in
  `core.scripting`. The other failures are lifecycle and shim generation.
  All eight errors are in `test_ui_b09.py`.
- Independent review and whitespace checks passed. No FontLab session or
  Git writes. Removed the test runner’s temporary editable environment
  from the designated UV cache.

## 2026-12-23 — Issue 280, T26 and review 13 group C

- **Component moves.** Position, Align by anchor and the older component
  panels use the target layer’s VFJ elements once per planning pass.
  A matching element index and base identify each attached component,
  including repeated bases. Unreadable records retain the normal write
  and read-back check. The tests simulate an offset snapping back on update.
- **Selection and rounding.** Align & Nudge, Rotate & reflect, Round
  Coordinates and their older panels leave attached components out of
  writes and selection bounds. The row and F1 help direct the designer to
  the anchor. An all-attached plan disables Apply. A changed attachment
  invalidates the preview. Locked layers and locked free components keep
  their existing protections. Whole-layer transforms, including slant,
  still move the base and anchors together. Node-only nudges need no change.
- **Anchor deletion.** Changing glyphs, scope or masters clears the preview
  and ticks. Tests cover switching masters from another tab and gaining a
  glyph while Whole font is selected.
- **Opening Component Studio.** Above the existing eight-name display
  limit, Show selection or Refresh loads recipes and the first visit to
  Position loads offsets. The 501-glyph test verifies no initial VFJ reads.
- **CSV import.** Typing or clearing a path immediately discards the old
  rows and permission to edit automatic bases. Import stays off until a
  fresh preview loads.
- **Already covered.** Shared GlyphTargets preserves long selections.
  Anchor Studio already warns that Undo cannot restore rebuilt anchors
  and locks. The shared refresh and preview messages were already updated.
  Review 13 lists no other group C wording or test changes. The Position
  checklist flags and numeric cell alignment were checked separately
  offscreen. PySide reports the existing integer alignment deprecation.
- **Kerning.** The missing-class note now adds “Undo in FontLab deletes
  such pairs.” The regression checks both affected and unaffected masters.

**Verification.** Regression tests failed before each fix. The combined
focused run passed 1,037 of 1,039 cases. After restoring the order of the
Outline Doctor preview fields, all 32 cases in that suite passed, including
the two failures. Independent review, Ruff F821 and `git diff --check`
passed. No FontLab session ran.

The single `./test.sh -q` run had 17,926 passes, 22 skips, 4 failures and
8 errors. Ten of the 20 baseline entries recurred (lifecycle, shim generation
and eight UI B09 errors). Two further failures also reproduced using the
merged sources at `33eb10a`, loaded directly from Git in memory.

- `tests/test_font_id.py:35` expects “current”. The existing refusal says
  “The active font changed.”
- `tests/test_studio_layer_manager.py:1870` expects “queued updates”.
  The existing message warns about the modification dates of two other glyphs.

Both wording assertions are outside this task and remain unchanged.

## 2026-12-23 — Issue 280, T28b guides, backgrounds and stickers

The parent report `T28b.tsv` marks four scripts REMOVE and Delete Stickers KEEP.
Guide Studio → Create draws the current master's grid over the first selected
glyph, lists font guides, adds a named glyph guide and offsets five metric
lines using each master's values. These modes skip locked and automatic
layers. Background Tools → Transform counts only changes retained after
notification, including shifts rounded to zero.

Start From Scratch can call `fly.ap.masters.layers.stickers.preview(package,
names, masters_only)` with selected names or `None` for the whole font.
Show each `row.cells` in `plan.rows`, confirm deletion, then call
`remove(plan)`. The read-only Scriptmix checklist still needs that connection.

Regression tests failed first. All 586 focused tests passed. Independent
review, Ruff, formatting and diff checks passed. One `./test.sh -q` run
used the four verified editable installs in the existing UV environment.
A temporary launcher omitted their reinstallation and forwarded the full
pytest command to UV. The suite recorded 18,028 passes, 22 skips, 11 failures
and 8 errors. All 19 failure and error IDs matched the supplied baseline.
The baseline API map failure did not recur. No native FontLab session.

## 2026-12-23 — Issue 280, T29 layout check

- Proof Studio gives Waterfall and By master the spare height above about three lines of proof text. Text, Word finder and Master text comparison keep their tall text area.
- Outline Compatibility uses the App painter already called by the menu script. Contour Order View wraps crowded columns at a common scale, elides headers with full names on hover and F1, and draws faint outlines behind numbered starts. The table fits the opening panel font and retains Start X and Start Y as tooltips for X and Y. A start without a drawable outline remains visible.
- Font Audit aligns Unicode codes left and widths right. The adjustable preview starts at one fifth of the split with 48 px/em text.
- Geometry Audit reduces tab padding in the combined window, keeps all titles and separates About credits. Align and Nudge fits the change table on opening. Curve Editor separates the two Short curves measurements. The shared glyph preview moves anchor names clear of crossing metric guides.
- Offscreen checks passed 450 focused tests. Ruff F821 and `git diff --check` passed. No FontLab session.
- One `./test.sh -q` run on Python 3.14 recorded 18,009 passed, 22 skipped, 14 failed and 8 errors. Eleven failures and all eight errors matched `../../baseline-app-failures.txt`. The baseline API map failure did not recur. The other three failures were the new checks for contour table width, painter bounds and Geometry Audit tab width. After fixing them, the 450 focused tests passed again. Both affected files also passed all 29 tests with Helvetica and PythonQt-style properties on Python 3.11 and 3.14. No second full run.
- To avoid creating another environment, a temporary launcher verified the four editable paths and passed the runner’s unchanged pytest command to `uv run --no-project --no-sync` in the existing environment. Glyport requires App 1.2.44 or later. The installed metadata still reports 1.2.44.dev65, while the editable source points to this worktree.

## 2026-12-23 — Issue 280, T25m merge with issue280

Resolved the eight conflicted files in the worktree and left the index untouched. Both logs follow. The API map matches the integration version byte for byte, pending regeneration.

- Cross-font copying keeps the checked preview and separate linked geometry snapshots. Both last-pin and ordinary anchor transfers check the final positions in the planned coordinate system. Anchor Studio uses the merged verifier’s precision and reports counts, automatic layers, locks and links together. Advance Widths refuses locked or linked targets.
- Component Studio and Mark Attachment keep filter warnings first. A vertical-only move can still report a linked advance change after Apply. Layer Manager’s Twins and Deliver Glyphs now use the shared read-back. Delivery also checks Unicode and automatic glyphs after the update.
- The final focused run passed 1,336 tests with 16 skips. It included regressions for a formula moving between fields, which now fails even when the displayed expression is identical.
- One full `./test.sh -q` run recorded 17,854 passes, 22 skips, 123 failures and 8 errors. I changed the formula helper during the run, so some tests loaded the new caller with the previous helper. A fresh process repeated every one of the 120 failures outside `../../baseline-app-failures.txt`. Of these, 119 passed. The only remaining extra failure is the integration map’s missing `fontlabapp.core.linked_metrics` entry. Three failures and all eight errors matched baseline IDs. The baseline API names check currently reports the missing `anchors.writer.write_checks` export in the map.
- The test runner created a temporary editable environment in the designated UV cache despite selecting the existing environment. Removed that temporary environment after the run. No FontLab session or Git writes.

<details>
<summary>T25m files — 12 source files, 7 tests and 2 documentation files</summary>

- `src/fontlabapp/` — `anchors/crossfont/native.py`, `anchors/writer.py`, `core/linked_metrics.py`
- `src/fontlabapp/studios/` — `advance_widths/widths.py`, `anchor_studio/session.py`, `anchor_transfer/transfer.py`, `component_studio/_shared.py`, `layer_manager/_shared.py`, `layer_manager/deliver.py`, `layer_manager/twins.py`, `mark_attachment/_shared.py`, `transform_studio/native.py`
- `tests/` — `test_linked_metrics.py`, `test_studio_anchor_studio.py`, `test_studio_anchor_transfer.py`, `test_studio_component_studio.py`, `test_studio_layer_manager.py`, `test_studio_mark_attachment.py`, `test_studio_transform_studio.py`
- `WORK.md` and `src_docs/md/guides/api-map.md`

</details>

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

## 2026-12-23 — Issue 280, T27f Font Audit display failures

The three Scriptmix commands can leave the menu on the offscreen evidence
in the parent report `T27f.tsv`. Empty Glyphs maps to Empty, Label Statistics
to Overview and Unicode Coverage to Coverage. No scripts were removed.

The new tests reproduced leftover rows for period, Unmarked and Basic Latin.
The shared glyph table now publishes rows only after a complete display.
Font Audit clears related results together, blocks selection or export and
allows a fresh scan. Tests cover a font switch, both label tables, failed
progress bars after filtering, CSV, Unreferenced and a successful retry.
Open Contours already clears its direct table on a failed display.

All 276 focused checks passed, including six pinned Scriptmix comparisons
run separately with the local checkout. Independent review, Ruff F821,
formatting and diff checks passed. The first launcher attempt stopped before
collection when Hatch tried to rewrite the read-only Pens version file.
It already matched 7cab22d. With `HATCH_BUILD_NO_HOOKS=1`, one complete
`./test.sh -q` run returned 17,913 passes, 22 skips, 11 failures and 8 errors.
All 19 failure and error IDs matched the supplied baseline. The baseline
API map failure did not recur. Native FontLab behaviour remains unverified.

## 2026-12-23 — Issue 280, T27d

Five Scriptmix replacements passed their App checks. Vertical Metrics shows a
successful zone write alongside a failed reload and measures glyph bounds without
reading the note-sensitive FontGate getter. Layer Manager backs up displayed layers,
including old backup slots. Twins and Intermediate reuse whole-font facts on control
changes and rescan before writing. Interpolation Doctor rejects stale blend controls
and changed cached outlines before repaint.

The Python 3.11 focus passed 343 tests. The one full run reported 17,924 passed,
22 skipped, 14 failed and 8 errors. All 20 baseline issues matched. The two
additional failures depended on test order. After fixing the selection backend
lookup and the records test’s module binding, 445 checks passed together on the
gate’s Python 3.14 interpreter. No live FontLab session or Scriptmix changes.

## 2026-12-23 — Issue 280, T23 kerning and edit notices

1. TMetrics shows the missing-class count and lists the pairs in a tooltip.
   Standalone and embedded previews keep good kerning. Older Fontport keeps
   its previous behaviour. A separate offline check used Fontport f23f9f2’s
   reader and writer on a fake native package. Changing and deleting A V
   preserved all three unresolved records.
2. Round, Scale, Clamp, Remove small and Copy masters plan changes from
   resolved pairs. They report the skipped names. Replace keeps a valid
   target pair if its source counterpart is unreadable. Stale checks and
   readback include the broken records. An edit requiring a missing class
   or a new explicit zero that would scale unresolved pairs stops before
   history starts.
3. The date notice now gives the count of other glyphs. The issue number
   remains in a code comment. Updated the assertions in 26 App test files.

Tests failed before each fix. On Python 3.11 the expanded kerning, preview
and package-boundary suites passed 1,099 tests. The edit-notice suites
passed 1,346 tests with eight baseline cases deselected for that focused run.
Independent review, Ruff F821 and `git diff --check` passed. No FontLab
session ran. Native Undo, Redo and saved reopen remain unverified.

The single full `./test.sh -q` run had 17,549 passes, 22 skips, 4 failures
and 8 errors. Of 20 entries in `baseline-app-failures.txt`, 11 recurred
and 9 did not. The only additional failure was the public surface check for
`fontlabapp.glyphs.names.model`. The test and module were byte-identical
to merged commit `69b4296`. The isolated test reproduced the same three
names missing from `__all__` (`Changes`, `rename_changes` and
`require_same_changes`). This unrelated module was left unchanged.

### Sibling tests that quote the old date notice

These are read-only findings. The paths below start in each repository’s
`tests/` directory. The 28 Scriptmix tests check for the issue number.
One Glyport test checks for “queued updates”. Three other Scriptmix tests
use their own example message containing 8537.

<details>
<summary>Scriptmix and Glyport test names</summary>

**Scriptmix**

- `test_issue122_G1.py::test_run_when_pending_updates_or_no_selection_then_value_error`
- `test_issue122_G1.py::test_transform_backgrounds_when_pending_updates_then_writes_and_keeps_queue`
- `test_issue122_G11.py::test_writer_refusals_and_partial_failure`
- `test_issue122_G12.py::test_refusals_when_queued_or_auto_then_no_history`
- `test_issue122_G15.py::test_refusal_creates_no_history`
- `test_issue122_G16.py::test_refusals_write_nothing`
- `test_issue122_G2.py::test_component_panel_with_queued_id_writes_and_shows_one_note`
- `test_issue122_G2.py::test_pending_updates_allow_component_write`
- `test_issue122_G2.py::test_reset_refusals_before_history`
- `test_issue122_G4.py::test_refusals_do_not_open_history`
- `test_issue122_G9.py::test_style_write_refuses_stale_switched_and_pending`
- `test_issue122_S1.py::test_apply_when_native_updates_pending_then_writes_and_discloses`
- `test_issue122_S2.py::test_apply_when_native_updates_pending_then_writes_and_discloses`
- `test_issue122_S3.py::test_apply_suffix_when_bad_input_then_value_error_before_history`
- `test_issue122_S3.py::test_batch_notes_panel_when_apply_then_notes_written_with_queued_id_discloses_once`
- `test_issue122_S3.py::test_glyph_tags_panel_when_add_pressed_then_tag_written_and_reloaded_with_queued_id_discloses_once`
- `test_issue122_S3.py::test_rename_panel_when_find_replace_then_preview_and_apply_with_queued_id_discloses_once`
- `test_issue122_S3.py::test_suffix_panel_when_apply_then_selected_glyphs_renamed_with_queued_id_discloses_once`
- `test_issue122_S3.py::test_unicode_panel_when_assign_then_selected_glyphs_encoded_with_queued_id_discloses_once`
- `test_issue122_S4.py::test_build_panel_when_updates_are_queued_then_builds_and_discloses`
- `test_issue122_S4.py::test_panel_when_glyph_updates_are_queued_then_discloses_and_never_clears_them`
- `test_issue122_S5.py::test_panel_when_glyph_updates_are_queued_then_discloses_and_never_clears_them`
- `test_issue122_S5.py::test_round_panel_when_updates_are_queued_then_preview_allows_write_and_discloses`
- `test_issue122_S6.py::test_apply_when_updates_queued_then_writes_and_discloses`
- `test_issue122_S7.py::test_generator_create_when_pending_updates_then_writes_and_keeps_queue`
- `test_issue122_S7.py::test_placeholder_create_when_pending_updates_then_writes_and_keeps_queue`
- `test_issue122_S8.py::test_copy_to_masks_when_pending_updates_then_writes_and_keeps_queue`
- `test_issue122_S8.py::test_run_when_pending_updates_then_writes_and_keeps_queue`

**Glyport**

- `test_host_history_scope.py::test_pending_queue_is_disclosed_without_blocking_or_clearing`

**Scriptmix tests with a separate fake message**

- `test_cov_a_fontinfo.py::test_metrics_dialog_when_glyph_ids_queued_then_status_discloses_note`
- `test_wp03_metrics_routes.py::test_master_table_destination_discloses_write_when_refresh_fails`
- `test_wp03_metrics_routes.py::test_master_table_destination_keeps_alias_guard_stale_and_pending_oracles`

</details>

## 2026-12-23 — Issue 280, T13fixF proof and reports

The parent report `T13fixF.tsv` covers eight findings. Saved sample keeps its
readable list, offers Copy JSON and clears both on edits and failed rechecks.
Font Audit defers Unreferenced until first visit and explains the CSV scope
reset and Overview counts. Context Proof checks all eight Refresh results
against the original generators. Text Filter and Dangerous Offcurves use the
requested messages. T16c already preserved the last valid filter output and
rechecked the Unreferenced selection. The new tests cover a second invalid
edit and deferred scans. The merged AppShell already has both shared messages.

All 395 focused checks passed. The disk filled during the first full attempt.
After recovery the same code completed the offscreen `./test.sh -q` run with
17,783 passes, 22 skips, 22 failures and 8 errors. Nineteen of the 20 baseline
IDs recurred. The API map check passed. All 11 additional failures reproduced
individually in a targeted run on unchanged `03cce5e` with the same interpreter.

| Additional failures | Cause on the merged branch |
|---|---|
| Guide Studio (1) | The test expects “discard” after the shared Refresh wording changed. |
| Glyph names (1) | The public surface test finds three names missing from `__all__`. |
| Identity studios (8) | The test fixture reads `package.fgId` at `tests/test_studio_feature_live.py:400`. |
| Connection panel (1) | The test expects “Refresh” and the refusal says “Reload”. |

These failures are outside group F. No native FontLab session ran.

## 2026-12-23 — Issue 280, T13fixD

Vertical Metrics protects drafts across tabs and retains unedited angle precision.
Calculate measures on first use, guards Refresh, offers Revert and clears invalid proposals.
Interpolation Doctor labels its first 32 glyphs and checks the full list on request.
Spacing Studio keeps exact selection targets. Layer Manager uses sentence case and clearer help.
Spacing and Transform tests simulate user edits.

Focused checks passed. The single full run reported 17,793 passed, 22 skipped, 23 failed and
8 errors. All 20 baseline IDs matched. The other 11 failures reproduced in isolation without
importing any changed module. They concern Guide Studio wording, glyph name exports,
identity fixtures and the connection panel. No FontLab session ran.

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

## 2026-12-23 — Issue 280, T16 group b

Reviewed 34 commands against Scriptmix `904edba6` and App `eded8df`.
The accompanying `T16-b.tsv` recommends 29 removals and five retained
scripts. No menu entries changed.

- Interpolation Doctor checks visible results and repeated editor slots,
  keeps reports separate, and draws both masters with the blend.
- Layer Manager checks the opening font, displayed layers, masks, filtered
  rows and the current whole-font list before editing.
- Advance Widths compares ink areas and rechecks captured marks.
  Spacing Studio reports read-back differences and rounds fractional
  bearings. Both tools respect locks set after preview.
- Vertical Metrics adds Overview, rechecks bounds and italic angles,
  preserves manual zone edits and follows the active font for node scans.
  The nine-master offscreen drawing test checks 45 guides and their
  labels against the sample outlines.

Python 3.11 focused runs passed 913 checks plus six isolated import
checks. Ten optional checkout-hash checks skipped. The single Python
3.14 `./test.sh -q` run returned 17,529 passes, 22 skips, 14 failures
and eight errors. The supplied baseline accounts for 12 failures and
all eight errors. Hatch build hooks were disabled for read-only peers.

Restored the original Master Structure Audit import after the full run
exposed a missing `show_snapshots` binding. The affected 229 checks
passed on both Python versions. The API map now includes Overview and
the added public names. Its remaining missing module,
`proof.reports.layer_links`, also fails on an untouched export of
`eded8df`. That entry and the existing Geometry Audit name mismatch
belong to other tools. The full gate was not repeated. Ruff F821 and
`git diff --check` passed. Native FontLab, Undo and saved fonts remain
unverified.

## 2026-12-23 — Issue 280, T16 group C

The parent worktree report `T16-c.tsv` covers all 46 group C commands.
Each has an App route and an offscreen REMOVE recommendation. No scripts
were removed. Kerning Studio keeps six tabs including About. Pair Editor
hosts the three proof tasks. History refresh preserves ticks and the active
preview. The proof and audit tools check the source before acting, and
Highest & Lowest Glyphs waits for the scope before scanning. Feature
Authoring includes Explorer. Common Glyphs uses the old script’s optional
glyphsLib dependency.

The complete Python 3.14 offscreen `./test.sh -q` run on an isolated copy
returned 17,483 passes, 22 skips, 18 failures and 8 errors. The copy used
writable peers for editable builds. The first collection attempt lacked the
Plugmix fixtures. The full run included all 12 failures and 8 errors in
`baseline-app-failures.txt`. Of the six additional failures, the module
inventory and three shared-fixture tests passed after updating the group C
API map and isolating the proof test. Both Vertical Metrics refresh-button
failures reproduced on unchanged `eded8df` and remain outside group C.
The baseline public-name check still finds stale Component Audit entries.

The final focused run passed 813 tests. All 69 TSV test references resolved
against collection. Ruff F821 and diff checks passed. Native drawing,
selection, clipboard handoff and Undo remain unverified.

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
