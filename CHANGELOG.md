# Changelog

## 0.1.1 — 2026-08-03

- **Context-aware formatting**: output adapts to the target app — casual in chat
  apps (Slack, Discord, WhatsApp…), full sentences in email (Outlook,
  Thunderbird), verbatim in terminals, and as-spoken in AI assistants (Claude,
  ChatGPT, Cursor…). Browser tabs are detected too: Gmail gets email style,
  WhatsApp Web gets chat style, Perplexity/Gemini get prompt style.
  Toggle in Settings → Cleanup.
- **Clipboard hygiene**: dictations are excluded from Windows clipboard history
  (Win+V) and cloud clipboard sync; your previous clipboard content is restored
  in full fidelity — all formats, including images and copied files.
- First-run wizard notes how text insertion works and how to switch to the
  clipboard-free typing method.
- Pinned the speech-engine dependency stack to verified versions for
  reproducible builds.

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
