import json
from pathlib import Path

from PySide6.QtCore import QStandardPaths


def get_config_path():
    config_dir = Path(
        QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation
        )
    )

    config_dir.mkdir(parents=True, exist_ok=True)

    return config_dir / "config.json"


def load_config():
    config_file = get_config_path()

    try:
        with config_file.open("r", encoding="utf-8") as file:
            data = json.load(file)

            if isinstance(data, dict):
                return data

    except (OSError, json.JSONDecodeError):
        pass

    return {}


def save_config(artist, album, genre):
    config_file = get_config_path()

    data = {
        "artist": artist,
        "album": album,
        "genre": genre,
    }

    try:
        with config_file.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

    except OSError as exc:
        raise RuntimeError(f"Could not save configuration: {exc}") from exc
