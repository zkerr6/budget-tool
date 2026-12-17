"""Application configuration — paths, preferences, endpoints."""

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_CONFIG_DIR = Path.home() / ".cashcompass"
_CONFIG_FILE = _CONFIG_DIR / "settings.json"


@dataclass
class AppSettings:
    """All user-configurable application settings."""

    ollama_endpoint: str = "http://localhost:11434"
    ollama_model: str = "mistral"
    theme: str = "dark"
    last_import_dir: str = ""
    window_geometry: str = ""
    window_state: str = ""

    def save(self) -> None:
        """Persist settings to disk as JSON."""
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        _CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        logger.info("Settings saved to %s", _CONFIG_FILE)

    @classmethod
    def load(cls) -> "AppSettings":
        """Load settings from disk, returning defaults if file is missing."""
        if _CONFIG_FILE.exists():
            try:
                data = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
                return cls(
                    **{k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                )
            except (json.JSONDecodeError, TypeError):
                logger.warning("Corrupt settings file, using defaults")
        return cls()
