"""Inspect the published FlowCE CE package without sending it to a calculator."""

from __future__ import annotations

import hashlib
import pathlib
import urllib.request
import zipfile

from build import OUTPUT


URL = "https://tommyb3ll.github.io/FlowCE/files/FlowCE.b84"
SHA256 = "29742c781b3a4b0add5fb1bd575c2cecd33a1f7d12aadf3aae907eba30557d20"


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    package = OUTPUT / "FlowCE.b84"
    if not package.exists():
        urllib.request.urlretrieve(URL, package)
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    if digest != SHA256:
        raise SystemExit(f"published package changed: SHA-256 {digest}")
    with zipfile.ZipFile(package) as archive:
        metadata = archive.read("METADATA").decode("ascii", errors="replace")
        chunks = [entry for entry in archive.infolist() if entry.filename.endswith(".8xv")]
        first = archive.read(chunks[0].filename)
    print(f"package: {package} ({package.stat().st_size:,} bytes)")
    print(f"SHA-256: {digest}")
    print(f"target: {[line for line in metadata.splitlines() if 'bundle_target_device' in line]}")
    print(f"CE app chunks: {len(chunks)}, uncompressed bytes: {sum(entry.file_size for entry in chunks):,}")
    print(f"first chunk signature: {first[:8]!r}")


if __name__ == "__main__":
    main()
