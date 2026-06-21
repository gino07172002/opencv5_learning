"""Character library: named sets of CCIP example features, with .npz persistence.

Each registered character keeps *all* its example features (not just a mean), so
matching can use the nearest example — robust to a character looking quite
different across art styles. A query crop matches a character if its smallest
distance to any of that character's examples is below the threshold.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .embedder import DEFAULT_THRESHOLD, cosine_distance


@dataclass
class Match:
    name: str
    distance: float
    is_match: bool


class CharacterLibrary:
    def __init__(self, threshold: float = DEFAULT_THRESHOLD):
        # name -> (N, 768) float32 array of example features
        self.features: dict[str, np.ndarray] = {}
        self.threshold = threshold

    # --------------------------------------------------------------- mutate
    def add(self, name: str, feature: np.ndarray) -> int:
        """Add one example feature to ``name``. Returns the new example count."""
        f = np.asarray(feature, dtype=np.float32).reshape(1, -1)
        if name in self.features:
            self.features[name] = np.vstack([self.features[name], f])
        else:
            self.features[name] = f
        return self.features[name].shape[0]

    def remove(self, name: str) -> bool:
        return self.features.pop(name, None) is not None

    @property
    def names(self) -> list[str]:
        return sorted(self.features)

    def count(self, name: str) -> int:
        return int(self.features[name].shape[0]) if name in self.features else 0

    # --------------------------------------------------------------- query
    def distance_to(self, name: str, feature: np.ndarray) -> float:
        """Smallest cosine distance from ``feature`` to any example of ``name``."""
        if name not in self.features:
            return 1.0
        return min(cosine_distance(feature, ex) for ex in self.features[name])

    def best_match(self, feature: np.ndarray, only: str | None = None) -> Match:
        """Nearest registered character (or just ``only``) for ``feature``."""
        names = [only] if only else self.names
        best_name, best_d = None, 1.0
        for nm in names:
            if nm not in self.features:
                continue
            d = self.distance_to(nm, feature)
            if d < best_d:
                best_name, best_d = nm, d
        if best_name is None:
            return Match("", 1.0, False)
        return Match(best_name, best_d, best_d < self.threshold)

    # --------------------------------------------------------------- io
    def save(self, path) -> None:
        import pathlib
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        arrays = {f"feat::{n}": v for n, v in self.features.items()}
        np.savez_compressed(path, _threshold=np.array([self.threshold]), **arrays)

    @classmethod
    def load(cls, path) -> "CharacterLibrary":
        import pathlib
        path = pathlib.Path(path)
        if not path.is_file():
            raise FileNotFoundError(
                f"Character library not found: {path}\nRegister a character first."
            )
        data = np.load(path, allow_pickle=False)
        thr = float(data["_threshold"][0]) if "_threshold" in data else DEFAULT_THRESHOLD
        lib = cls(threshold=thr)
        for key in data.files:
            if key.startswith("feat::"):
                lib.features[key[len("feat::"):]] = np.asarray(data[key], dtype=np.float32)
        return lib
