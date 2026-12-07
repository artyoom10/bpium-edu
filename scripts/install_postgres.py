"""Install pinned, checksum-verified EDB Windows binaries under .local only."""

import hashlib
import urllib.request
from pathlib import Path
from zipfile import ZipFile

VERSION = "17.12-3"
URL = f"https://get.enterprisedb.com/postgresql/postgresql-{VERSION}-windows-x64-binaries.zip"
SHA256 = "6ae2465747d38647b156ad2465b16a3e463e88e4b22bd8e154333144c7b04ef4"


def main() -> None:
    root = Path(__file__).resolve().parents[1] / ".local"
    root.mkdir(exist_ok=True)
    archive_path = root / "postgresql.zip"
    if not archive_path.exists():
        print("Downloading PostgreSQL runtime from EDB")
        with urllib.request.urlopen(URL, timeout=60) as response, archive_path.open("xb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
    with archive_path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != SHA256:
        raise RuntimeError("Archive SHA256 mismatch; no files extracted")
    if (root / "pgsql" / "bin" / "postgres.exe").exists():
        print("PostgreSQL binaries already present; no overwrite")
        return
    with ZipFile(archive_path) as archive:
        for item in archive.infolist():
            if not item.filename.startswith(("pgsql/bin/", "pgsql/lib/", "pgsql/share/")):
                continue
            if not (root / item.filename).resolve().is_relative_to(root.resolve()):
                raise RuntimeError("Unsafe archive path")
            archive.extract(item, root)
    print(f"PostgreSQL {VERSION} runtime installed and archive checksum verified")


if __name__ == "__main__":
    main()
