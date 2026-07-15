"""Model download/inventory. Engines load lazily, but the onboarding wizard and the
Model settings tab use this to download up front (with progress) and show disk usage."""

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from talktype import paths
from talktype.engines.parakeet_engine import PARAKEET_MODEL_ID
from talktype.engines.whisper_engine import IVRIT_MODEL_ID

log = logging.getLogger(__name__)


@dataclass
class ModelInfo:
    key: str  # engine key: "parakeet", "ivrit", or whisper size like "base"
    label: str
    approx_download: str
    languages: str


AVAILABLE_MODELS = [
    ModelInfo("parakeet", "Parakeet TDT v3 — fastest, best English", "~640 MB", "English + 24 European"),
    ModelInfo("ivrit", "ivrit.ai Whisper turbo — best Hebrew", "~1.6 GB", "Hebrew (עברית)"),
    ModelInfo("tiny", "Whisper tiny — fastest, lowest accuracy", "~75 MB", "99 languages"),
    ModelInfo("base", "Whisper base — good balance (default)", "~145 MB", "99 languages"),
    ModelInfo("small", "Whisper small — better accuracy", "~484 MB", "99 languages"),
    ModelInfo("medium", "Whisper medium — slow on CPU", "~1.5 GB", "99 languages"),
    ModelInfo("large-v3", "Whisper large-v3 — best, needs GPU", "~3 GB", "99 languages"),
]

WHISPER_SIZES = {"tiny", "base", "small", "medium", "large-v3"}


def _whisper_repo(key: str) -> str:
    return IVRIT_MODEL_ID if key == "ivrit" else f"Systran/faster-whisper-{key}"


def _whisper_cache_dir(key: str) -> Path:
    # huggingface_hub cache layout used by faster-whisper's download_root.
    repo = _whisper_repo(key)
    return paths.models_dir() / f"models--{repo.replace('/', '--')}"


def model_dir(key: str) -> Path:
    if key == "parakeet":
        return paths.models_dir() / PARAKEET_MODEL_ID
    return _whisper_cache_dir(key)


def is_downloaded(key: str) -> bool:
    d = model_dir(key)
    return d.exists() and any(d.rglob("*.bin")) or d.exists() and any(d.rglob("*.onnx"))


def disk_usage(key: str) -> int:
    d = model_dir(key)
    if not d.exists():
        return 0
    return sum(f.stat().st_size for f in d.rglob("*") if f.is_file())


def delete_model(key: str) -> None:
    d = model_dir(key)
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
        log.info("Deleted model %s", key)


def download_model(key: str) -> None:
    """Blocking download (run off the UI thread). Resumable via huggingface_hub."""
    log.info("Downloading model %s", key)
    if key == "parakeet":
        import onnx_asr

        # load_model downloads if missing; loading also validates the files.
        onnx_asr.load_model(
            PARAKEET_MODEL_ID,
            path=str(paths.models_dir() / PARAKEET_MODEL_ID),
            quantization="int8",
        )
    else:
        from faster_whisper import download_model as fw_download

        fw_download(_whisper_repo(key), cache_dir=str(paths.models_dir()))
    log.info("Model %s ready", key)
