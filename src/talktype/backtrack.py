"""Spoken self-correction: "scratch that", "no wait", "מחק את זה"…

When a trigger phrase appears, the clause spoken before it is deleted and the
words after it stand in its place. Pure text rules on the raw transcript —
no model involved, so it works identically for every engine.

Example: "Send it Monday, scratch that, Tuesday." -> "Send it Tuesday." is NOT
what we do (too clever); we delete back to the previous clause boundary:
"Hi Dana. Send it Monday, scratch that, Tuesday." -> "Hi Dana. Tuesday."
"""

import re

# Phrases that mean "delete what I just said". Longest-first per language so
# "actually no" wins over "no".
PHRASES: dict[str, list[str]] = {
    "en": [
        "scratch that",
        "strike that",
        "never mind that",
        "nevermind that",
        "forget that",
        "cancel that",
        "delete that",
        "no wait",
        "wait no",
        "actually no",
    ],
    "he": [
        "מחק את זה",
        "תמחק את זה",
        "שכח מזה",
        "תשכח מזה",
        "בטל את זה",
        "לא רגע",
        "רגע לא",
    ],
}

# Clause boundaries we delete back to (the boundary itself is kept).
_BOUNDARY = re.compile(r"[.!?;,\n]")

_MAX_PASSES = 10  # several corrections in one utterance; avoid pathological loops


def _pattern_for(language: str) -> re.Pattern | None:
    phrases = PHRASES.get(language) or PHRASES.get((language or "")[:2])
    if not phrases:
        return None
    # ASR often punctuates inside the phrase ("no, wait", "רגע, לא"), so word
    # gaps also swallow commas/ellipses.
    alternation = "|".join(
        re.escape(p).replace(r"\ ", r"[,…]*\s+(?:[,…]+\s*)*")
        for p in sorted(phrases, key=len, reverse=True)
    )
    # Word-bounded: no letter directly before/after (works for Hebrew too).
    return re.compile(rf"(?<![^\W\d_])(?:{alternation})(?![^\W\d_])", re.IGNORECASE)


def apply(text: str, language: str) -> str:
    """Remove each trigger phrase plus the clause spoken before it."""
    pattern = _pattern_for(language or "en")
    if pattern is None or not text:
        return text
    for _ in range(_MAX_PASSES):
        match = pattern.search(text)
        if match is None:
            break
        before = text[: match.start()]
        after = text[match.end() :]
        # The comma/space directly before the trigger belongs to the deleted
        # clause ("Monday, scratch that") — but keep sentence-ending .!? so
        # "at five. Actually no." still deletes back only to that period.
        before = re.sub(r"[\s,;:\-]+$", "", before)
        # Delete back to the previous clause boundary, keeping the boundary.
        boundary_at = None
        for m in _BOUNDARY.finditer(before):
            boundary_at = m.end()
        kept = before[:boundary_at] if boundary_at is not None else ""
        # Drop the punctuation Whisper attached right after the trigger, and
        # start the replacement clause cleanly.
        after = re.sub(r"^[\s.,;:!?…\-]+", "", after)
        if after and after[0].islower() and not kept:
            # The replacement now starts the sentence; casing rules later will
            # capitalize it, nothing to do here.
            pass
        text = (kept + " " + after).strip() if kept else after
    return re.sub(r"[ \t]{2,}", " ", text).strip()
