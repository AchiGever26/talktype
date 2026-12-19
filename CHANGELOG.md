# Changelog

## 0.4.1 — 2026-12-19

- **No more doubled text with Direct insertion.** Fields that accept a direct
  write but then normalize it (Chromium-based apps such as Claude desktop and
  WhatsApp swap spaces for non-breaking spaces) were judged "failed", so the
  paste fallback inserted the dictation a second time. Fallback now fires only
  when the field provably ignored the write.
- **Short mixed-language clips are detected again.** The Hebrew/English edge
  scan only ran on clips longer than 12 seconds, so a 7–11 second
  English-then-Hebrew dictation was transcribed as English only (garbling the
  Hebrew). Any clip over ~6 seconds now gets an edge scan of up to half its
  length.

## 0.4.0 — 2026-12-19

- **New insertion method: Direct (no clipboard).** Settings → General →
  "Insert text by" now offers Direct insertion through Windows UI Automation:
  the dictation is written straight into the focused field at the caret
  (replacing any selection), and your clipboard is never touched. Every write
  is read back and verified; a field that can't take it (or silently ignores
  the write, as Windows 11 Notepad sometimes does) automatically gets the
  usual clipboard paste instead, so dictation always lands. Paste remains the
  default method.

## 0.3.9 — 2026-12-18

- The mixed-clip check now also listens to the **first** 10 seconds: an
  English opening before a Hebrew body left no English in the whole-clip or
  tail scores, so the clip was transcribed as Hebrew only. (Mirror of the
  0.3.6 tail check; found via the routing log of a real dictation.)

## 0.3.8 — 2026-12-18

- **Sharper language-switch detection.** Windows now vote Hebrew-vs-English
  head-to-head (decisive even where the 99-language top pick is unsure), the
  detected boundary is re-scanned in 1.5-second strides to pin the actual
  switch, and when a suspected mix turns out to be one language the window
  verdict wins instead of forcing the Hebrew engine onto an English clip.
  Fixes the two 0.3.7 misfires: a split landing seconds late, and a mixed
  clip not splitting at all.

## 0.3.7 — 2026-12-18

- **True code-switching: each language gets its own engine.** Routing a whole
  mixed clip to one engine meant the other language came out garbled or
  "translated" (0.3.6 kept both halves but decoded English speech as Hebrew).
  When a mix is detected, the clip is now split at the language switch (at
  the quietest moment near the boundary) and each segment is transcribed by
  its best engine — English by Parakeet, Hebrew by ivrit — then joined.
  Bonus: English names in mixed clips stop coming out phonetically Hebrew.

## 0.3.6 — 2026-12-18

- **English-then-Hebrew dictations keep the Hebrew half too.** 0.3.5 fixed
  Hebrew-first clips, but a clip that *starts* in English drowns out the
  switch in the whole-clip language score. Language ID now also listens to
  the last 10 seconds separately; a Hebrew tail routes the clip to the
  Hebrew engine.

## 0.3.5 — 2026-12-18

- **Mixed Hebrew/English dictations keep both halves.** Language detection on
  a mixed clip is a coin flip, and when it picked English, the English-only
  engine (Parakeet) garbled the Hebrew half and the AI rewrite then deleted
  it. Now any clip with a meaningful Hebrew probability (≥0.2) routes to the
  Hebrew engine, which transcribes both languages well — speak in whatever
  order you like.

## 0.3.4 — 2026-12-18

- **AI-rewrite failures are no longer silent.** When the provider rejects a
  request (expired sign-in, missing key, no credits — e.g. Gemini's
  "prepayment credits depleted"), TalkType now shows a tray notification with
  the provider's actual error, once per distinct error, instead of quietly
  pasting rule-cleaned text.

## 0.3.3 — 2026-12-18

