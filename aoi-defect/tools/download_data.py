#!/usr/bin/env python
"""Download an MVTec AD category for the AOI demo (CPU-only, no torch).

Default: the 'capsule' category (good train parts, defect test parts, and
ground-truth masks). The [OpenCV5-DNN] half also needs the DINOv2 model from the
sibling dino-detect project.

    pip install -U huggingface_hub
    python tools/download_data.py            # -> data/capsule/
"""

from __future__ import annotations

import argparse
import shutil
import tarfile
from pathlib import Path

CATEGORIES = {
    "capsule": ("alexsu52/mvtec_capsule", "capsule.tar.xz"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--category", choices=list(CATEGORIES), default="capsule")
    ap.add_argument("--out-dir", default="data")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    repo, fname = CATEGORIES[args.category]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {args.category} from {repo} ...")
    path = hf_hub_download(repo_id=repo, filename=fname, repo_type="dataset")
    tmp = out / fname
    shutil.copyfile(path, tmp)
    print("Extracting ...")
    with tarfile.open(tmp) as tf:
        tf.extractall(out)
    tmp.unlink()
    print(f"Done -> {out / args.category}")
    print("\nNext:")
    print("  (cd ../dino-detect && python tools/download_model.py)   # DINOv2 backbone")
    print("  python build_reference.py --category data/capsule")
    print("  python inspect_part.py data/capsule/test/scratch/000.png")
    print("  python evaluate.py --category data/capsule")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
