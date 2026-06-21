"""CLIP text encoder backed by OpenCV 5 ``cv2.dnn`` (CPU-only).

This module mirrors :class:`~clipsearch.image_encoder.ClipImageEncoder` and is
designed so that text-search can be enabled by simply supplying:

    1. a CLIP *text* encoder ONNX model, and
    2. the CLIP BPE tokenizer vocabulary (``bpe_simple_vocab_16e6.txt.gz``).

If either is missing, :func:`load_text_encoder` returns ``None`` and the CLI
degrades gracefully to image-only search. The public interface
(``encode_text``) stays stable regardless, so callers do not change.
"""

from __future__ import annotations

import gzip
import html
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from .cv_loader import cv2
from .image_encoder import l2_normalize

CONTEXT_LENGTH = 77  # CLIP fixed sequence length


# --------------------------------------------------------------------------- #
#  BPE tokenizer (port of OpenAI CLIP's SimpleTokenizer, dependency-free)      #
# --------------------------------------------------------------------------- #
@lru_cache()
def _bytes_to_unicode() -> dict[int, str]:
    bs = (
        list(range(ord("!"), ord("~") + 1))
        + list(range(ord("\xa1"), ord("\xac") + 1))
        + list(range(ord("\xae"), ord("\xff") + 1))
    )
    cs = bs[:]
    n = 0
    for b in range(2 ** 8):
        if b not in bs:
            bs.append(b)
            cs.append(2 ** 8 + n)
            n += 1
    return dict(zip(bs, [chr(c) for c in cs]))


def _get_pairs(word: tuple[str, ...]) -> set[tuple[str, str]]:
    return {(word[i], word[i + 1]) for i in range(len(word) - 1)}


def _basic_clean(text: str) -> str:
    text = html.unescape(html.unescape(text))
    return text.strip()


