"""Build deterministic publication archives; never read local user settings."""

import argparse
import gzip
import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

from check_release import ROOT, validate


def build(output, root=ROOT):
    manifest, files = validate(root)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    base = f"mta-transit-{manifest['version']}"
    tar_path, zip_path = output / (base + ".tar.gz"), output / (base + ".zip")
    with (
        tar_path.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as archive,
    ):
        for path in files:
            payload = path.read_bytes()
            name = base + "/" + path.relative_to(root).as_posix()
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(payload))
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            info = zipfile.ZipInfo(
                base + "/" + path.relative_to(root).as_posix(), date_time=(1980, 1, 1, 0, 0, 0)
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    hashes = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}"
        for path in (tar_path, zip_path)
    ]
    (output / "SHA256SUMS").write_text("\n".join(hashes) + "\n")
    return tar_path, zip_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT.parent / "mta-transit-release")
    args = parser.parse_args()
    for path in build(args.output):
        print(path)
