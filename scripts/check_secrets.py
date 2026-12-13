"""Check Git index bytes without printing secret values. Not a complete DLP system."""

import re
import subprocess
import sys
from pathlib import PurePosixPath

PATTERNS = (
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    rb"gh[pousr]_[A-Za-z0-9]{30,}",
    rb"github_pat_[A-Za-z0-9_]{40,}",
    rb"sb_secret_[A-Za-z0-9_-]{20,}",
    rb"hf_[A-Za-z0-9]{30,}",
    rb"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}",
    rb"(?i)(?:postgres(?:ql)?://)[^\s:/]+:[^\s@]+@",
)
BLOCKED_SUFFIXES = {
    ".db",
    ".sqlite",
    ".sqlite3",
    ".gguf",
    ".onnx",
    ".safetensors",
    ".pt",
    ".pth",
    ".dump",
    ".backup",
    ".pgpass",
}


def problems(path: str, content: bytes) -> list[str]:
    file = PurePosixPath(path)
    issues = []
    if (file.name.startswith(".env") and file.name != ".env.example") or (
        file.name == "secrets.toml" or file.suffix.lower() in BLOCKED_SUFFIXES
    ):
        issues.append("forbidden file")
    if content.startswith(b"PGDMP"):
        issues.append("PostgreSQL backup")
    if any(
        part in {".venv", ".local", "pgdata", "__pycache__", "checkpoints", "node_modules"}
        for part in file.parts
    ):
        issues.append("generated directory")
    if len(content) > 5 * 1024 * 1024:
        issues.append("file exceeds 5 MiB")
    if any(re.search(pattern, content) for pattern in PATTERNS):
        issues.append("possible credential")
    return issues


def main() -> int:
    paths = subprocess.check_output(["git", "ls-files", "-z"]).split(b"\0")
    failures = 0
    checked = 0
    for raw_path in filter(None, paths):
        path = raw_path.decode("utf-8")
        content = subprocess.check_output(["git", "show", f":{path}"])
        checked += 1
        for issue in problems(path, content):
            print(f"{path}: {issue}")
            failures += 1
    print(f"Index safety scan: {checked} files, {failures} findings")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
