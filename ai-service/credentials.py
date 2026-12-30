"""Read-only credential selection. No client field controls the owner."""

import os
import re
from pathlib import Path


def github_token(owner):
    if os.getenv("APP_ENV") == "development":
        return os.getenv("GITHUB_TOKEN", "") if owner == "development" else ""
    folder = os.getenv("GITHUB_TOKEN_DIR")
    if not folder or not re.fullmatch(r"gh-[0-9]{1,20}", owner):
        return ""
    path = Path(folder) / (owner + ".token")
    if path.is_symlink():
        raise ValueError("token symlinks are disabled")
    try:
        token = path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return ""
    if not token or len(token) > 512 or not re.fullmatch("[a-zA-Z0-9_]+", token):
        raise ValueError("invalid token file")
    return token
