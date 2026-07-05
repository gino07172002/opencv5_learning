"""Backend for the cutout studio: SAM2 separation + LaMa inpaint, GUI-friendly.

This module wires together tools that already exist in the toolkit — it does not
reimplement segmentation or inpainting:

* **SAM2 instance separation** from ``../anime-instance-sam`` (interactive: box +
  user positive/negative points), refined against the ISNet anime matte.
* **LaMa inpainting** from ``../godot-character-demo/tools`` (``run_lama_session``)
  to fill regions a character is missing because it was occluded by another.

Everything is CPU / onnxruntime / cv2.dnn — no PyTorch at runtime. Heavy models
load lazily on first use so the GUI starts instantly.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

# --- locate sibling projects -------------------------------------------------
_HERE = Path(__file__).resolve()
_ROOT = _HERE.parents[2]                      # d:\opencvTest
_INSTSAM = _ROOT / "anime-instance-sam"
_GODOT = _ROOT / "godot-character-demo"
_GENDER = _ROOT / "anime-gender-detect"
_CLIPSEG = _ROOT / "clipseg-detect"
for p in (_INSTSAM, _GODOT, _GENDER, _CLIPSEG):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from instsam import config as sam_config       # noqa: E402
from instsam.cv_loader import cv2               # noqa: E402  (the OpenCV 5 build)
from instsam.detectors import YoloDetector, box_contains_center  # noqa: E402
from instsam.sam import SamSegmenter            # noqa: E402
from instsam.animeseg import AnimeForeground    # noqa: E402

LAMA_MODEL = _GODOT / "models" / "lama_fp32.onnx"
GENDER_MODEL = _GENDER / "models" / "wd_tagger.onnx"
GENDER_TAGS = _GENDER / "models" / "wd_tags.csv"


@dataclass
class Character:
    """One separated character the user can edit and inpaint."""
    index: int
    box: tuple[int, int, int, int]            # x0,y0,x1,y1 person box
    pos_points: list[tuple[int, int]] = field(default_factory=list)
    neg_points: list[tuple[int, int]] = field(default_factory=list)
    prob: np.ndarray | None = None             # (H,W) float32 SAM2 soft mask
    source: str = "person"
    face_box: tuple[int, int, int, int] | None = None   # for gender crop
    gender: str = "?"                          # "male" | "female" | "?"
    gender_conf: float = 0.0                   # max(female, male)
    use_matte: bool = True                     # gate by anime foreground? (off for manual objects)
    name: str = ""

    def mask(self, thr: float = 0.5) -> np.ndarray:
        return (self.prob > thr) if self.prob is not None else None

    def label(self) -> str:
        prefix = self.name.strip() or f"#{self.index}"
        g = {"male": "M", "female": "F"}.get(self.gender, "?")
        return f"{prefix}  {g}" + (f" {self.gender_conf:.2f}"
                                   if self.gender != "?" else "")

    def remove_nearest_point(
        self,
        x: int,
        y: int,
        max_distance: float = 18.0,
    ) -> tuple[str, tuple[int, int]] | None:
        best: tuple[float, str, int, tuple[int, int]] | None = None
        for kind, points in (("positive", self.pos_points), ("negative", self.neg_points)):
            for index, point in enumerate(points):
                dx = point[0] - x
                dy = point[1] - y
                dist2 = float(dx * dx + dy * dy)
                if best is None or dist2 < best[0]:
                    best = (dist2, kind, index, point)
        if best is None or best[0] > max_distance * max_distance:
            return None
        _, kind, index, point = best
        if kind == "positive":
            del self.pos_points[index]
        else:
            del self.neg_points[index]
        return kind, point


# Default fine-part prompts (CLIPSeg) and their stacking order (low z = behind).
# Spine-style layering: torso/hips behind, head/face mid, limbs over torso,
# hair on top.  Used by Studio.auto_parts and as the default part z-order.
DEFAULT_PARTS: list[str] = [
    "hips", "torso", "head", "face",
    "left upper arm", "right upper arm",
    "left forearm", "right forearm",
    "left thigh", "right thigh",
    "left calf", "right calf",
    "hair",
]
PART_Z_ORDER: dict[str, int] = {name: i for i, name in enumerate(DEFAULT_PARTS)}

# Auto-set plan: single parts, plus paired limbs split into left/right by the
# horizontal position of each piece — CLIPSeg's own "left"/"right" wording is
# unreliable, so we search the *base* term once and assign sides ourselves.
# left/right are from the VIEWER's perspective (image-left = "left").
AUTO_SINGLE_PARTS: list[str] = ["hips", "torso", "head", "face", "hair"]
AUTO_PAIR_PARTS: list[str] = ["upper arm", "forearm", "thigh", "calf"]

# Minimum CLIPSeg peak confidence to trust a text-located part. Below this the
# locator is essentially guessing (anime nudity has no clothing edges, so torso/
# arm score ~0.25-0.33 and the peak jumps to the wrong place / a neighbour),
# which is what caused "torso cut the head, arm cut nothing". Below it we DON'T
# cut — the caller tells the user to use +Box or click instead.
MIN_PART_PEAK: float = 0.40


@dataclass
class Part:
    """One node in a Character's part *tree* (hair, torso, an arm, an arm's
    forearm…).

    Parts form an arbitrary-depth tree under a Character.  The relationship is
    **containment**: a node's mask is clipped to its parent's mask (a Character's
    clean mask for a root part, the parent Part's mask for a child), so e.g.
    ``hand`` constrains ``upper arm``/``forearm`` below it — matching a Spine bone
    hierarchy where a parent bone carries its children.  Siblings may still
    overlap and carry a ``z_order`` for layering; parts never go through the
    argmax-exclusive ``label_map``.  Each node is a SAM2 soft mask refinable with
    the same positive/negative click interaction as a Character.
    """
    name: str
    box: tuple[int, int, int, int]             # x0,y0,x1,y1 prompt box (image px)
    pos_points: list[tuple[int, int]] = field(default_factory=list)
    neg_points: list[tuple[int, int]] = field(default_factory=list)
    prob: np.ndarray | None = None             # (H,W) float32 SAM2 soft mask
    z_order: int = 0
    source: str = "sam2"                        # "sam2" | "clipseg" | "manual"
    children: list["Part"] = field(default_factory=list)

    def mask(self, thr: float = 0.5) -> np.ndarray | None:
        return (self.prob > thr) if self.prob is not None else None

    def label(self) -> str:
        kids = f" [{len(self.children)}]" if self.children else ""
        return f"{self.name}  (z{self.z_order}){kids}"

    def is_group(self) -> bool:
        return bool(self.children)

    def iter_descendants(self):
        """Depth-first walk of this node's subtree (excluding self)."""
        for child in self.children:
            yield child
            yield from child.iter_descendants()

    def find_parent_of(self, target: "Part") -> "Part | None":
        for child in self.children:
            if child is target:
                return self
            found = child.find_parent_of(target)
            if found is not None:
                return found
        return None

    # Same point-editing helper as Character, so the GUI handlers are identical.
    remove_nearest_point = Character.remove_nearest_point


@dataclass
class Workspace:
    """One independent editing context: a base image, its SAM2 encoding/matte,
    and the characters + part trees living on it.

    The *main* workspace is the original image; **isolating** a character makes a
    new workspace whose base image is just that character (others transparent),
    so edits there (add box / paint / cut parts) no longer affect the original,
    and vice-versa.  Models are NOT here — they're shared on the Studio.
    """
    name: str
    image_bgr: np.ndarray | None = None
    source_path: str | None = None
    characters: list[Character] = field(default_factory=list)
    parts: dict[int, list[Part]] = field(default_factory=dict)
    is_main: bool = False
    _encoded: object = None                    # SAM2 SamImage (lazy, per image)
    _fg_prob: np.ndarray | None = None


class Studio:
    """Holds the workspaces (main + isolated), the active one, and the models.

    For backwards compatibility the *active* workspace's fields are mirrored onto
    the Studio (``image_bgr``, ``_encoded``, ``characters``, ``parts`` …) so all
    existing methods keep working on "the current image" unchanged.
    """

    def __init__(self):
        # Workspaces: index 0 is always the main (original-image) workspace.
        self.workspaces: list[Workspace] = [Workspace(name="Main", is_main=True)]
        self.active_idx = 0
        # Mirror of the active workspace (kept in sync by _load_active/_save_active).
        self.image_bgr: np.ndarray | None = None
        self.source_path: str | None = None
        self._encoded = None
        self._fg_prob: np.ndarray | None = None
        self.characters: list[Character] = []
        self.parts: dict[int, list[Part]] = {}
        # lazy model handles (shared across all workspaces)
        self._person = self._face = self._sam = self._fg = None
        self._lama_sess = None
        self._gender = None
        self._clipseg = None
        self._last_peak = 0.0          # CLIPSeg peak of the most recent part search
        # Fill enclosed interior holes + harden interior alpha on cutouts so
        # high-contrast features (logos, highlights) don't read as see-through.
        # Toggleable from the UI; default on. See _solidify_alpha.
        self.solid_fill = True

    # --- workspace state mirroring ------------------------------------------
    _WS_FIELDS = ("image_bgr", "source_path", "_encoded", "_fg_prob",
                  "characters", "parts")

    @property
    def active(self) -> Workspace:
        return self.workspaces[self.active_idx]

    @property
    def main(self) -> Workspace:
        return self.workspaces[0]

    def _save_active(self):
        """Copy the mirrored live fields back into the active Workspace."""
        ws = self.workspaces[self.active_idx]
        for f in self._WS_FIELDS:
            setattr(ws, f, getattr(self, f))

    def _load_active(self):
        """Mirror the active Workspace's fields onto the Studio."""
        ws = self.workspaces[self.active_idx]
        for f in self._WS_FIELDS:
            setattr(self, f, getattr(ws, f))

    def set_active(self, idx: int):
        """Switch which workspace is being edited (saves the current one first)."""
        if idx == self.active_idx or not (0 <= idx < len(self.workspaces)):
            return
        self._save_active()
        self.active_idx = idx
        self._load_active()

    def workspace_of_character(self, ch: Character) -> Workspace | None:
        self._save_active()
        for ws in self.workspaces:
            if ch in ws.characters:
                return ws
        return None

    def invalidate_image_caches(self) -> None:
        """Drop the image-dependent caches (SAM2 encoding + foreground matte).

        Call after the active image's pixels change (e.g. inpaint baked in) so a
        later segmentation re-derives both from the new image — clearing only the
        encoding would leave a stale matte gating the new pixels."""
        self._encoded = None
        self._fg_prob = None

    def has_exportable_characters(self) -> bool:
        """True if ANY workspace (main or isolated) has a character to export.

        Used by the Save-PSD guard: characters can live on isolated workspaces,
        not just the active one."""
        self._save_active()
        return any(ws.characters for ws in self.workspaces)

    # --- isolate / merge (layer-like independence) --------------------------
    def isolate_character(self, ch: Character) -> int:
        """Move ``ch`` (and its part tree) onto its own new workspace whose base
        image is just that character (other pixels blanked to white) — so editing
        the original no longer affects it, and vice-versa.

        Returns the new workspace's index.  Same canvas size & coordinates, so
        the character's box/points/parts stay valid; the new workspace re-encodes
        SAM2 lazily on its next cut.  No-op (returns current) if already isolated."""
        self._save_active()
        src = self.workspace_of_character(ch)
        if src is None or not src.is_main:
            # already on a non-main workspace, or not found
            for i, ws in enumerate(self.workspaces):
                if ch in ws.characters:
                    return i
            return self.active_idx

        # Build the isolated base: keep only the character's pixels, blank the
        # rest to white (a clean background SAM2 re-encodes well against).
        # We operate on the main workspace's saved image.
        prev_active = self.active_idx
        self.active_idx = 0
        self._load_active()
        mask = self.clean_mask(ch)
        iso = np.full_like(self.image_bgr, 255)
        iso[mask] = self.image_bgr[mask]

        # Hand the character + its parts to a fresh workspace.
        new_ws = Workspace(
            name=(ch.name.strip() or f"#{ch.index}"),
            image_bgr=iso,
            source_path=self.source_path,
            characters=[ch],
            parts={ch.index: self.parts.get(ch.index, [])},
            is_main=False,
        )
        # Remove from main.
        self.characters = [c for c in self.characters if c is not ch]
        self.parts.pop(ch.index, None)
        self._save_active()                     # persist main without the char

        self.workspaces.append(new_ws)
        # restore previous active mirror (unchanged), caller can switch over
        self.active_idx = prev_active
        self._load_active()
        return len(self.workspaces) - 1

    def merge_back(self, ws: Workspace) -> None:
        """Dissolve an isolated workspace, returning its characters + part trees
        to main.  The base image stays the main original (per design); only the
        character masks/parts come back."""
        if ws.is_main or ws not in self.workspaces:
            return
        self._save_active()
        idx = self.workspaces.index(ws)
        main = self.main
        for c in ws.characters:
            old_index = c.index            # parts are keyed by the ORIGINAL index
            # avoid index clash with existing main characters
            if any(c2.index == c.index for c2 in main.characters):
                c.index = (max((x.index for x in main.characters), default=0)) + 1
            main.characters.append(c)
            main.parts[c.index] = ws.parts.get(old_index, [])
        # drop the workspace; fix active index
        self.workspaces.pop(idx)
        if self.active_idx >= len(self.workspaces):
            self.active_idx = 0
        elif self.active_idx > idx:
            self.active_idx -= 1
        elif self.active_idx == idx:
            self.active_idx = 0
        self._load_active()

    # --- lazy model loaders --------------------------------------------------
    @property
    def person(self) -> YoloDetector:
        if self._person is None:
            self._person = YoloDetector(sam_config.DEFAULT_PERSON_MODEL)
        return self._person

    @property
    def face(self) -> YoloDetector:
        if self._face is None:
            self._face = YoloDetector(sam_config.DEFAULT_FACE_MODEL)
        return self._face

    @property
    def sam(self) -> SamSegmenter:
        if self._sam is None:
            self._sam = SamSegmenter(sam_config.DEFAULT_SAM_ENCODER,
                                     sam_config.DEFAULT_SAM_DECODER)
        return self._sam

    @property
    def fg(self) -> AnimeForeground | None:
        if self._fg is None and Path(sam_config.DEFAULT_SEG_MODEL).is_file():
            self._fg = AnimeForeground(sam_config.DEFAULT_SEG_MODEL)
        return self._fg

    def _lama(self):
        if self._lama_sess is None:
            from tools.lama_flat_inpaint import _create_session
            if not LAMA_MODEL.is_file():
                raise FileNotFoundError(
                    f"LaMa model not found: {LAMA_MODEL}\n"
                    "Get it via ../godot-character-demo/tools/download_lama_model.py"
                )
            self._lama_sess = _create_session(LAMA_MODEL)
        return self._lama_sess

    @property
    def gender(self):
        """WD-tagger gender classifier (anime-gender-detect), or None if missing."""
        if self._gender is None and GENDER_MODEL.is_file() and GENDER_TAGS.is_file():
            from genderdet.gender import GenderClassifier
            self._gender = GenderClassifier(GENDER_MODEL, GENDER_TAGS)
        return self._gender

    @property
    def clipseg(self):
        """CLIPSeg text->heatmap detector (clipseg-detect), or None if missing."""
        if self._clipseg is None:
            self._clipseg = self._make_clipseg()
        return self._clipseg

    @staticmethod
    def _make_clipseg():
        try:
            from clipsegdet import config as cc
            from clipsegdet.detector import ClipSegDetector
            if Path(cc.DEFAULT_MODEL).is_file():
                return ClipSegDetector(cc.DEFAULT_MODEL, cc.DEFAULT_VOCAB,
                                       cc.DEFAULT_MERGES)
        except Exception:
            pass
        return None

    def _clipseg_heatmap(self, prompt: str) -> np.ndarray:
        """CLIPSeg heatmap for ``prompt``, resilient to the cv2.dnn re-entrancy
        crash: the underlying ONNX net can fail on the 2nd+ call in a process, so
        if a call throws we rebuild a fresh detector once and retry. Keeps repeat
        text-cuts in one session working."""
        det = self.clipseg
        if det is None:
            raise RuntimeError("CLIPSeg model not found in ../clipseg-detect/models.")
        try:
            return det.heatmap(self.image_bgr, prompt)
        except Exception:
            fresh = self._make_clipseg()          # rebuild the net and retry once
            if fresh is None:
                raise
            self._clipseg = fresh
            return fresh.heatmap(self.image_bgr, prompt)

    # --- image + auto separation --------------------------------------------
    def load_image(self, path: str) -> np.ndarray:
        try:
            data = Path(path).read_bytes()
        except OSError as err:
            raise ValueError(f"cannot read image: {path}") from err
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"cannot read image: {path}")
        # New image -> back to a single main workspace.
        self.workspaces = [Workspace(name="Main", is_main=True)]
        self.active_idx = 0
        self.image_bgr = img
        self.source_path = str(path)
        self._encoded = None
        self._fg_prob = None
        self.characters = []
        self.parts = {}
        self._save_active()
        return img

    # --- project save/load ---------------------------------------------------
    @staticmethod
    def _encode_png(image: np.ndarray) -> bytes:
        ok, data = cv2.imencode(".png", image)
        if not ok:
            raise ValueError("could not encode PNG")
        return data.tobytes()

    @staticmethod
    def _decode_png(data: bytes, flags: int) -> np.ndarray:
        arr = np.frombuffer(data, dtype=np.uint8)
        image = cv2.imdecode(arr, flags)
        if image is None:
            raise ValueError("could not decode PNG")
        return image

    @staticmethod
    def _character_to_dict(ch: Character, prob_path: str | None) -> dict:
        return {
            "index": int(ch.index),
            "name": ch.name,
            "box": list(ch.box),
            "pos_points": [list(p) for p in ch.pos_points],
            "neg_points": [list(p) for p in ch.neg_points],
            "source": ch.source,
            "face_box": list(ch.face_box) if ch.face_box is not None else None,
            "gender": ch.gender,
            "gender_conf": float(ch.gender_conf),
            "use_matte": bool(ch.use_matte),
            "prob": prob_path,
        }

    @staticmethod
    def _character_from_dict(data: dict, prob: np.ndarray | None) -> Character:
        face_box = data.get("face_box")
        return Character(
            index=int(data["index"]),
            box=tuple(int(v) for v in data["box"]),
            pos_points=[tuple(int(v) for v in p) for p in data.get("pos_points", [])],
            neg_points=[tuple(int(v) for v in p) for p in data.get("neg_points", [])],
            prob=prob,
            source=str(data.get("source", "person")),
            face_box=tuple(int(v) for v in face_box) if face_box is not None else None,
            gender=str(data.get("gender", "?")),
            gender_conf=float(data.get("gender_conf", 0.0)),
            use_matte=bool(data.get("use_matte", True)),
            name=str(data.get("name", "")),
        )

    @staticmethod
    def _part_to_dict(part: "Part", prob_path: str | None) -> dict:
        return {
            "name": part.name,
            "box": list(part.box),
            "pos_points": [list(p) for p in part.pos_points],
            "neg_points": [list(p) for p in part.neg_points],
            "z_order": int(part.z_order),
            "source": part.source,
            "prob": prob_path,
            "children": [],          # filled by the caller (needs its own prob paths)
        }

    @staticmethod
    def _part_from_dict(data: dict, prob: np.ndarray | None,
                        children: list["Part"]) -> "Part":
        return Part(
            name=str(data.get("name", "part")),
            box=tuple(int(v) for v in data["box"]),
            pos_points=[tuple(int(v) for v in p) for p in data.get("pos_points", [])],
            neg_points=[tuple(int(v) for v in p) for p in data.get("neg_points", [])],
            prob=prob,
            z_order=int(data.get("z_order", 0)),
            source=str(data.get("source", "sam2")),
            children=children,
        )

    def save_project(self, path: str | Path, hole: np.ndarray | None = None) -> None:
        """Save ALL workspaces (Main + isolated), each with its image, characters
        and full part trees, into one .acstudio zip (format v2)."""
        self._save_active()
        if self.main.image_bgr is None:
            raise ValueError("no image loaded")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        counter = [0]                            # unique id for prob png filenames

        def save_prob(archive, prob) -> str | None:
            if prob is None:
                return None
            counter[0] += 1
            p = f"prob/{counter[0]}.png"
            u8 = np.clip(prob * 255.0, 0, 255).round().astype(np.uint8)
            archive.writestr(p, self._encode_png(u8))
            return p

        def part_tree(archive, part) -> dict:
            d = self._part_to_dict(part, save_prob(archive, part.prob))
            d["children"] = [part_tree(archive, c) for c in part.children]
            return d

        with ZipFile(target, "w", ZIP_DEFLATED) as archive:
            if hole is not None:
                archive.writestr("hole.png",
                                 self._encode_png(hole.astype(np.uint8) * 255))
            ws_meta = []
            for wi, ws in enumerate(self.workspaces):
                img_path = f"ws{wi}/image.png"
                archive.writestr(img_path, self._encode_png(ws.image_bgr))
                chars = []
                for ch in ws.characters:
                    cd = self._character_to_dict(ch, save_prob(archive, ch.prob))
                    cd["parts"] = [part_tree(archive, p)
                                   for p in ws.parts.get(ch.index, [])]
                    chars.append(cd)
                ws_meta.append({
                    "name": ws.name, "is_main": bool(ws.is_main),
                    "source_path": ws.source_path, "image": img_path,
                    "characters": chars,
                })
            archive.writestr(
                "project.json",
                json.dumps(
                    {
                        "format": "anime-cutout-studio",
                        "version": 2,
                        "active_idx": self.active_idx,
                        "hole": "hole.png" if hole is not None else None,
                        "workspaces": ws_meta,
                    },
                    ensure_ascii=False, indent=2,
                ),
            )

    def load_project(self, path: str | Path) -> np.ndarray | None:
        with ZipFile(path, "r") as archive:
            project = json.loads(archive.read("project.json").decode("utf-8"))

            def read_prob(prob_path):
                if not prob_path:
                    return None
                return self._decode_png(archive.read(prob_path),
                                        cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255.0

            def load_part(d) -> Part:
                children = [load_part(c) for c in d.get("children", [])]
                return self._part_from_dict(d, read_prob(d.get("prob")), children)

            if project.get("version", 1) >= 2:
                self.workspaces = []
                for wd in project.get("workspaces", []):
                    ws = Workspace(
                        name=str(wd.get("name", "Main")),
                        image_bgr=self._decode_png(archive.read(wd["image"]),
                                                   cv2.IMREAD_COLOR),
                        source_path=wd.get("source_path"),
                        is_main=bool(wd.get("is_main", False)),
                    )
                    for item in wd.get("characters", []):
                        ch = self._character_from_dict(item, read_prob(item.get("prob")))
                        ws.characters.append(ch)
                        ws.parts[ch.index] = [load_part(p)
                                              for p in item.get("parts", [])]
                    self.workspaces.append(ws)
                if not self.workspaces:
                    self.workspaces = [Workspace(name="Main", is_main=True)]
                self.active_idx = min(int(project.get("active_idx", 0)),
                                      len(self.workspaces) - 1)
            else:
                # legacy v1: single image + flat characters (no parts)
                self.workspaces = [Workspace(name="Main", is_main=True)]
                self.active_idx = 0
                ws = self.main
                ws.image_bgr = self._decode_png(
                    archive.read(project.get("image", "image.png")), cv2.IMREAD_COLOR)
                ws.source_path = project.get("source_path")
                for item in project.get("characters", []):
                    ws.characters.append(
                        self._character_from_dict(item, read_prob(item.get("prob"))))

            self._load_active()
            self._encoded = None
            self._fg_prob = None
            hole_path = project.get("hole")
            if hole_path:
                return self._decode_png(archive.read(hole_path),
                                        cv2.IMREAD_GRAYSCALE) > 127
        return None

    def auto_separate(self, conf: float = 0.3, face_conf: float = 0.25):
        """Detect people + faces, encode once, create one Character per person."""
        img = self.image_bgr
        persons = self.person.detect(img, conf=conf)
        faces = self.face.detect(img, conf=face_conf)
        self._fg_prob = self.fg.probability(img) if self.fg else None
        self._encoded = self.sam.encode(img)

        self.characters = []
        for i, pb in enumerate(persons, 1):
            own = [f for f in faces if box_contains_center(pb, f)]
            other = [f for f in faces if f not in own]
            # largest own face for the gender crop
            face_box = max(own, key=lambda f: f.area).xyxy if own else None
            ch = Character(
                index=i, box=pb.xyxy,
                pos_points=[f.center() for f in own],
                neg_points=[f.center() for f in other],
                face_box=face_box,
            )
            self._segment(ch)
            self.characters.append(ch)
        self.classify_genders()
        return self.characters

    # --- gender per character (WD tagger) -----------------------------------
    def classify_genders(self):
        """Label each character male/female from its face crop (body fallback)."""
        clf = self.gender
        if clf is None:
            return
        img = self.image_bgr
        for ch in self.characters:
            if ch.face_box is not None:
                fx0, fy0, fx1, fy1 = ch.face_box
                # pad the face to include hair (a strong cue)
                pw, ph = int((fx1 - fx0) * 0.4), int((fy1 - fy0) * 0.5)
                fx0, fy0 = max(0, fx0 - pw), max(0, fy0 - ph)
                fx1, fy1 = fx1 + pw, fy1 + ph
                crop = img[fy0:fy1, fx0:fx1]
            else:
                x0, y0, x1, y1 = ch.box
                crop = img[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            score = clf.classify(crop)
            ch.gender = score.label
            ch.gender_conf = max(score.female, score.male)

    def cut_by_prompt(
        self,
        prompt: str,
        rel_thr: float = 0.55,
        progress: Callable[[str], None] | None = None,
    ) -> Character:
        """Zero-shot: locate ``prompt`` with CLIPSeg, then cut it out with SAM2.

        CLIPSeg gives a heatmap for any free text (a sword, a crown, a dog…); we
        take the high-probability region's bounding box + its peak point as the
        SAM2 prompt, so the new object isn't limited to detected people/genders.
        """
        def report(message: str) -> None:
            if progress is not None:
                progress(message)

        report(f'Loading CLIPSeg for "{prompt}"...')
        h, w = self.image_bgr.shape[:2]
        report(f'Searching image for "{prompt}"...')
        hm = cv2.resize(self._clipseg_heatmap(prompt).astype(np.float32), (w, h))
        peak = float(hm.max())
        if peak < 0.20:
            report(f'No confident match for "{prompt}" (max match {peak:.2f}).')
            raise ValueError(f"couldn't find \"{prompt}\" in the image "
                             f"(max match {peak:.2f}).")
        # region = pixels above a fraction of the peak; box from its extent.
        report("Preparing the SAM2 prompt box...")
        region = hm >= peak * rel_thr
        region = cv2.morphologyEx(region.astype(np.uint8), cv2.MORPH_OPEN,
                                  np.ones((5, 5), np.uint8)).astype(bool)
        ys, xs = np.where(region if region.any() else hm >= peak * 0.4)
        box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        py, px = np.unravel_index(int(hm.argmax()), hm.shape)   # peak point
        # use_matte=False: arbitrary objects aren't necessarily anime foreground.
        report("Cutting the new object with SAM2...")
        return self.add_character_from_box(box, point=(int(px), int(py)),
                                           use_matte=False)

    # --- (re)segment a single character with its current points -------------
    def _effective_box(self, ch: Character):
        """The prompt box grown to include any positive points the user added
        outside the original box (with a margin), so clicking on a missed limb
        (e.g. a foot below the box) actually extends the mask there."""
        x0, y0, x1, y1 = ch.box
        if ch.pos_points:
            h, w = self.image_bgr.shape[:2]
            pad = 24
            xs = [p[0] for p in ch.pos_points]
            ys = [p[1] for p in ch.pos_points]
            x0 = max(0, min(x0, min(xs) - pad))
            y0 = max(0, min(y0, min(ys) - pad))
            x1 = min(w, max(x1, max(xs) + pad))
            y1 = min(h, max(y1, max(ys) + pad))
        return (x0, y0, x1, y1)

    def _pos_override(self, ch: Character, radius: int = 70) -> np.ndarray | None:
        """A mask around the user's positive points. These are an explicit human
        instruction ("this belongs to the character"), so within this region the
        anime-foreground matte must NOT veto the pixels — that's what let a foot
        the matte mis-read as background get added when you click it."""
        if not ch.pos_points:
            return None
        h, w = self.image_bgr.shape[:2]
        ov = np.zeros((h, w), np.uint8)
        for (px, py) in ch.pos_points:
            cv2.circle(ov, (int(px), int(py)), radius, 1, -1)
        return ov.astype(bool)

    def _segment(self, ch: Character):
        m = self._encoded.prompt(self._effective_box(ch), pos_points=ch.pos_points,
                                 neg_points=ch.neg_points)
        prob = m.prob
        # The anime-foreground matte only makes sense for character bodies; a
        # manually-added object (sword, dog…) may not be "anime foreground", so
        # skip the matte gate for those.
        if self._fg_prob is not None and ch.use_matte:
            fg_min = 0.3
            gate = np.where(self._fg_prob >= fg_min, 1.0, self._fg_prob / fg_min)
            ov = self._pos_override(ch)
            if ov is not None:
                gate[ov] = 1.0          # user clicked here -> matte can't suppress it
            prob = prob * gate
        ch.prob = prob.astype(np.float32)

    def resegment(self, ch: Character):
        """Re-run SAM2 for one character after the user edited its points."""
        self._ensure_encoded()
        self._segment(ch)

    # --- manual object: add a new character from a user-drawn box/point ------
    def _ensure_encoded(self):
        """Encode the current image with SAM2 if not already done."""
        if self._encoded is None:
            if self._fg_prob is None and self.fg is not None:
                self._fg_prob = self.fg.probability(self.image_bgr)
            self._encoded = self.sam.encode(self.image_bgr)

    def add_character_from_box(self, box, point=None, use_matte=False) -> Character:
        """Create a new character by prompting SAM2 with a user box (+optional point).

        ``box`` is (x0,y0,x1,y1) in image pixels. ``use_matte=False`` because this
        is for *arbitrary* objects, not necessarily anime-foreground bodies.
        Other characters' faces become negative points so it won't grab them.
        """
        self._ensure_encoded()
        x0, y0, x1, y1 = [int(v) for v in box]
        x0, x1 = sorted((max(0, x0), max(0, x1)))
        y0, y1 = sorted((max(0, y0), max(0, y1)))
        h, w = self.image_bgr.shape[:2]
        x1, y1 = min(w, x1), min(h, y1)
        if x1 - x0 < 3 or y1 - y0 < 3:
            raise ValueError("box too small")
        idx = (max((c.index for c in self.characters), default=0)) + 1
        pos = [point] if point else []
        ch = Character(index=idx, box=(x0, y0, x1, y1), pos_points=pos,
                       source="manual", gender="?")
        ch.use_matte = use_matte
        self._segment(ch)
        self.characters.append(ch)
        return ch

    def add_empty_character(self, name: str = "") -> Character:
        """Create a named character with no mask yet, for manual carving.

        The box spans the whole image so the first +Box / positive click can
        define its mask anywhere; ``prob`` starts all-zero. Use this when you want
        to name a subject up front, then draw/click it out by hand."""
        if self.image_bgr is None:
            raise ValueError("no image loaded")
        h, w = self.image_bgr.shape[:2]
        idx = (max((c.index for c in self.characters), default=0)) + 1
        ch = Character(index=idx, box=(0, 0, w, h), source="manual",
                       gender="?", use_matte=False, name=name)
        ch.prob = np.zeros((h, w), np.float32)
        self.characters.append(ch)
        return ch

    def remove_character(self, ch: Character):
        if ch in self.characters:
            self.characters.remove(ch)

    # --- fine parts: an arbitrary-depth containment TREE per character -------
    def parts_of(self, parent: Character) -> list[Part]:
        """The character's root parts (each a tree node)."""
        return self.parts.setdefault(parent.index, [])

    def iter_parts(self, parent: Character):
        """Depth-first walk of every part in the character's tree."""
        for root in self.parts.get(parent.index, []):
            yield root
            yield from root.iter_descendants()

    def find_owner(self, target: Part) -> tuple[Character, Part | None] | None:
        """Locate ``target`` in the trees: returns (character, parent_part) where
        parent_part is None if ``target`` is a root part of that character."""
        for ch in self.characters:
            for root in self.parts.get(ch.index, []):
                if root is target:
                    return ch, None
                p = root.find_parent_of(target)
                if p is not None:
                    return ch, p
        return None

    def _clip_mask_for(self, character: Character, parent_part: Part | None) -> np.ndarray:
        """The containment mask a new/edited node must stay inside: the parent
        Part's mask if nested, else the Character's clean mask.

        Fallback: if that mask is empty (e.g. an empty character just added with
        no mask yet, or a parent part with no pixels), use the whole image so a
        first cut isn't blocked — the user can refine/clip afterwards."""
        if parent_part is not None and parent_part.prob is not None:
            clip = (parent_part.prob > 0.5).astype(np.float32)
        else:
            clip = self.clean_mask(character).astype(np.float32)
        if clip.max() <= 0:                      # nothing to clip to yet
            h, w = self.image_bgr.shape[:2]
            clip = np.ones((h, w), np.float32)
        # Exclude pixels owned by OTHER characters so a part never bleeds onto a
        # neighbour (the dual-body case: a partner's arm pressed against her).
        clip = self._exclude_other_characters(character, clip)
        return clip

    def _other_character_mask(self, character: Character) -> np.ndarray | None:
        """Bool mask of pixels the exclusive label map assigns to a DIFFERENT
        character (None if single-character or none found)."""
        if len(self.characters) < 2:
            return None
        labels = self.label_map()
        others = (labels != 0) & (labels != character.index)
        return others if others.any() else None

    def _exclude_other_characters(self, character: Character,
                                  clip: np.ndarray) -> np.ndarray:
        """Zero out, in ``clip``, pixels owned by a different character."""
        others = self._other_character_mask(character)
        if others is not None:
            clip = clip.copy()
            clip[others] = 0.0
        return clip

    def _clip_bbox(self, clip: np.ndarray) -> tuple[int, int, int, int] | None:
        ys, xs = np.where(clip > 0.5)
        if xs.size == 0:
            return None
        return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)

    def segment_part(self, part: Part, clip: np.ndarray,
                     forbid: np.ndarray | None = None):
        """SAM2-segment one part, clipped to ``clip`` (parent Part or Character
        mask) so it stays inside its parent — siblings may still overlap.

        ``forbid`` (other characters' pixels) is a hard exclusion the positive-
        point override may NOT breach: a human click can pull back a sliver the
        parent clip missed (overriding the matte/parent), but must never reach
        onto a different character."""
        self._ensure_encoded()
        eff = self._effective_box_pts(part.box, part.pos_points)
        m = self._encoded.prompt(eff, pos_points=part.pos_points,
                                 neg_points=part.neg_points)
        prob = m.prob
        clip = clip.astype(np.float32)
        # Positive clicks override the clip so a user can pull in a sliver the
        # parent mask narrowly missed.
        ov = self._pos_override(part)
        if ov is not None:
            clip = np.maximum(clip, ov.astype(np.float32))
        if forbid is not None:                  # but never onto another character
            clip = clip * (~forbid).astype(np.float32)
        part.prob = (prob * clip).astype(np.float32)

    def resegment_part(self, part: Part):
        """Re-run SAM2 for one part using its current owner's clip mask, then
        re-clip its whole subtree (their containment domain changed)."""
        found = self.find_owner(part)
        if found is None:
            return
        character, parent_part = found
        forbid = self._other_character_mask(character)
        self.segment_part(part, self._clip_mask_for(character, parent_part), forbid)
        self._resegment_children(part, forbid)

    def _resegment_children(self, node: Part, forbid: np.ndarray | None = None):
        if node.prob is None:
            return
        clip = (node.prob > 0.5).astype(np.float32)
        for child in node.children:
            self.segment_part(child, clip, forbid)
            self._resegment_children(child, forbid)

    def _effective_box_pts(self, box, pos_points):
        """Box grown to include positive points (margin) — shared by parts."""
        x0, y0, x1, y1 = box
        if pos_points:
            h, w = self.image_bgr.shape[:2]
            pad = 24
            xs = [p[0] for p in pos_points]
            ys = [p[1] for p in pos_points]
            x0 = max(0, min(x0, min(xs) - pad))
            y0 = max(0, min(y0, min(ys) - pad))
            x1 = min(w, max(x1, max(xs) + pad))
            y1 = min(h, max(y1, max(ys) + pad))
        return (x0, y0, x1, y1)

    def add_part_from_box(self, character: Character, name: str, box,
                          point=None, source: str = "manual",
                          parent_part: Part | None = None) -> Part:
        """Add a part from a user-drawn box.  ``parent_part`` nests it under
        another part (its mask becomes the clip domain); else it's a root part of
        ``character``."""
        x0, y0, x1, y1 = [int(v) for v in box]
        x0, x1 = sorted((max(0, x0), max(0, x1)))
        y0, y1 = sorted((max(0, y0), max(0, y1)))
        h, w = self.image_bgr.shape[:2]
        x1, y1 = min(w, x1), min(h, y1)
        if x1 - x0 < 3 or y1 - y0 < 3:
            raise ValueError("box too small")
        part = Part(
            name=name, box=(x0, y0, x1, y1),
            pos_points=[point] if point else [],
            z_order=PART_Z_ORDER.get(name, len(PART_Z_ORDER)),
            source=source,
        )
        self.segment_part(part, self._clip_mask_for(character, parent_part),
                          self._other_character_mask(character))
        siblings = parent_part.children if parent_part is not None \
            else self.parts.setdefault(character.index, [])
        siblings.append(part)
        siblings.sort(key=lambda p: p.z_order)
        return part

    def auto_parts(
        self,
        character: Character,
        names: list[str] | None = None,
        rel_thr: float = 0.55,
        parent_part: Part | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> list[Part]:
        """Batch-cut a list of prompts with CLIPSeg + SAM2 into one tree level.

        Each prompt is located with CLIPSeg *within the clip domain* (the parent
        Part's mask, or the character's clean mask for the top level), then
        segmented and clipped to it.  Cut nodes are appended as children of
        ``parent_part`` (or root parts of ``character``).  Run it again on a node
        to fill its next level down.  Low-confidence prompts are skipped.
        """
        def report(msg: str) -> None:
            if progress is not None:
                progress(msg)

        det = self.clipseg
        if det is None:
            raise RuntimeError("CLIPSeg model not found in ../clipseg-detect/models.")
        self._ensure_encoded()
        clip = self._clip_mask_for(character, parent_part)
        forbid = self._other_character_mask(character)
        made: list[Part] = []
        siblings = parent_part.children if parent_part is not None \
            else self.parts.setdefault(character.index, [])
        siblings.clear()                        # replace this level's previous run

        if names is not None:
            # explicit list: cut each verbatim (used for custom runs)
            singles, pairs = names, []
        else:
            singles, pairs = AUTO_SINGLE_PARTS, AUTO_PAIR_PARTS

        skipped: list[str] = []
        for name in singles:
            report(f'CLIPSeg: "{name}"…')
            part = self._cut_one_part(name, clip, rel_thr=rel_thr, forbid=forbid)
            if part is None:
                skipped.append(name)
                report(f'  skip "{name}" (match {self._last_peak:.2f})')
                continue
            siblings.append(part); made.append(part)
            report(f'  + {name}')
        for base in pairs:
            report(f'CLIPSeg: "{base}" (L/R by position)…')
            parts = self._cut_pair(base, clip, rel_thr=rel_thr, forbid=forbid)
            if not parts:
                skipped.append(base)
                report(f'  skip "{base}" (match {self._last_peak:.2f})')
                continue
            for p in parts:
                siblings.append(p); made.append(p)
                report(f'  + {p.name}')
        if skipped:
            report("Low confidence (use + Box / clicks): " + ", ".join(skipped))
        siblings.sort(key=lambda p: p.z_order)
        return made

    def _cut_one_part(self, prompt: str, clip: np.ndarray,
                      name: str | None = None,
                      rel_thr: float = 0.55,
                      min_peak: float = MIN_PART_PEAK,
                      forbid: np.ndarray | None = None) -> Part | None:
        """Locate ``prompt`` with CLIPSeg inside ``clip``, cut it with SAM2, and
        return a Part clipped to ``clip`` — or None if CLIPSeg isn't confident
        enough (peak < ``min_peak``) or the result is empty.  Shared by auto_parts
        and cut_part_by_prompt.  ``name`` is the resulting part's node/PSD-layer
        name (defaults to ``prompt``).  Sets ``self._last_peak`` for the caller."""
        det = self.clipseg
        if det is None:
            raise RuntimeError("CLIPSeg model not found in ../clipseg-detect/models.")
        self._ensure_encoded()
        node_name = (name or prompt).strip() or prompt
        h, w = self.image_bgr.shape[:2]
        clip = clip.astype(np.float32)
        hm = cv2.resize(self._clipseg_heatmap(prompt).astype(np.float32), (w, h))
        hm = hm * clip                          # restrict to the clip domain
        peak = float(hm.max())
        self._last_peak = peak
        if peak < min_peak:
            return None
        region = hm >= peak * rel_thr
        region = cv2.morphologyEx(region.astype(np.uint8), cv2.MORPH_OPEN,
                                  np.ones((5, 5), np.uint8)).astype(bool)
        if not region.any():
            region = hm >= peak * 0.4
        ys, xs = np.where(region)
        box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        ppy, ppx = np.unravel_index(int(hm.argmax()), hm.shape)
        part = Part(
            name=node_name, box=box,
            pos_points=[(int(ppx), int(ppy))],
            z_order=PART_Z_ORDER.get(node_name, len(PART_Z_ORDER)),
            source="clipseg",
        )
        self.segment_part(part, clip, forbid)
        if part.prob is None or (part.prob > 0.5).sum() < 80:
            return None
        return part

    def _cut_pair(self, base: str, clip: np.ndarray,
                  rel_thr: float = 0.55,
                  forbid: np.ndarray | None = None) -> list[Part]:
        """Cut a paired limb (``base`` e.g. "thigh") into ``left base`` / ``right
        base`` by horizontal position, not by CLIPSeg's unreliable left/right.

        Search the base term once; split the matched region into its two largest
        connected blobs; SAM2 each from its own peak; name by viewer-side
        (image-left = "left"). Falls back to a single part if only one blob."""
        h, w = self.image_bgr.shape[:2]
        clip = clip.astype(np.float32)
        hm = cv2.resize(self._clipseg_heatmap(base).astype(np.float32), (w, h))
        hm = hm * clip
        peak = float(hm.max())
        self._last_peak = peak
        if peak < MIN_PART_PEAK:               # too low to trust -> skip, use box
            return []
        region = hm >= peak * rel_thr
        region = cv2.morphologyEx(region.astype(np.uint8), cv2.MORPH_OPEN,
                                  np.ones((5, 5), np.uint8))
        n, cc, stats, cent = cv2.connectedComponentsWithStats(region)
        # blobs by area (skip background label 0)
        blobs = sorted(range(1, n), key=lambda i: stats[i, cv2.CC_STAT_AREA],
                       reverse=True)[:2]
        if not blobs:
            return []
        if len(blobs) == 1:
            one = self._cut_one_part(base, clip, name=base, rel_thr=rel_thr,
                                     forbid=forbid)
            return [one] if one is not None else []
        # order the two blobs by x-centroid -> left (smaller x), right
        blobs.sort(key=lambda i: cent[i][0])
        out: list[Part] = []
        for side, lab in zip(("left", "right"), blobs):
            blob = (cc == lab)
            ys, xs = np.where(blob)
            box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            # peak point of the heatmap *within this blob* anchors SAM2
            masked = np.where(blob, hm, 0.0)
            ppy, ppx = np.unravel_index(int(masked.argmax()), masked.shape)
            name = f"{side} {base}"
            part = Part(name=name, box=box, pos_points=[(int(ppx), int(ppy))],
                        z_order=PART_Z_ORDER.get(name, len(PART_Z_ORDER)),
                        source="clipseg")
            self.segment_part(part, clip, forbid)
            if part.prob is not None and (part.prob > 0.5).sum() >= 80:
                out.append(part)
        return out

    def cut_part_by_prompt(
        self,
        character: Character,
        prompt: str,
        name: str | None = None,
        parent_part: Part | None = None,
        rel_thr: float = 0.55,
        progress: Callable[[str], None] | None = None,
    ) -> Part:
        """Zero-shot: cut a single part *located* by free text ``prompt`` inside
        the character (or a selected ``parent_part``), append it to that level,
        and name the node ``name`` (defaults to ``prompt``).

        Part-level twin of ``cut_by_prompt``: same CLIPSeg+SAM2 but clips to the
        parent and adds a Part, not a new Character — so after carving "女" you
        keep going by searching "left hand", "hair", etc. to split her down.
        ``prompt`` is only the search cue; ``name`` is the tree/PSD-layer label."""
        def report(msg: str) -> None:
            if progress is not None:
                progress(msg)

        report(f'Searching "{prompt}" inside {character.name or f"#{character.index}"}…')
        clip = self._clip_mask_for(character, parent_part)
        part = self._cut_one_part(prompt, clip, name=name, rel_thr=rel_thr,
                                  forbid=self._other_character_mask(character))
        if part is None:
            if self._last_peak < MIN_PART_PEAK:
                raise ValueError(
                    f'CLIPSeg isn\'t confident about "{prompt}" here '
                    f'(match {self._last_peak:.2f} < {MIN_PART_PEAK:.2f}). '
                    "This text doesn't locate well on this image — use + Box to "
                    "draw it, or click points on the part instead.")
            raise ValueError(f'couldn\'t isolate "{prompt}" inside the selection — '
                             "try + Box or clicking points.")
        siblings = parent_part.children if parent_part is not None \
            else self.parts.setdefault(character.index, [])
        siblings.append(part)
        siblings.sort(key=lambda p: p.z_order)
        report(f'  + {part.name}')
        return part

    @staticmethod
    def _solidify_alpha(prob: np.ndarray, thr: float = 0.5,
                        soft_edge: bool = True) -> np.ndarray:
        """Turn a soft SAM2/matte probability into a solid-interior alpha (uint8).

        Fixes the "hollow" look where high-contrast interior features (a white
        logo, latex highlights) let the anime-foreground matte punch semi-
        transparent holes through the part. We:

        1. Threshold to the part's *shape*.
        2. Flood-fill the background inward from the image border. Whatever the
           flood can't reach is an **enclosed** interior hole — fill only those.
           (A concavity that opens to the outside, e.g. the gap between arms, is
           reachable and stays transparent, so this can never grab neighbouring
           content — it only closes holes your own mask fully surrounds.)
        3. Force the interior to full opacity; keep a soft antialiased rim from
           the original prob so edges (hair, etc.) don't get a hard staircase.
        """
        shape = (prob > thr).astype(np.uint8)
        if not shape.any():
            return np.zeros(prob.shape, np.uint8)
        h, w = shape.shape
        # Flood the background from a 1px border so border-connected zeros are
        # "outside"; the remaining zeros inside `shape` are enclosed holes.
        ff = shape.copy()
        mask = np.zeros((h + 2, w + 2), np.uint8)
        cv2.floodFill(ff, mask, (0, 0), 1)          # (0,0) assumed background
        holes = (ff == 0)                            # unreached zeros == interior holes
        solid = shape.astype(bool) | holes           # shape with holes filled
        alpha = solid.astype(np.float32)
        if soft_edge:
            # Keep the antialiased outer edge: where the original prob is between
            # ~0 and 1 AND lies on the boundary, blend it in so the rim isn't hard.
            rim = solid & (prob < 1.0)
            alpha[rim] = np.maximum(alpha[rim] * 0.0, np.clip(prob[rim], 0, 1))
            alpha = np.maximum(alpha, solid.astype(np.float32) * np.clip(prob, 0, 1))
            # Interior (eroded) is forced fully opaque so no see-through remains.
            interior = cv2.erode(solid.astype(np.uint8), np.ones((3, 3), np.uint8))
            alpha[interior.astype(bool)] = 1.0
        return np.clip(alpha * 255, 0, 255).astype(np.uint8)

    def part_cutout_rgba(self, part: Part, soft: bool = True,
                         solid: bool | None = None) -> np.ndarray:
        """Full-canvas RGBA of one part (alpha = its soft/binary mask).

        ``solid`` (default: follow ``self.solid_fill``) fills enclosed interior
        holes and hardens the interior alpha so high-contrast features don't read
        as see-through. ``None`` uses the studio-wide toggle."""
        bgra = cv2.cvtColor(self.image_bgr, cv2.COLOR_BGR2BGRA)
        if part.prob is None:
            bgra[:, :, 3] = 0
            return bgra
        use_solid = self.solid_fill if solid is None else solid
        if use_solid:
            bgra[:, :, 3] = self._solidify_alpha(part.prob, soft_edge=soft)
        elif soft:
            bgra[:, :, 3] = np.clip(part.prob * 255, 0, 255).astype(np.uint8)
        else:
            bgra[:, :, 3] = (part.prob > 0.5).astype(np.uint8) * 255
        return bgra

    def remove_part(self, part: Part):
        """Remove a part (and its whole subtree) from wherever it lives."""
        found = self.find_owner(part)
        if found is None:
            return
        character, parent_part = found
        siblings = parent_part.children if parent_part is not None \
            else self.parts.get(character.index, [])
        if part in siblings:
            siblings.remove(part)

    # --- exclusive labels (argmax) so masks don't overlap -------------------
    def label_map(self, thr: float = 0.5) -> np.ndarray:
        """(H,W) int32: 0 background, k = character k, by per-pixel argmax."""
        h, w = self.image_bgr.shape[:2]
        if not self.characters:
            return np.zeros((h, w), np.int32)
        stack = np.stack([c.prob for c in self.characters], 0)
        best = stack.argmax(0)
        conf = stack.max(0)
        active = conf > thr
        if self._fg_prob is not None:
            matte_ok = self._fg_prob >= 0.3
            # Pixels the user explicitly clicked as positive override the matte.
            for c in self.characters:
                ov = self._pos_override(c)
                if ov is not None:
                    matte_ok |= ov
            active &= matte_ok
        indexes = np.array([c.index for c in self.characters], dtype=np.int32)
        labels = indexes[best]
        return np.where(active, labels, 0).astype(np.int32)

    def clean_mask(self, ch: Character, thr: float = 0.5) -> np.ndarray:
        """Exclusive, largest-connected-component binary mask for one character."""
        labels = self.label_map(thr)
        m = (labels == ch.index).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, cc = cv2.connectedComponents(m)
        if n > 2:
            big = 1 + int(np.argmax([(cc == i).sum() for i in range(1, n)]))
            m = (cc == big).astype(np.uint8)
        return m.astype(bool)

    def cutout_rgba(self, ch: Character, soft: bool = True,
                    solid: bool | None = None) -> np.ndarray:
        """Transparent RGBA cutout of one character (clean, exclusive).

        ``solid`` (default: follow ``self.solid_fill``) fills enclosed interior
        holes so the body reads solid instead of see-through."""
        m = self.clean_mask(ch)
        bgra = cv2.cvtColor(self.image_bgr, cv2.COLOR_BGR2BGRA)
        use_solid = self.solid_fill if solid is None else solid
        if use_solid and ch.prob is not None:
            # Constrain the prob to the clean (exclusive) mask, then solidify so
            # interior holes fill but the exclusive edge is preserved.
            constrained = np.where(m, ch.prob, 0.0).astype(np.float32)
            bgra[:, :, 3] = self._solidify_alpha(constrained, soft_edge=soft)
        elif soft and ch.prob is not None:
            alpha = np.where(m, ch.prob, 0.0)
            bgra[:, :, 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
        else:
            bgra[:, :, 3] = m.astype(np.uint8) * 255
        return bgra

    # --- inpaint occluded regions with LaMa ---------------------------------
    def inpaint(self, hole: np.ndarray) -> np.ndarray:
        """Fill ``hole`` (bool mask) in the *current image* with LaMa. Returns BGR."""
        from tools.lama_flat_inpaint import run_lama_session
        rgb = cv2.cvtColor(self.image_bgr, cv2.COLOR_BGR2RGB)
        out = run_lama_session(self._lama(), rgb, hole.astype(bool))
        return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)

    @staticmethod
    def inpaint_mean_change(
        before_bgr: np.ndarray,
        after_bgr: np.ndarray,
        hole: np.ndarray,
    ) -> float:
        """Mean absolute BGR change inside the inpaint mask."""
        mask = hole.astype(bool)
        if not mask.any():
            return 0.0
        before = before_bgr.astype(np.int16)
        after = after_bgr.astype(np.int16)
        return float(np.abs(after[mask] - before[mask]).mean())
