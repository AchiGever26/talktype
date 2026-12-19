"""Read and write the text of the focused field via UI Automation (comtypes).

Reading is used to verify a paste landed and to learn from the user's
corrections. Writing (insert_text_at_caret) is the "direct insertion" method:
it splices the dictation into the field's value at the caret, replacing any
selection, without ever touching the clipboard. Local only, fail-soft: any
COM hiccup returns None/False so callers can fall back. Password fields are
never read or written.
"""

import logging

log = logging.getLogger(__name__)

UIA_IsPasswordPropertyId = 30019
UIA_ValuePatternId = 10002
UIA_TextPatternId = 10014

TextPatternRangeEndpoint_Start = 0
TextPatternRangeEndpoint_End = 1
TextUnit_Character = 0

_MAX_CHARS = 20000


def _focused_element():
    """Focused UIA element, or None. COM must already be initialized."""
    import comtypes.client

    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation

    uia = comtypes.client.CreateObject(CUIAutomation, interface=IUIAutomation)
    element = uia.GetFocusedElement()
    if element is None:
        return None
    if element.GetCurrentPropertyValue(UIA_IsPasswordPropertyId):
        return None
    return element


def read_focused_text() -> str | None:
    """Text of the focused element, or None if it can't be read.

    Call from a worker thread; initializes COM for that thread itself.
    """
    try:
        import comtypes

        comtypes.CoInitialize()
    except Exception:
        log.debug("COM init failed", exc_info=True)
        return None
    try:
        element = _focused_element()
        if element is None:
            return None
        # ValuePattern first (plain inputs), then TextPattern (editors).
        try:
            pattern = element.GetCurrentPattern(UIA_ValuePatternId)
            if pattern is not None:
                value = pattern.QueryInterface(
                    _value_pattern_interface()
                ).CurrentValue
                if isinstance(value, str):
                    return value[:_MAX_CHARS]
        except Exception:
            pass
        try:
            pattern = element.GetCurrentPattern(UIA_TextPatternId)
            if pattern is not None:
                text_pattern = pattern.QueryInterface(_text_pattern_interface())
                return text_pattern.DocumentRange.GetText(_MAX_CHARS)
        except Exception:
            pass
        return None
    except Exception:
        log.debug("UIA read failed", exc_info=True)
        return None
    finally:
        try:
            import comtypes

            comtypes.CoUninitialize()
        except Exception:
            pass


def _loose(s: str) -> str:
    """Comparison form that ignores a field's own cosmetic rewrites."""
    return s.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")


def splice(value: str, start: int, end: int, text: str) -> tuple[str, int]:
    """New field value and caret position after inserting text over [start:end)."""
    start = max(0, min(start, len(value)))
    end = max(start, min(end, len(value)))
    return value[:start] + text + value[end:], start + len(text)


def insert_text_at_caret(text: str) -> bool:
    """Insert text at the focused field's caret via UIA, without the clipboard.

    Returns False whenever the field can't do it safely (no editable
    ValuePattern, no caret information, huge document, any COM error) —
    callers then fall back to clipboard paste. Call from a worker thread.
    """
    if not text:
        return True
    try:
        import comtypes

        comtypes.CoInitialize()
    except Exception:
        log.debug("COM init failed", exc_info=True)
        return False
    try:
        element = _focused_element()
        if element is None:
            return False

        pattern = element.GetCurrentPattern(UIA_ValuePatternId)
        if pattern is None:
            return False
        value_pattern = pattern.QueryInterface(_value_pattern_interface())
        if value_pattern.CurrentIsReadOnly:
            return False

        pattern = element.GetCurrentPattern(UIA_TextPatternId)
        if pattern is None:
            return False
        text_pattern = pattern.QueryInterface(_text_pattern_interface())

        doc = text_pattern.DocumentRange
        full = doc.GetText(-1) or ""
        if len(full) >= _MAX_CHARS:
            return False  # don't rewrite huge documents wholesale

        # The control must report the same text through both patterns,
        # otherwise our character offsets wouldn't match what SetValue writes.
        current_value = value_pattern.CurrentValue
        if not isinstance(current_value, str) or current_value != full:
            log.debug("UIA value/text mismatch; falling back")
            return False

        # Caret (or selection to replace) as character offsets into the text.
        selection = text_pattern.GetSelection()
        if selection is None or selection.Length < 1:
            return False
        sel = selection.GetElement(0)
        prefix = doc.Clone()
        prefix.MoveEndpointByRange(
            TextPatternRangeEndpoint_End, sel, TextPatternRangeEndpoint_Start
        )
        start = len(prefix.GetText(-1) or "")
        end = start + len(sel.GetText(-1) or "")

        new_value, caret = splice(full, start, end, text)
        value_pattern.SetValue(new_value)

        # Verify it stuck: some controls (Windows 11 Notepad among them)
        # accept SetValue without error and silently ignore it. Fall back ONLY
        # when the document is provably unchanged — a changed-but-not-identical
        # document means the field took the write and normalized it (Chromium
        # fields swap spaces for non-breaking spaces, for example), and pasting
        # on top of that would insert the dictation twice.
        applied = text_pattern.DocumentRange.GetText(-1) or ""
        if _loose(applied) == _loose(full):
            log.debug("UIA SetValue did not apply; falling back")
            return False
        if _loose(applied) != _loose(new_value):
            log.debug("UIA SetValue applied with field-side normalization")

        # Put the caret right after what we inserted. Best-effort: if the
        # control refuses, the text is still in place.
        try:
            fresh = text_pattern.DocumentRange.Clone()
            fresh.MoveEndpointByRange(
                TextPatternRangeEndpoint_End, fresh, TextPatternRangeEndpoint_Start
            )
            fresh.Move(TextUnit_Character, caret)
            fresh.Select()
        except Exception:
            log.debug("UIA caret restore failed", exc_info=True)
        return True
    except Exception:
        log.debug("UIA insert failed", exc_info=True)
        return False
    finally:
        try:
            import comtypes

            comtypes.CoUninitialize()
        except Exception:
            pass


def _value_pattern_interface():
    from comtypes.gen.UIAutomationClient import IUIAutomationValuePattern

    return IUIAutomationValuePattern


def _text_pattern_interface():
    from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern

    return IUIAutomationTextPattern
