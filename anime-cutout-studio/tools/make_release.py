#!/usr/bin/env python
"""Build the downloadable release zips for Anime Cutout Studio.

Produces two archives under --out-dir:

  anime-cutout-studio-<version>-full.zip      every model (~1.5 GB of models)
  anime-cutout-studio-<version>-standard.zip  same, minus CLIPSeg (drops the
                                              text-find / text-cut features and
                                              ~0.5 GB)

Each zip unpacks to a single top-level ``anime-cutout-studio/`` folder that a
user can run with ``pip install -r requirements.txt`` then ``python run.py``.
Only the files needed to run are included; dev cruft (caches, venvs, outputs,
the rigor working docs) is left out.

Run it after the models are in place:

    python tools/download_models.py
    python tools/make_release.py --version v0.1.0
"""
from __future__ import annotations

import argparse
import fnmatch
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

REPO = Path(__file__).resolve().parents[1]
ARC_ROOT = "anime-cutout-studio"  # top-level folder inside every zip

# Repo items to ship (source + docs). Models are added separately from
# --models-dir so a subset can be selected per variant.
INCLUDE = [
    "run.py",
    "requirements.txt",
    "README.md",
    "LICENSE",
    "NOTICE",
    "studio",
    "vendor",
    "tools/download_models.py",
    "docs/MANUAL.md",
    "docs/manual",
    "dryad.jpg",
]

# Never copy these, even if they sit under an included directory.
EXCLUDE_GLOBS = [
    "*/__pycache__/*", "__pycache__/*", "*.pyc",
    "*/.pytest_cache/*", "*.rigor.md",
]

# CLIPSeg model files, dropped from the standard variant.
CLIPSEG_FILES = {"clipseg.onnx", "vocab.json", "merges.txt"}


def _excluded(rel: str) -> bool:
    return any(fnmatch.fnmatch(rel, pat) for pat in EXCLUDE_GLOBS)


def _iter_source_files() -> list[tuple[Path, str]]:
    """(absolute path, arcname-relative-to-repo) for every shipped source file."""
    out: list[tuple[Path, str]] = []
    for item in INCLUDE:
        p = REPO / item
        if p.is_file():
            out.append((p, item))
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(REPO).as_posix()
                    if not _excluded(rel):
                        out.append((f, rel))
        else:
            raise FileNotFoundError(f"expected to ship {p}, but it is missing")
    return out


def _model_files(models_dir: Path, drop_clipseg: bool) -> list[tuple[Path, str]]:
    if not models_dir.is_dir():
        raise FileNotFoundError(
            f"models dir not found: {models_dir}\n"
            "Run tools/download_models.py first.")
    out: list[tuple[Path, str]] = []
    for f in sorted(models_dir.iterdir()):
        if not f.is_file():
            continue
        if drop_clipseg and f.name in CLIPSEG_FILES:
            continue
        out.append((f, f"models/{f.name}"))
    return out


def _build_zip(dst: Path, source: list[tuple[Path, str]],
               models: list[tuple[Path, str]]) -> None:
    with ZipFile(dst, "w", ZIP_DEFLATED) as z:
        for abspath, rel in source + models:
            z.write(abspath, f"{ARC_ROOT}/{rel}")
    size_mb = dst.stat().st_size / 1e6
    print(f"{dst.name}  ({size_mb:.1f} MB, {len(source) + len(models)} files)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", required=True, help="e.g. v0.1.0")
    ap.add_argument("--models-dir", default=str(REPO / "models"))
    ap.add_argument("--out-dir", default=str(REPO / "dist"))
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    models_dir = Path(args.models_dir)

    source = _iter_source_files()
    full_models = _model_files(models_dir, drop_clipseg=False)
    std_models = _model_files(models_dir, drop_clipseg=True)

    _build_zip(out / f"{ARC_ROOT}-{args.version}-full.zip", source, full_models)
    _build_zip(out / f"{ARC_ROOT}-{args.version}-standard.zip", source, std_models)
    print(f"\nWrote release zips to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
