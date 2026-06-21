from __future__ import annotations

import shutil
from pathlib import Path


REPO_ID = "Carve/LaMa-ONNX"
FILENAME = "lama_fp32.onnx"
OUTPUT = Path(__file__).resolve().parents[1] / "models" / FILENAME


def main() -> int:
    from huggingface_hub import hf_hub_download

    cached = Path(hf_hub_download(repo_id=REPO_ID, filename=FILENAME))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, OUTPUT)
    print(f"{OUTPUT} ({OUTPUT.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