def _whitespace_clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _load_vocab_and_merges(
    vocab_path: Path | None, merges_path: Path | None, gzip_path: Path | None
) -> tuple[dict[str, int], list[tuple[str, str]]]:
    """Load CLIP BPE assets from either HF (vocab.json + merges.txt) or the
    OpenAI gzip (bpe_simple_vocab_16e6.txt.gz) format.

    Returns (encoder, merges) where ``encoder`` maps token-string -> id.
    """
    # Preferred: HuggingFace split files (what Xenova/clip-vit-base-patch32 ships).
    if vocab_path and merges_path and vocab_path.is_file() and merges_path.is_file():
        import json

        with open(vocab_path, "r", encoding="utf-8") as fh:
            encoder = json.load(fh)
        with open(merges_path, "r", encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        # Drop the "#version" header and any blank trailing line.
        merge_lines = [ln for ln in lines[1:] if ln and len(ln.split()) == 2]
        merges = [tuple(ln.split()) for ln in merge_lines]
        return encoder, merges

    # Fallback: OpenAI gzip vocab.
    if gzip_path and gzip_path.is_file():
        with gzip.open(gzip_path, "rt", encoding="utf-8") as fh:
            raw = fh.read().split("\n")
        raw = raw[1 : 49152 - 256 - 2 + 1]
        merges = [tuple(m.split()) for m in raw if m]
        vocab = list(_bytes_to_unicode().values())
        vocab = vocab + [v + "</w>" for v in vocab]
        for merge in merges:
            vocab.append("".join(merge))
        vocab.extend(["<|startoftext|>", "<|endoftext|>"])
        encoder = {tok: i for i, tok in enumerate(vocab)}
        return encoder, merges

    raise FileNotFoundError(
        "No CLIP tokenizer assets found. Provide either vocab.json + merges.txt "
        "or bpe_simple_vocab_16e6.txt.gz."
    )


class SimpleTokenizer:
    """CLIP BPE tokenizer.

    Accepts HuggingFace-style assets (``vocab.json`` + ``merges.txt``) or the
    OpenAI gzip vocab. Pass either ``vocab_path`` + ``merges_path`` or
    ``gzip_path``.
    """

    def __init__(
        self,
        vocab_path: str | Path | None = None,
        merges_path: str | Path | None = None,
        gzip_path: str | Path | None = None,
    ):
        self.byte_encoder = _bytes_to_unicode()
        self.byte_decoder = {v: k for k, v in self.byte_encoder.items()}

        self.encoder, merges = _load_vocab_and_merges(
            Path(vocab_path) if vocab_path else None,
            Path(merges_path) if merges_path else None,
            Path(gzip_path) if gzip_path else None,
        )
        self.bpe_ranks = {merge: i for i, merge in enumerate(merges)}
        self.cache = {
            "<|startoftext|>": "<|startoftext|>",
            "<|endoftext|>": "<|endoftext|>",
        }
        self.pat = re.compile(
            r"<\|startoftext\|>|<\|endoftext\|>|'s|'t|'re|'ve|'m|'ll|'d|"
            r"[a-z]+|[0-9]|[^\sa-z0-9]+",
            re.IGNORECASE,
        )
        self.sot_token = self.encoder["<|startoftext|>"]
        self.eot_token = self.encoder["<|endoftext|>"]

    def _bpe(self, token: str) -> str:
        if token in self.cache:
            return self.cache[token]
        word = tuple(token[:-1]) + (token[-1] + "</w>",)
        pairs = _get_pairs(word)
        if not pairs:
            return token + "</w>"

        while True:
            bigram = min(pairs, key=lambda p: self.bpe_ranks.get(p, float("inf")))
            if bigram not in self.bpe_ranks:
                break
            first, second = bigram
            new_word: list[str] = []
            i = 0
            while i < len(word):
                try:
                    j = word.index(first, i)
                except ValueError:
                    new_word.extend(word[i:])
                    break
                new_word.extend(word[i:j])
                i = j
                if word[i] == first and i < len(word) - 1 and word[i + 1] == second:
                    new_word.append(first + second)
                    i += 2
                else:
                    new_word.append(word[i])
                    i += 1
            word = tuple(new_word)
            if len(word) == 1:
                break
            pairs = _get_pairs(word)
        result = " ".join(word)
        self.cache[token] = result
        return result

    def encode(self, text: str) -> list[int]:
        bpe_tokens: list[int] = []
        text = _whitespace_clean(_basic_clean(text)).lower()
        for token in re.findall(self.pat, text):
            token = "".join(self.byte_encoder[b] for b in token.encode("utf-8"))
            bpe_tokens.extend(self.encoder[t] for t in self._bpe(token).split(" "))
        return bpe_tokens

    def tokenize(self, text: str, context_length: int = CONTEXT_LENGTH) -> np.ndarray:
        """Return an int32 array of shape (1, context_length).

        Sequence is ``[SOT, ...tokens, EOT]`` truncated to ``context_length``
        (keeping the final EOT), then padded with the EOT/pad token to the full
        length — matching HuggingFace CLIPTokenizer (pad_token == EOT).
        """
        tokens = [self.sot_token] + self.encode(text) + [self.eot_token]
        if len(tokens) > context_length:
            tokens = tokens[: context_length - 1] + [self.eot_token]
        # CLIP pads with the EOT token id.
        result = np.full((1, context_length), self.eot_token, dtype=np.int32)
        result[0, : len(tokens)] = tokens
        return result


# --------------------------------------------------------------------------- #
#  Text encoder                                                                #
# --------------------------------------------------------------------------- #
class ClipTextEncoder:
    """Wraps a CLIP text-encoder ONNX model loaded through ``cv2.dnn``.

    Targets the Xenova/clip-vit-base-patch32 export:
        input  'input_ids'  int32 [1, 77]
        output 'text_embeds' float32 [1, D]
    """

    INPUT_NAME = "input_ids"
    OUTPUT_NAME = "text_embeds"

    def __init__(self, model_path: str | Path, tokenizer: SimpleTokenizer):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Text encoder ONNX not found: {self.model_path}")
        self.tokenizer = tokenizer
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass

    def encode_text(self, text: str) -> np.ndarray:
        """Encode a text string into a 1-D normalized embedding vector."""
        tokens = self.tokenizer.tokenize(text)  # int32 [1, 77]
        self.net.setInput(tokens, self.INPUT_NAME)
        out = self.net.forward(self.OUTPUT_NAME)
        out = np.asarray(out, dtype=np.float32).reshape(out.shape[0], -1)
        return l2_normalize(out, axis=1)[0]


def load_text_encoder(
    model_path: str | Path | None,
    vocab_path: str | Path | None = None,
    merges_path: str | Path | None = None,
    gzip_path: str | Path | None = None,
) -> ClipTextEncoder | None:
    """Best-effort construction of a text encoder.

    Returns ``None`` (instead of raising) when the model or tokenizer assets are
    unavailable, so the CLI degrades to image-only search. The public interface
    (:meth:`ClipTextEncoder.encode_text`) is stable regardless.

    Tokenizer assets: provide ``vocab_path`` + ``merges_path`` (HF format, as
    shipped by Xenova/clip-vit-base-patch32) OR ``gzip_path`` (OpenAI gzip).
    """
    if not model_path or not Path(model_path).is_file():
        return None

    have_hf = (
        vocab_path and merges_path
        and Path(vocab_path).is_file() and Path(merges_path).is_file()
    )
    have_gzip = gzip_path and Path(gzip_path).is_file()
    if not (have_hf or have_gzip):
        return None

    try:
        tokenizer = SimpleTokenizer(
            vocab_path=vocab_path if have_hf else None,
            merges_path=merges_path if have_hf else None,
            gzip_path=gzip_path if have_gzip else None,
        )
        return ClipTextEncoder(model_path, tokenizer)
    except Exception as exc:  # noqa: BLE001 - intentional graceful degradation
        print(f"[text-search disabled] could not load text encoder: {exc}")
        return None
