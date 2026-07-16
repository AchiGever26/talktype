# Contributing to TalkType

Thanks for helping! TalkType is a Python + PySide6 Windows app.

## Dev setup

```powershell
git clone https://github.com/AchiGever26/talktype
cd talktype
python -m venv .venv
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m talktype   # run the app
```

- Tests: `pytest` (pure-Python modules only; no audio/UI needed)
- Lint: `ruff check src tests`

## Project layout

- `src/talktype/app.py` — DictationController state machine (IDLE → RECORDING → TRANSCRIBING → inject)
- `src/talktype/engines/` — speech engines (Parakeet ONNX, faster-whisper) + language router
- `src/talktype/pipeline.py` — post-processing: dictionary → rule cleanup → optional LLM → snippets
- `src/talktype/inject.py` — clipboard-paste / SendInput text insertion (the reliability-critical bit)
- `src/talktype/ui/` — tray icon, settings window, overlay, onboarding

## Adding a filler-word list for your language

Create `src/talktype/resources/fillers_<iso639-1>.json` containing a JSON array of
filler words/phrases, e.g. `["euh", "ben", "du coup"]`. Words are removed only when
they stand alone between punctuation/spaces. Add a test in `tests/test_cleanup_rules.py`.

## Guidelines

- Keep text-processing functions pure (`str -> str`) and unit-tested.
- Anything touching Win32, audio, or Qt must degrade gracefully (log + toast, never crash).
- No telemetry, no network calls except model downloads and the opt-in LLM rewrite.
