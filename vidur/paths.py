"""Where Vidur keeps the owner's data: the settings file and the database.

On the server that is ~/.hermes/vidur/, beside the plugin and never inside it, so updating the plugin
can't overwrite it. On the laptop it is the private/ folder of the repo, which git ignores.
"""
from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SETTINGS_FILE = "vidur.yaml"
DB_FILE = "vidur.db"


def home(explicit: str | os.PathLike | None = None) -> Path:
    """The data folder. First match wins: the one given, $VIDUR_HOME, the repo's private/, ~/.hermes/vidur."""
    if explicit:
        return Path(explicit).expanduser()
    if os.environ.get("VIDUR_HOME"):
        return Path(os.environ["VIDUR_HOME"]).expanduser()
    private = REPO / "private"
    if (private / SETTINGS_FILE).exists():
        return private
    return Path.home() / ".hermes" / "vidur"
