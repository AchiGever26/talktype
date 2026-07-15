"""Post-processing pipeline: dictionary -> rule cleanup -> optional LLM -> snippets."""

import logging

from talktype import cleanup_llm, cleanup_rules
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

    def process(self, raw_text: str, language: str) -> str:
        text = self.dictionary.apply(raw_text)
        text = cleanup_rules.clean(text, language, self.settings)
        if self.settings.llm_enabled:
            text = cleanup_llm.rewrite(text, self.settings)
        text = self.snippets.apply(text)
        return text
