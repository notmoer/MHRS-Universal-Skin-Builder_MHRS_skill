"""STM TEX.28 for this builder: one 2D image, complete BC7 mode 6 mip chain.

Linear mip records: absolute offset, BC7 row pitch, and byte length. No Java, game
installation, native texture libraries or temporary files are needed.
"""
import struct

import numpy as np
from PIL import Image


HEADER = struct.Struct('<4sIHHHBBII8sIHH')
MIP = struct.Struct('<QII')
WEIGHTS = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.uint16)
SHIFTS = np.arange(0, 64, 4, dtype=np.uint64)
LIMIT = 4096


def _mode6(image):
    """Batch endpoint selection and projection. Keep the alpha endpoint LSB."""
    w, h = image.size
    cols, rows = (w+3)//4, (h+3)//4
    pixels = np.asarray(image)
    if w % 4 or h % 4:
        pixels = np.pad(pixels, ((0, -h % 4), (0, -w % 4), (0, 0)), mode='edge')
    blocks = pixels.reshape(rows, 4, cols, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    out = np.zeros((len(blocks), 2), '<u8')
    for start in range(0, len(blocks), 4096):
        x = blocks[start:start+4096].astype(np.int32)
        span = np.ptp(x, axis=1)
        span[:, 3] *= 2
        ids = np.arange(len(x))
        principal = x[ids, :, span.argmax(axis=1)]
        a = x[ids, principal.argmin(axis=1)]
        b = x[ids, principal.argmax(axis=1)]
        for point in (a, b):
            point[:] = (point & 254) | (point[:, 3:4] & 1)
        d = b - a
        projection = np.einsum('ijk,ik->ij', x - a[:, None], d)
        denom = np.maximum(1, (d*d).sum(axis=1))[:, None]
        idx = np.clip((projection*15 + denom//2)//denom, 0, 15)
        flip = idx[:, 0] >= 8  # first index has no MSB
        a[flip], b[flip] = b[flip], a[flip]
        idx[flip] = 15 - idx[flip]
        words = out[start:start+len(x)]
        words[:, 0] = 0x40
        for j, point in enumerate((a, b)):
            for c in range(4):
                words[:, 0] |= (point[:, c].astype(np.uint64) >> 1) << (7+14*c+7*j)
            words[:, j] |= (point[:, 3].astype(np.uint64) & 1) << (63 if not j else 0)
        idx[:, 0] *= 2
        words[:, 1] |= (idx.astype(np.uint64) << SHIFTS).sum(axis=1)
    return out.view(np.uint8).reshape(rows, cols, 16)


def encode(image, fmt=99):
    """RGBA Pillow image -> STM BC7 sRGB (99) or linear (98)."""
    w, h = image.size
    if not 0 < min(w, h) <= max(w, h) <= LIMIT or fmt not in (98, 99) or image.mode != 'RGBA':
        raise ValueError('unsupported texture input')
    levels = max(w, h).bit_length()
    result = bytearray(HEADER.size + levels*MIP.size)
    HEADER.pack_into(result, 0, b'TEX\0', 28, w, h, 1, 1, levels*16, fmt, 0xffffffff,
                     bytes(8), 0, 0, 0)
    for i in range(levels):
        blocks = _mode6(image)
        payload = blocks.tobytes(order='C')
        MIP.pack_into(result, 40+i*16, len(result), blocks.shape[1]*16, len(payload))
        result.extend(payload)
        if i+1 < levels:
            wh = max(1, image.width//2), max(1, image.height//2)
            if fmt == 98:
                # In a packed map the fourth channel is data, not opacity.
                image = Image.merge('RGBA', [p.resize(wh, Image.Resampling.BOX) for p in image.split()])
            else:
                image = image.resize(wh, Image.Resampling.BOX)
    return bytes(result)


def _rgba(blocks, w, h):
    rows, cols = blocks.shape[:2]
    words = np.ascontiguousarray(blocks).view('<u8').reshape(-1, 2)
    rgb = np.empty((len(words), 16, 4), np.uint8)
    for start in range(0, len(words), 4096):
        lo, hi = words[start:start+4096].T
        index = (hi[:, None] >> SHIFTS) & 15
        index[:, 0] >>= 1
        t = WEIGHTS[index]
        for c in range(4):
            a = ((((lo >> (7+14*c)) & 127) << 1) | (lo >> 63)).astype(np.uint16)
            b = ((((lo >> (14+14*c)) & 127) << 1) | (hi & 1)).astype(np.uint16)
            rgb[start:start+len(lo), :, c] = ((64-t)*a[:, None] + t*b[:, None] + 32) >> 6
    return rgb.reshape(rows, cols, 4, 4, 4).transpose(0,2,1,3,4).reshape(4*rows, 4*cols, 4)[:h, :w]


def decode(blob, fmt, pixels=True):
    """Validate each linear mip and pitch, return mip0 RGBA or (width, height) only."""
    if len(blob) < 56:
        raise ValueError('truncated TEX header')
    head = HEADER.unpack_from(blob)
    w, h = head[2:4]
    levels = max(w, h).bit_length()
    if not 0 < min(w, h) <= max(w, h) <= LIMIT or fmt not in (98, 99) or head != (
            b'TEX\0', 28, w, h, 1, 1, levels*16, fmt, 0xffffffff, bytes(8), 0, 0, 0):
        raise ValueError('invalid TEX.28 header/format')
    end = 40 + levels*16
    if end > len(blob):
        raise ValueError('short mip table')
    result = (w, h)
    for i in range(levels):
        off, pitch, size = MIP.unpack_from(blob, 40+i*16)
        rows = (max(1,h>>i)+3)//4
        cols = (max(1,w>>i)+3)//4
        if off != end or pitch != cols*16 or size != rows*pitch or off+size > len(blob):
            raise ValueError(f'invalid STM linear mip record {i}')
        end = off + size
        blocks = np.frombuffer(blob, dtype=np.uint8, offset=off, count=size).reshape(rows,cols,16)
        if ((blocks[:,:,0] & 127) != 64).any():
            raise ValueError(f'bad BC7 mode in STM mip {i}')
        if pixels and i == 0:
            result = _rgba(blocks, w, h)
    if end != len(blob):
        raise ValueError('trailing TEX bytes')
    return result
