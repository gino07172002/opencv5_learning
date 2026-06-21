"""CLIP BPE tokenizer (dependency-free), self-contained for clipseg-detect.

Ported from the clip-search project's tokenizer. CLIPSeg uses the same CLIP text
tokenizer; this loads the HuggingFace ``vocab.json`` + ``merges.txt`` shipped by
Xenova/clipseg-rd64-refined and produces ``input_ids`` (and a matching
``attention_mask``) for the ONNX model.

Verified against reference CLIP token ids: ``"a diagram"`` ->
``[49406, 320, 22697, 49407]``.
"""

from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

CONTEXT_LENGTH = 77  # CLIP fixed sequence length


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
    return html.unescape(html.unescape(text)).strip()


def _whitespace_clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class ClipTokenizer:
    """CLIP BPE tokenizer loading HF ``vocab.json`` + ``merges.txt``."""

    def __init__(self, vocab_path: str | Path, merges_path: str | Path):
        vocab_path, merges_path = Path(vocab_path), Path(merges_path)
        if not vocab_path.is_file() or not merges_path.is_file():
            raise FileNotFoundError(
                f"Tokenizer assets missing: {vocab_path} / {merges_path}"
            )

        self.byte_encoder = _bytes_to_unicode()
        with open(vocab_path, "r", encoding="utf-8") as fh:
            self.encoder = json.load(fh)
        with open(merges_path, "r", encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        merges = [tuple(ln.split()) for ln in lines[1:] if ln and len(ln.split()) == 2]
        self.bpe_ranks = {m: i for i, m in enumerate(merges)}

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
        out: list[int] = []
        text = _whitespace_clean(_basic_clean(text)).lower()
        for token in re.findall(self.pat, text):
            token = "".join(self.byte_encoder[b] for b in token.encode("utf-8"))
            out.extend(self.encoder[t] for t in self._bpe(token).split(" "))
        return out

    def tokenize(
        self, text: str, context_length: int = CONTEXT_LENGTH
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return ``(input_ids, attention_mask)``, each int32 shape (1, ctx).

        Sequence is ``[SOT, ...tokens, EOT]`` truncated to ``context_length``
        (keeping the final EOT), padded with EOT (CLIP pad token). The attention
        mask is 1 over real tokens (through the EOT) and 0 over padding.
        """
        tokens = [self.sot_token] + self.encode(text) + [self.eot_token]
        if len(tokens) > context_length:
            tokens = tokens[: context_length - 1] + [self.eot_token]
        n = len(tokens)
        ids = np.full((1, context_length), self.eot_token, dtype=np.int32)
        ids[0, :n] = tokens
        attn = np.zeros((1, context_length), dtype=np.int32)
        attn[0, :n] = 1
        return ids, attn
