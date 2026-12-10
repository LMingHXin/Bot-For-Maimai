import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LEGACY_DIR = Path("/home/sa")

def data_path(filename: str) -> Path:
    directory = Path(os.environ.get("BOT_DATA_DIR") or "data").expanduser()
    return _PROJECT_ROOT / directory / filename


def existing_data_path(filename: str, legacy_path: Path | None = None) -> Path:
    path = data_path(filename)
    if path.exists():
        return path
    legacy = legacy_path if legacy_path is not None else _LEGACY_DIR / filename
    return legacy if legacy.is_file() else path


def read_data(filename: str, *, legacy_path: Path | None = None) -> dict:
    try:
        with existing_data_path(filename, legacy_path).open(encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def write_data(filename: str, data: dict | list):
    path = data_path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            json.dump(data, file, ensure_ascii=False)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
