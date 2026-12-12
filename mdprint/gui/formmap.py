"""The settings forms, keyed by section — with the tab that owns a section built on lookup.

The look sidebar builds a tab's rows when that tab is first opened: 118 label + control
rows is a third of the start path, for tabs most sessions never open.  The forms used to be
a plain dict, so any caller that asked for a section whose tab had never been opened — a
style picked from the tree, a font chosen in the picker, a preset applied from the list, a
test — got a `KeyError`.  The laziness is worth keeping; the *lookup* has to answer for it.

`FormMap.__getitem__` builds the owning tab exactly as opening it would, once: `_build_tab`
pops the tab from `pending_tabs` before building it, and `__getitem__` re-checks the stored
form before asking, so a second lookup returns the same `FormGrid` and never builds twice.

Iteration, `len` and the value views stay a plain reading of the forms that *exist*: the
window's own walks (`forms_refresh`, `_collect`, `_apply_state`, the look filter) must not
build 118 rows nobody asked for.  `in` answers the question a mapping's `in` is supposed to
answer — "would a lookup succeed?" — so it is true for a section whose tab is still pending.
Code that needs "has this tab been built yet?" asks `is_built(section)`.
"""
from __future__ import annotations

from collections.abc import Iterator, MutableMapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .widgets import FormGrid


class FormMap(MutableMapping[str, "FormGrid"]):
    """Section name → `FormGrid`, building the owning tab on first lookup.

    The owner is the window: it knows which notebook tab holds which section
    (`fields.SECTION_TABS`) and how to build one (`build_form_section`).  Typed `Any`
    because the assembled window is a mixin class (`_state.py` explains why).
    """

    def __init__(self, owner: Any) -> None:
        self._owner = owner
        #: only the forms that have actually been built — never a placeholder
        self._built: dict[str, FormGrid] = {}

    def __getitem__(self, section: str) -> FormGrid:
        form = self._built.get(section)
        if form is not None:
            return form
        self._owner.build_form_section(section)
        form = self._built.get(section)
        if form is None:
            raise KeyError(section)
        return form

    def __setitem__(self, section: str, form: FormGrid) -> None:
        self._built[section] = form

    def __delitem__(self, section: str) -> None:
        del self._built[section]

    def __iter__(self) -> Iterator[str]:
        # a snapshot: a walk that ends up building a tab must not break the loop
        return iter(list(self._built))

    def __len__(self) -> int:
        return len(self._built)

    def __contains__(self, section: object) -> bool:
        """Would `forms[section]` work?  True for a pending tab, not just a built one."""
        return isinstance(section, str) and (section in self._built
                                             or self._owner.has_form_section(section))

    def is_built(self, section: str) -> bool:
        """Has this section's form been built?  The "already there" predicate, named.

        `in` says "a lookup would succeed" (see the class docstring); a caller that means
        "the tab is already there, so nothing will be built" asks this instead.
        """
        return section in self._built
