"""Definitions shared by the gateway and the core admin layer (no third-party imports, no side effects).
One key store, one usage store: both processes read the same files under DATA."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("AUA_DATA") or ROOT / "data")
SCOPES = ("chat", "calc", "embeddings", "files", "documents", "vision", "plans", "memory", "orchestrate")
DEFAULT_SCOPES = ("chat", "calc", "embeddings", "orchestrate")
ENGINES = ("chat", "embeddings", "concrete", "document", "extract", "table", "science", "image", "plans", "memory")   # engine ids a key may be limited to
MODELS = ("aurora-fast", "aurora-pro", "aurora-embed-m3")
SCOPE_LABELS = {"chat": "Chat / respostas", "calc": "Cálculos", "embeddings": "Embeddings", "files": "Ficheiros",
                "documents": "Documentos (PDF/CSV)", "vision": "Imagens", "plans": "Plantas (IFC/DWG)",
                "memory": "Memória", "orchestrate": "Orquestração"}
PREFIX = "chavedatuaaurora_"        # prefix of every NEW key
LEGACY_PREFIXES = ("cpk_",)         # keys issued earlier stay valid
ALL_PREFIXES = (PREFIX,) + LEGACY_PREFIXES

CHANNEL = os.environ.get("AUA_CHANNEL", "stable")          # "stable" (clients) | "development"
if CHANNEL not in ("stable", "development"): raise SystemExit("AUA_CHANNEL must be stable or development")
if CHANNEL == "development":                                # a development process may never touch another tree's data (keys, files, ledger)
    _dev = os.environ.get("AUA_DEV_ROOT", "")
    if not _dev or not str(DATA.resolve()).startswith(str(Path(_dev).resolve())):
        raise SystemExit("development channel refused: AUA_DATA must be inside AUA_DEV_ROOT (isolation from STABLE data)")
