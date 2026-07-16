# Changelog

## 0.1.0 — 2026-07-15

First release.

- Global hotkey dictation (hold `Ctrl+Win` to talk, tap to toggle, `Esc` cancels)
- Local transcription with per-language engine routing:
  English → NVIDIA Parakeet TDT v3, Hebrew → ivrit.ai Whisper turbo, 99 others → Whisper
- Automatic language detection per dictation
- Rule-based cleanup: filler-word removal (en/he/de/es/fr), punctuation, casing,
  spoken punctuation, trailing-period control
- Optional AI rewrite (off by default): local via Ollama, or cloud via your own
  OpenAI/Anthropic/Groq key (with an explicit privacy warning in settings);
  Windows Phi Silica planned as a future on-device backend
- Custom dictionary with sounds-like corrections and engine biasing
- Voice snippets with {rest}/{date}/{time}/{clipboard} placeholders
- Searchable local dictation history (SQLite FTS5)
- Clipboard-paste text insertion with save/restore (RTL-safe) + typing fallback
- First-run wizard, tray app, settings with live reload, launch-at-startup
