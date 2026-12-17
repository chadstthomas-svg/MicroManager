"""Bounded local reads and pinned model data only. Hub code is never executed."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

PINS = json.loads(Path(__file__).with_name("pins.json").read_text())
# Publish a revision here only after signed-out verification of all assets.
REVISIONS = {
    "PPTX": "fa32cdbed92c719a0183e54a093dc375e0e7a6bf",
    "XLSX": "e21c0b66f9fbfaec3cb3757bfd302f9436771113",
    "DOCX": "e694ca6d6760befba8c27c217ffeaa4224fe6ee2",
    "Outlook": "8a8e30b2c132a6f60530969da2e9c9839e6cf755",
    "Office": "27cac7ff039366d20e3e7e455bfbf9eb3436eb5b",
}
LIMIT = 256 * 1024


def catalog():
    return {
        key: {
            "source": "https://huggingface.co/tablinum/MicroManager-" + key,
            "availability": "published",
            "revision": REVISIONS[key],
            "experimental": key != "PPTX",
            "formats": list(files),
            "scope": "measured slide tree"
            if key == "PPTX"
            else "structured policy review",
        }
        for key, files in PINS.items()
    }


def read_checked(path, digest):
    with path.open("rb") as f:
        data = f.read(LIMIT + 1)
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Model digest mismatch. Restore the pinned model.")
    return data


def artifact(key, name):
    if key not in PINS or name not in PINS[key]:
        raise ValueError("Unknown model artifact")
    digest = PINS[key][name]
    override = os.getenv("MICROMANAGER_HOME")
    if override:
        root = Path(override).expanduser()
        path = root / ("MicroManager-" + key) / name
        if not path.is_file():
            path = root / name
        if path.is_file():
            return read_checked(path, digest)
        raise ValueError("Local pack incomplete. Check MICROMANAGER_HOME.")
    path = Path.home() / ".cache" / "micromanager" / digest / name
    if path.is_file():
        return read_checked(path, digest)
    if os.getenv("HF_HUB_OFFLINE") == "1":
        raise ValueError(
            "Offline and no verified local copy. Set MICROMANAGER_HOME to the extracted pack."
        )
    url = f"https://huggingface.co/tablinum/MicroManager-{key}/resolve/{REVISIONS[key]}/{name}"
    with urlopen(url, timeout=15) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Hub checksum mismatch")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return data
