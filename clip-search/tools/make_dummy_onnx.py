#!/usr/bin/env python
"""Generate a *dummy* CLIP-shaped image encoder ONNX, with no onnx/torch dependency.

This is a TEST FIXTURE, not a real CLIP model. It produces a valid ONNX graph
that cv2.dnn can load:

    input  : "pixel_values"  float32 [1, 3, 224, 224]
    Flatten -> [1, 150528]
    MatMul with a fixed random weight [150528, embed_dim]
    output : "image_embeds"   float32 [1, embed_dim]

(I/O names match Xenova/clip-vit-base-patch32 so the search tool runs unchanged.)

Because the weight is deterministic (seeded), distinct images map to distinct,
stable embeddings — enough to validate preprocessing, indexing, npz caching and
cosine-similarity ranking end to end.

We serialize the ONNX protobuf by hand using a tiny varint/length-delimited
writer, so the script runs on a bare Python install.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

import numpy as np

# ----------------------- minimal protobuf wire writer ---------------------- #
def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _tag(field: int, wire: int) -> bytes:
    return _varint((field << 3) | wire)


def _ld(field: int, payload: bytes) -> bytes:  # length-delimited (wire type 2)
    return _tag(field, 2) + _varint(len(payload)) + payload


def _vint(field: int, value: int) -> bytes:  # varint (wire type 0)
    return _tag(field, 0) + _varint(value)


def _str(field: int, s: str) -> bytes:
    return _ld(field, s.encode("utf-8"))


# ------------------------------ ONNX builders ------------------------------ #
# TensorProto.DataType.FLOAT == 1
FLOAT = 1


def _tensor_proto(name: str, dims: list[int], raw: bytes, data_type: int = FLOAT) -> bytes:
    body = b""
    for d in dims:
        body += _vint(1, d)            # dims
    body += _vint(2, data_type)        # data_type
    body += _ld(9, raw)                # raw_data
    body += _str(8, name)              # name
    return body


def _value_info(name: str, dims: list[int]) -> bytes:
    # TypeProto.Tensor
    tensor_type = _vint(1, FLOAT)      # elem_type
    shape = b""
    for d in dims:
        dim = _vint(1, d)              # dim_value
        shape += _ld(1, dim)           # TensorShapeProto.dim
    tensor_type += _ld(2, shape)       # shape
    type_proto = _ld(1, tensor_type)   # TypeProto.tensor_type
    vi = _str(1, name) + _ld(2, type_proto)
    return vi


def _node(op_type: str, inputs: list[str], outputs: list[str], name: str,
          attrs: bytes = b"") -> bytes:
    body = b""
    for i in inputs:
        body += _str(1, i)
    for o in outputs:
        body += _str(2, o)
    body += _str(3, name)
    body += _str(4, op_type)
    body += attrs
    return body


def _attr_int(name: str, value: int) -> bytes:
    # AttributeProto: name(1), i(3), type(20=INT)
    body = _str(1, name) + _vint(3, value) + _vint(20, 2)  # type INT == 2
    return body


def build_model(embed_dim: int, size: int = 224, seed: int = 1234) -> bytes:
    in_dim = 3 * size * size
    rng = np.random.default_rng(seed)
    # Scale weights down so outputs stay in a reasonable range pre-normalization.
    weight = (rng.standard_normal((in_dim, embed_dim)) / np.sqrt(in_dim)).astype(np.float32)
    w_raw = weight.tobytes()

    initializer = _tensor_proto("W", [in_dim, embed_dim], w_raw)

    flatten_attr = _attr_int("axis", 1)
    n_flatten = _node("Flatten", ["pixel_values"], ["flat"], "flatten",
                      _ld(5, flatten_attr))           # node.attribute field 5
    n_matmul = _node("MatMul", ["flat", "W"], ["image_embeds"], "matmul")

    graph = b""
    graph += _ld(1, n_flatten)                         # node
    graph += _ld(1, n_matmul)                          # node
    graph += _str(2, "clip_dummy_image_encoder")       # name
    graph += _ld(5, initializer)                       # initializer
    graph += _ld(11, _value_info("pixel_values", [1, 3, size, size]))  # input
    graph += _ld(12, _value_info("image_embeds", [1, embed_dim]))      # output

    # ModelProto
    model = b""
    model += _vint(1, 7)                               # ir_version
    opset = _vint(2, 13)                               # OperatorSetIdProto.version
    model += _ld(8, opset)                             # opset_import
    model += _str(3, "clipsearch-dummy")               # producer_name
    model += _ld(7, graph)                             # graph
    return model


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate a dummy CLIP-shaped ONNX (test fixture).")
    ap.add_argument("--out", default="models/clip_image_encoder.onnx")
    ap.add_argument("--embed-dim", type=int, default=512)
    ap.add_argument("--size", type=int, default=224)
    args = ap.parse_args()

    data = build_model(args.embed_dim, args.size)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"Wrote dummy ONNX ({len(data)} bytes) -> {out}")
    print(f"  input 'pixel_values' [1,3,{args.size},{args.size}] -> output 'image_embeds' [1,{args.embed_dim}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
