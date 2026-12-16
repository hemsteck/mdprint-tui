"""Typing-only shared state for the `MdprintGui` mixins.

`MdprintGui` sets its attributes in `__init__` (in `app.py`) and is assembled from
these mixins; a mixin type-checked on its own cannot see them, which mypy reports as
hundreds of missing attributes.  Declaring the shared names once here — as the loose
`Any` the assembled class really is at this stage of typing — lets every mixin and the
class agree, without a per-method `self: MdprintGui` that mypy rejects as a non-supertype.

Runtime effect: none.  The annotations create no attributes, and the `TYPE_CHECKING`
guard means `__getattr__` is never defined on the real class.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any


class GuiState:
    """The attributes and cross-cluster methods `MdprintGui` supplies at runtime."""

    _apply_locks: Any
    _auto_fingerprint: Any
    _auto_pending: Any
    _auto_preview_done: Any
    _auto_preview_now: Any
    _auto_preview_worker: Any
    _auto_running: Any
    _auto_timer: Any
    _bind_job: Any
    _build_done: Any
    _build_worker: Any
    _busy: Any
    _cancel_auto_timer: Any
    _cancel_plan_timer: Any
    _capture_state: Any
    _check_done: Any
    _check_level: Any
    _check_worker: Any
    _close_sample_window: Any
    _closing: Any
    _collect: Any
    _count_pages_now: Any
    _count_pages_worker: Any
    _count_timer: Any
    _show_page_count: Any
    _counting: Any
    _filter_timer: Any
    _find_notebook: Any
    _fingerprint: Any
    _font_picker: Any
    _last_preset: Any
    _live_active: Any
    _live_pdf: Any
    _live_shown: Any
    _load_styles: Any
    _locked_text: Any
    _maybe_auto_preview: Any
    _maybe_count_pages: Any
    _maybe_refresh_swatch: Any
    _maybe_sample_refresh: Any
    _note_recent: Any
    _on_lock_changed: Any
    _pages_counted: Any
    _pages_fingerprint: Any
    _picker: Any
    _plan_baseline: Any
    _plan_info: Any
    _plan_timer: Any
    _plan_warnings: Any
    _prewarm_batch: Any
    _prewarm_key: Any
    _pump: Any
    _pump_timer: Any
    _queue: Any
    _reader_sibling: Any
    _recent_pdf: Any
    _refresh_lock_label: Any
    _refresh_plan_summary: Any
    _refresh_presets: Any
    _refresh_swatch: Any
    _refresh_vars: Any
    _report_build_changes: Any
    _request_sample: Any
    _sample_fp: Any
    _sample_pending: Any
    _sample_running: Any
    _sample_window: Any
    _sample_worker: Any
    _schedule_plan: Any
    _select_current_style: Any
    _set_plan_warnings: Any
    _show_cached_swatch: Any
    _show_style: Any
    _style_ids: Any
    _swatch_img: Any
    _swatch_thread: Any
    _swatch_want: Any
    _sync_pdf_guides: Any
    _vars_fingerprint: Any
    accept_plan: Any
    action_render_preview: Any
    add_input: Any
    after: Any
    after_cancel: Any
    apply_font: Any
    apply_mode_defaults: Any
    apply_style: Any
    current_style_id: Any
    forms: Any
    forms_refresh: Any
    frm_plan_warnings: Any
    job: Any
    label_style: Any
    label_vars: Any
    last_results: Any
    list_inputs: Any
    live: Any
    locks: Any
    log: Any
    log_exception: Any
    map: Any
    plan: Any
    preview: Any
    progress: Any
    refresh_plan: Any
    request_swatch: Any
    sample_window: Any
    scratch: Any
    session: Any
    state: Any
    style: Any
    style_list: Any
    swatch: Any
    swatch_path_for: Any
    text_info: Any
    tree_styles: Any
    tree_vars: Any
    update_idletasks: Any
    var_auto: Any
    var_auto_delay: Any
    var_check_level: Any
    var_check_open: Any
    var_live: Any
    var_live_menu: Any
    var_locks: Any
    var_mode: Any
    var_plan_summary: Any
    var_spread: Any
    var_status: Any
    var_style_filter: Any
    var_swatch_prewarm: Any
    var_varsort: Any
    winfo_children: Any
    winfo_exists: Any

    if TYPE_CHECKING:
        # any other attribute or cross-cluster method resolves to `Any`, so a mixin does
        # not report it missing; `TYPE_CHECKING` is False, so this never exists at runtime
        def __getattr__(self, name: str) -> Any: ...
