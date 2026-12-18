"""Post-processing pipeline: dictionary -> rule cleanup -> optional LLM -> snippets.

Formatting is context-aware: the foreground app (chat / email / terminal)
adjusts the cleanup style so identical speech comes out appropriately.
"""

import logging

from talktype import backtrack, cleanup_llm, cleanup_rules, formatting
from talktype.config import Settings
from talktype.dictionary import Dictionary
from talktype.snippets import Snippets

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, settings: Settings, dictionary: Dictionary, snippets: Snippets):
        self.settings = settings
        self.dictionary = dictionary
        self.snippets = snippets

    def hotwords(self) -> str:
        """Bias terms for the transcription engines: dictionary + snippet triggers."""
        parts = [self.dictionary.hotwords(), *self.snippets.triggers()]
        return " ".join(p for p in parts if p).strip()

    def initial_prompt(self) -> str:
        return self.dictionary.initial_prompt()

    def process(
        self, raw_text: str, language: str, app_name: str = "", window_title: str = ""
    ) -> str:
        style = formatting.STANDARD
        if self.settings.context_formatting:
            style = formatting.style_for_app(
                app_name, window_title, self.settings.app_style_overrides
            )
            if style != formatting.STANDARD:
                log.debug("Formatting style %r for %r (%r)", style, app_name, window_title)
        settings = formatting.effective_settings(self.settings, style)
        settings = formatting.apply_cleanup_level(
            settings, formatting.cleanup_level(self.settings, style)
        )
        text = raw_text
        if settings.backtrack_enabled:
            text = backtrack.apply(text, language)
        text = self.dictionary.apply(text)
        text = cleanup_rules.clean(text, language, settings)
        if settings.llm_enabled:
            text = cleanup_llm.rewrite(text, settings, hint=formatting.llm_hint(style))
        text = self.snippets.apply(text)
        return text
