"""Image embedding index with ``.npz`` caching and cosine-similarity search."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .image_encoder import ClipImageEncoder, l2_normalize

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
DEFAULT_INDEX_PATH = "image_index.npz"


@dataclass
class SearchResult:
    path: str
    score: float


def iter_image_files(folder: str | Path) -> list[Path]:
    """Return a sorted list of image files under ``folder`` (recursive)."""
    root = Path(folder)
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")
    files = [
        p
        for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    return sorted(files)


class ImageIndex:
    """Holds image paths + their normalized embeddings, with npz persistence."""

    def __init__(self, paths: list[str] | None = None, embeddings: np.ndarray | None = None):
        self.paths: list[str] = list(paths or [])
        if embeddings is None:
            self.embeddings = np.zeros((0, 0), dtype=np.float32)
        else:
            self.embeddings = np.asarray(embeddings, dtype=np.float32)

    def __len__(self) -> int:
        return len(self.paths)

    @property
    def is_empty(self) -> bool:
        return len(self.paths) == 0

    # ------------------------------------------------------------------ build
    @classmethod
    def build(
        cls,
        folder: str | Path,
        encoder: ClipImageEncoder,
        existing: "ImageIndex | None" = None,
        verbose: bool = True,
    ) -> "ImageIndex":
        """Encode every image under ``folder``.

        If ``existing`` is provided, images already present (by absolute path)
        are reused from the cache instead of being re-encoded.
        """
        files = iter_image_files(folder)
        cached: dict[str, np.ndarray] = {}
        if existing is not None and not existing.is_empty:
            for p, vec in zip(existing.paths, existing.embeddings):
                cached[p] = vec

        paths: list[str] = []
        vectors: list[np.ndarray] = []
        total = len(files)
        for i, f in enumerate(files, start=1):
            abspath = str(f.resolve())
            if abspath in cached:
                vec = cached[abspath]
            else:
                try:
                    vec = encoder.encode_path(f)
                except Exception as exc:  # skip unreadable images, keep going
                    if verbose:
                        print(f"  [skip] {f}: {exc}")
                    continue
            paths.append(abspath)
            vectors.append(vec)
            if verbose:
                print(f"  [{i}/{total}] {f.name}")

        if vectors:
            emb = np.vstack(vectors).astype(np.float32)
        else:
            emb = np.zeros((0, 0), dtype=np.float32)
        return cls(paths, emb)

    # ------------------------------------------------------------- persistence
    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            paths=np.array(self.paths, dtype=object),
            embeddings=self.embeddings,
        )

    @classmethod
    def load(cls, path: str | Path) -> "ImageIndex":
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(
                f"Index cache not found: {path}\nRun the 'index' command first."
            )
        data = np.load(path, allow_pickle=True)
        paths = [str(p) for p in data["paths"].tolist()]
        embeddings = np.asarray(data["embeddings"], dtype=np.float32)
        return cls(paths, embeddings)

    # ------------------------------------------------------------------ search
    def search(self, query_vec: np.ndarray, topk: int = 5) -> list[SearchResult]:
        """Return the top-k results ranked by cosine similarity.

        Embeddings are already L2-normalized, so a dot product == cosine
        similarity. The query is normalized here defensively.
        """
        if self.is_empty:
            return []
        q = l2_normalize(np.asarray(query_vec, dtype=np.float32).reshape(1, -1), axis=1)[0]
        scores = self.embeddings @ q  # (N,)
        k = min(topk, len(scores))
        # argpartition for the top-k, then sort just those.
        top_idx = np.argpartition(-scores, k - 1)[:k]
        top_idx = top_idx[np.argsort(-scores[top_idx])]
        return [SearchResult(self.paths[i], float(scores[i])) for i in top_idx]
