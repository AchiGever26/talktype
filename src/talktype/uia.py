"""Read the text of the focused field via UI Automation (comtypes).

Used to verify a paste landed and to learn from the user's corrections.
Local only, fail-soft: any COM hiccup returns None. Password fields are
never read.
"""

import logging

log = logging.getLogger(__name__)

UIA_IsPasswordPropertyId = 30019
UIA_ValuePatternId = 10002
UIA_TextPatternId = 10014

_MAX_CHARS = 20000


def read_focused_text() -> str | None:
    """Text of the focused element, or None if it can't be read.

    Call from a worker thread; initializes COM for that thread itself.
    """
    try:
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
    except Exception:
        log.debug("COM init failed", exc_info=True)
        return None
    try:
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation

        uia = comtypes.client.CreateObject(CUIAutomation, interface=IUIAutomation)
        element = uia.GetFocusedElement()
        if element is None:
            return None
        if element.GetCurrentPropertyValue(UIA_IsPasswordPropertyId):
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


def _value_pattern_interface():
    from comtypes.gen.UIAutomationClient import IUIAutomationValuePattern

    return IUIAutomationValuePattern


def _text_pattern_interface():
    from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern

    return IUIAutomationTextPattern
