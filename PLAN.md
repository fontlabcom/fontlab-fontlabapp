---
this_file: PLAN.md
---

# Forward plan

The [checklist](TODO.md) has the single tasks and checks. Start with a visible problem and carry the App code, its Scriptmix or Plugmix callers and the examples together. Use a focused regression test while you work and the full checks before delivery.

## 1. Prove and publish the new windows

The Fly windows, the `TText` preview and the ported studios are tagged but not on PyPI. Finish the live run of all tools, the live writes, the light theme and Windows. Then release App, before the packages that need it, and install the set into a clean FontLab. Follow the FontLab defects that have workarounds and remove each workaround when its defect is fixed.

Keep memory use low: FontLab does not free what its getters return. Whole-font loops move to FontGate only where a live comparison proves equal values.

## 2. Editing, typing and the studios

- Text: write named and layer-specific text only when a round trip loses nothing. Decide with the owner how an LSB edit treats guidelines. Points of the same type need a stable identity before TGlyph can reuse a selection after a reorder.
- Kerning and spacing: writes on every master, fractional values, pairs with stale classes and locked values, in step with Fontport and FontLab.
- Finish the studio and lab work of issues 242, 250 and 253. Keep every original route, its credits, source links and menu entry until the replacement passes the same checks.
- Choose one implementation where two exist for the same outline task.

## 3. Plugins, installers and package boundaries

- Qualify the plugin framework with FontLab's Extensions folder, startup block, Reporters menu, Tools and Window panels. Keep the old import shim for one migration release, look for external callers, then remove it. Never load both runtimes. Compare the Issue 207 candidate with the later work first.
- Check the release order and the migration of installed bundles on macOS and Windows, with changed or foreign targets, refusal and partial success.
- Keep the domain layout, the lazy public exports and the optional Fontport boundary in `fontui`. Keep Glyport out of App.
- Complete the licence and NOTICE review. Keep third-party terms, evidence and the native UI licence until ownership is settled.

## 4. Inspection workflows and catalogue

Keep all 8,723 compatibility obligations and at least 18 workflows of issue 234. For each one, keep source, installed callbacks, a live FontLab session and adoption apart. Keep the original 350 classifications, the 190 and 259 fixed identities, the 196 additional records and the 265 tools. A new implementation needs a link to a commit that contains it.

- Font and master comparison: current and reference masters, stale targets, and designspace sources. A structural report does not prove interpolation.
- Kerning, feature and transform proofs: captured targets, exact source text, refusals and complete cleanup. Editing literal paragraph separators stays open.
- Batch UFO work: external Python, cancellation, separate close acknowledgements, bounded reads without data loss, unchanged source files and verified output.

## 5. Original tools, writers and native lifetime

- Keep the scope of 130 samples and the four test fonts. Finish the outstanding migrations, constructors and launcher disconnects, with the original defaults and licences.
- Prove the shared writers with complete history, partial failures, deadlines, locks and automatic layers. Zone serializer capture stays on hold.
- Prove drawing, signals, parent deletion, reopening and dialogs in the installed FontLab. Disconnect only owned handles. Pollers dispatch in different ways, so keep their present ownership.
- Find the cause of the Qt crash in parallel test runs, and check the lifetime of Master Text separately. Report FontLab defects with a reproducer without private data.
