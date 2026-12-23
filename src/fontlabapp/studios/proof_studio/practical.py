# this_file: src/fontlabapp/studios/proof_studio/practical.py
# SPDX-License-Identifier: Apache-2.0
"""Practical proof menus, assembled from the existing exact proof generators."""

from dataclasses import replace
from typing import Any

from fontlabapp.studios import TabSpec

from .generators import Generator


def _patterns() -> tuple[Generator, Generator]:
    """The two families of context proofs."""
    from .generators.between import GENERATOR as between
    from .generators.surround import GENERATOR as surround

    return between, surround


def context_generators() -> tuple[Generator, ...]:
    """Each original context command with its exact mode and script title."""
    return tuple(
        replace(generator, title=generator.scripts[key], choices=((label, key),))
        for generator in _patterns()
        for label, key in generator.choices
    )


def _builder(title: str, generator: Generator | None = None) -> Any:
    def build(shell: Any) -> Any:
        from .app import studio_for
        from .tabs import GeneratorTab, _Page

        owner = _Page(shell.widget)
        try:
            tab = GeneratorTab(
                studio_for(shell),
                title,
                generators=(generator,) if generator else None,
                parent=owner.widget,
                page=owner,
            )
        except BaseException:
            owner.close()
            raise

        def actions() -> None:
            shown = tab.bar_buttons()
            shell.set_actions(
                owner, refresh=tab.refresh, more=shown, primary=tab.primary()
            )
            for button in tab.buttons:
                if not any(button is one for one in shown):
                    button.hide()

        tab.on_actions = actions
        actions()

        def selected(index: int) -> None:
            if shell.tabs.widget(index) is owner.widget:
                try:
                    owner.tab.show_part()
                    shell.set_status(owner.tab.status)
                except Exception as error:  # noqa: BLE001 - contain preview failures at the Qt boundary
                    shell.set_status(f"Preview unavailable: {error}")
            else:
                # The preview now belongs to another tab; read typed text on return.
                owner.tab.timer.stop()

        owner.connect(shell.tabs.currentChanged, selected)
        return owner

    return build


def show_context(parent: Any = None, **kwargs: Any) -> Any:
    """Open Context Proof using the existing read-only TMetrics shell and native writers."""
    from .app import show

    routes = tuple(
        TabSpec(title, _builder(title, g))
        for title, g in zip(("Between", "Surround"), _patterns(), strict=True)
    )
    return show(parent, title="Context Proof", tab_specs=routes, **kwargs)
