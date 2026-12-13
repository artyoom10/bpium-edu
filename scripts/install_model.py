"""Download pinned public artifacts on explicit request. No login, code or credentials."""

import tempfile
from pathlib import Path

import httpx

from bpium_edu.services import e5, nli
from bpium_edu.services.onnx import verified


def install(model, name: str) -> None:
    target = model.DIRECTORY / name
    expected = model.FILES[name]
    if verified(target, expected):
        print(f"Verified {name}")
        return
    if target.exists():
        raise ValueError(f"Existing file failed integrity check: {name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/{model.MODEL}/resolve/{model.REVISION}/{name}"
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        path = Path(temp) / "download"
        with httpx.stream("GET", url, follow_redirects=True, timeout=60) as response:
            if response.status_code != 200:
                raise RuntimeError(f"HTTP {response.status_code} for {name}")
            with path.open("xb") as output:
                for chunk in response.iter_bytes(1024 * 256):
                    if output.tell() + len(chunk) > expected[0]:
                        raise ValueError("Unexpected file size")
                    output.write(chunk)
        if not verified(path, expected):
            raise ValueError(f"Failed integrity check: {name}")
        path.rename(target)
    print(f"Installed {name}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["e5", "minilm"])
    model = e5 if parser.parse_args().model == "e5" else nli
    for name in model.FILES:
        install(model, name)
