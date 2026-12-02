"""Validate a release source tree without opening personal runtime settings."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_FILES = (
    "TransitWidget.qml",
    "TripView.qml",
    "ArrivalsView.qml",
    "MapsView.qml",
    "SettingsView.qml",
    "TransitMap.qml",
    "RouteBadge.qml",
    "PlainText.qml",
    "transit.py",
    "geometry.py",
    "gtfs_realtime_pb2.py",
    "gtfs-realtime.proto",
)
BLOCKED_NAMES = {
    "settings.json",
    "pins.json",
    "journeys.json",
    "bar.json",
    "schedule.sqlite",
    "geometry.sqlite",
    "route-stops.json",
    ".env",
}
SECRET_PATTERN = re.compile(
    rb"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def release_files(root=ROOT):
    """Explicit allowlist: runtime state cannot accidentally enter an archive."""
    files = [root / name for name in RUNTIME_FILES]
    files += [
        root / name
        for name in (
            "manifest.json",
            "README.md",
            "LICENSE",
            "NOTICE",
            "CHANGELOG.md",
            "requirements.txt",
            "requirements-dev.txt",
            "pyproject.toml",
            ".gitignore",
            "preview.png",
            "test_transit.py",
            "test_release.py",
        )
    ]
    for folder in ("i18n", "LICENSES", "docs", "scripts", ".github/workflows"):
        files.extend(
            path
            for path in (root / folder).rglob("*")
            if path.is_file() and "__pycache__" not in path.parts
        )
    return sorted(set(files), key=lambda path: path.relative_to(root).as_posix())


def validate(root=ROOT):
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["schemaVersion"] == 1
    assert manifest["id"] == "johnmiltonian.mta-transit"
    assert manifest["entryPoints"]["barWidget"] == "TransitWidget.qml"
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])
    files = release_files(root)
    for path in files:
        assert path.is_file(), f"Missing release file: {path.name}"
        assert not path.is_symlink(), f"Symlinks are not distributable: {path.name}"
        assert path.name not in BLOCKED_NAMES, f"Private state in release: {path.name}"
        assert not SECRET_PATTERN.search(path.read_bytes()), f"Possible credential in: {path.name}"
    catalog = json.loads((root / "i18n/en.json").read_text())
    for qml in root.glob("*.qml"):
        for key in re.findall(r'\bstrings\.t\("([^"%]+)"\)', qml.read_text()):
            assert key in catalog, f"Missing translation: {key}"
    return manifest, files


if __name__ == "__main__":
    manifest, files = validate()
    print(f"Release {manifest['version']}: {len(files)} files; no private state or API keys.")
