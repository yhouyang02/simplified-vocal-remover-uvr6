"""Install one pinned model, either from upstream or an operator's private OSS mirror."""

import argparse
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

from app.engine import MODELS

URLS = {
    "mdx-hq5": "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Inst_HQ_5.onnx",
    "vr-baseline": "https://huggingface.co/noblebarkrr/mvsepless_resources/resolve/main/vr/vr6_last_baseline_tsurumeso.ckpt",
}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model", choices=MODELS, default=os.getenv("SVR_MODEL", "vr-baseline")
    )
    parser.add_argument(
        "--directory", type=Path, default=Path(os.getenv("SVR_MODELS", "models"))
    )
    parser.add_argument("--from-oss", action="store_true")
    args = parser.parse_args()
    filename, expected = MODELS[args.model]
    path = args.directory / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and checksum(path) == expected:
        print("Model verified:", path)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        stage = Path(temp.name)
    try:
        if args.from_oss:
            from app.storage import Oss

            Oss().internal.get_object_to_file("models/" + filename, str(stage))
        else:
            request = Request(
                URLS[args.model], headers={"User-Agent": "SVR-model-installer"}
            )
            with urlopen(request, timeout=90) as source, stage.open("wb") as target:
                while chunk := source.read(1024 * 1024):
                    target.write(chunk)
                    if target.tell() > 80_000_000:
                        raise ValueError("Model exceeds the expected size")
        if checksum(stage) != expected:
            raise ValueError("Downloaded model checksum mismatch")
        stage.chmod(0o644)
        stage.replace(path)
        print("Model verified:", path)
    finally:
        stage.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