- **Spoken corrections no longer eat the start of a sentence when AI rewrite
  is on.** "תגיד לו שאני מגיע ביום רביעי, רגע לא, ביום חמישי" used to lose
  "תגיד לו שאני מגיע" — the rule deletes a whole clause. With AI rewrite
  enabled, the language model now resolves corrections itself (it keeps the
  words you meant to keep); the rule-based delete remains as the path when
  rewrite is off or the request fails.
- The default rewrite prompt now mentions spoken self-corrections explicitly;
  saved copies of the previous default prompt are migrated (a customized
  prompt is left untouched).

## 0.3.2 — 2026-12-18

Fixes from the first real-world test of 0.3.0:

- **ChatGPT plan rewrites actually work now.** Every request had failed with
  a silent 400 ("Input must be a list") and fallen back to rule-only cleanup;
  the request now uses the message-list form the plan endpoint requires.
- **"you know" / "I mean" are no longer deleted out of real sentences** ("let
  you know that…" stayed intact). Multi-word fillers are only removed when
  punctuation sets them off (", you know,").
- **Stutter collapse (English):** "we we", "before before" and similar doubles
  left behind by filler removal are now collapsed. English only — doubling is
  meaningful in Hebrew (יום יום).
- **Spoken corrections survive ASR commas:** "no, wait" and "רגע, לא" now
  trigger the correction even though the recognizer punctuates inside them.

## 0.3.1 — 2026-12-18

- Fixed a sideways scrollbar in Settings → Cleanup when "ChatGPT plan" was the
  selected provider (the sign-in status line now wraps).

## 0.3.0 — 2026-12-18

- **Sign in with ChatGPT** — the first no-API-key cloud option: pick "ChatGPT
  plan" as the AI-rewrite provider, click "Continue with ChatGPT", approve in
  the browser, and rewrites draw on your ChatGPT Plus/Pro plan's included
  usage (OpenAI's official flow for open-source apps: OAuth + PKCE, dynamic
  client registration, loopback redirect; tokens stored locally, rotating
  refresh, Sign out revokes). Manage or disconnect anytime at
  chatgpt.com/settings/usage.

## 0.2.1 — 2026-12-18

- **Google Gemini as an AI-rewrite provider** — the easiest way to try cloud
  rewriting: a free API key from Google AI Studio (no credit card), default
  model `gemini-3.5-flash-lite`. The settings screen notes that on the free
  tier Google may use your text to improve its products (the paid tier does
  not). As with every cloud provider, this is opt-in and off by default.

## 0.2.0 — 2026-12-18

- **Spoken corrections**: say "scratch that", "no wait", "forget that" (or in
  Hebrew "מחק את זה", "רגע לא"…) and the phrase you just said is removed before
  the text is inserted. Rule-based and fully local. Toggle in Settings → Cleanup.
- **Memory release when idle**: after 15 minutes without dictating (adjustable,
  0 = never), the speech models (~1.5 GB) are freed and reload automatically
  while you speak; Windows also runs the idle app in efficiency mode (EcoQoS).
- **Learn from your edits**: a few seconds after a paste, TalkType re-reads the
  text box; a correction you make twice (a name, a Hebrew term) is added to the
  dictionary automatically. All local; password fields are never read.
- **Paste verification + paste-again hotkey**: if the text didn't land (admin
  windows, picky apps), you're told — and `Ctrl+Alt+V` (configurable) re-inserts
  the last dictation anywhere.
- **Pauses your music/video while you dictate** and resumes it right after
  (only sessions that were actually playing are touched).
- **Cleanup strength per app type**: Full / Light (punctuation only) / Off (raw),
  separately for chat, email, terminals, AI assistants, and everything else.
- **Mic sanity alerts**: silent microphone, microphone switched, and a hint when
  a pinned language looks wrong for what you said.
- **Stats tab**: words dictated, speaking time, average words/minute, estimated
  time saved vs. typing, top apps — computed locally from your history.
- **Audio cues**: distinct start / stop / cancel / hands-free sounds, and a
  heads-up toast when the maximum recording length is reached.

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
