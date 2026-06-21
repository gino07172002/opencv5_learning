#!/usr/bin/env python
"""Download a 30-image, 6-class demo gallery for the classification demo.

Classes (5 images each): dog, cat, mountain, city, food, beach.
Filenames are ``<class>_<n>.jpg`` so the class is the ground-truth label used by
tools/classify_demo.py.

Sources are free, keyword-based image endpoints, so the *exact* photos vary run
to run, but each stays on-topic for its class. A handful of atypical shots is
expected (and is actually a good test of CLIP's content-based matching).

    python tools/download_gallery.py --out gallery
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0"}

# Keyword endpoints per class. dog/cat use dedicated APIs; the rest use
# loremflickr keyword search (content matches the keyword).
LOREMFLICKR = {
    "mountain": "mountain,landscape",
    "city": "city,skyline",
    "food": "food,meal",
    "beach": "beach,ocean",
}


def fetch(url: str, dst: Path, retries: int = 3) -> int:
    last = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
            dst.write_bytes(data)
            return len(data)
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.5)
    raise RuntimeError(f"{url} -> {last}")


def dog_urls(n: int) -> list[str]:
    req = urllib.request.Request(
        f"https://dog.ceo/api/breeds/image/random/{n}", headers=UA
    )
    j = json.loads(urllib.request.urlopen(req, timeout=40).read())
    return j["message"][:n]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="gallery")
    ap.add_argument("--per-class", type=int, default=5)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    k = args.per_class
    ok = fail = 0

    # dog
    try:
        for i, url in enumerate(dog_urls(k), 1):
            try:
                fetch(url, out / f"dog_{i}.jpg")
                ok += 1
                print(f"ok   dog_{i}.jpg")
            except Exception as exc:  # noqa: BLE001
                fail += 1
                print(f"FAIL dog_{i}.jpg  {exc}")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL dog list: {exc}")

    # cat
    sizes = [(640, 480), (600, 500), (680, 480), (640, 520), (700, 500)]
    for i in range(1, k + 1):
        w, h = sizes[(i - 1) % len(sizes)]
        try:
            fetch(f"https://placecats.com/{w}/{h}", out / f"cat_{i}.jpg")
            ok += 1
            print(f"ok   cat_{i}.jpg")
        except Exception as exc:  # noqa: BLE001
            fail += 1
            print(f"FAIL cat_{i}.jpg  {exc}")

    # keyword classes
    for cls, kw in LOREMFLICKR.items():
        for i in range(1, k + 1):
            url = f"https://loremflickr.com/640/480/{kw}?lock={i}"
            try:
                fetch(url, out / f"{cls}_{i}.jpg")
                ok += 1
                print(f"ok   {cls}_{i}.jpg")
            except Exception as exc:  # noqa: BLE001
                fail += 1
                print(f"FAIL {cls}_{i}.jpg  {exc}")
            time.sleep(0.3)

    print(f"\nDone: {ok} ok, {fail} failed -> {out}")
    if fail:
        print("Re-run to retry any failures (free endpoints occasionally 500).")
        return 1
    print("\nNext:")
    print(f"  python app.py index ./{out} --index gallery_index.npz")
    print("  python tools/classify_demo.py --gallery gallery --index gallery_index.npz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
