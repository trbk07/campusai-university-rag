"""Load the single repository configuration for CampusAI bot author identity."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path


_IDENTITY_CONFIG = Path(__file__).resolve().parents[4] / "configs" / "uet_bot_identity.json"


@lru_cache(maxsize=1)
def load_bot_identity() -> dict[str, str]:
    """Read author identity fields from the single JSON config file."""
    data = json.loads(_IDENTITY_CONFIG.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("author_statement_vi"):
        raise ValueError("Invalid configs/uet_bot_identity.json")
    return {str(k): str(v) for k, v in data.items()}


def get_bot_author_statement(*, english: bool = False) -> str:
    """Return the configured bot author attribution statement."""
    identity = load_bot_identity()
    if english and identity.get("author_statement_en"):
        return identity["author_statement_en"]
    return identity["author_statement_vi"]


def get_bot_affiliation_statement(*, english: bool = False) -> str:
    """Return the independent student project disclaimer backed by single identity config."""
    identity = load_bot_identity()
    author = get_bot_author_statement(english=english)
    if english:
        prefix = identity.get("affiliation_prefix_en", "")
        suffix = identity.get("affiliation_suffix_en", "")
        return f"{prefix}{author}{suffix}".strip()
    prefix = identity.get("affiliation_prefix_vi", "")
    suffix = identity.get("affiliation_suffix_vi", "")
    return f"{prefix}{author}{suffix}".strip()
