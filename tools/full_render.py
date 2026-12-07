"""Build short, optically readable text references for the original DOS renderer.

The game chooses timing, position and colour. The Windows companion reads the
references in the rendered game window and lays out the full Chinese text.
"""
import struct
from pathlib import Path

from font_patch import FONT_HEADER, build_fonts


HEADER = 0x11
FIRST_DIGIT = 0x12
MAGIC = (1, 0, 1, 1, 0, 0, 1, 0)


def checksum(value):
    """CRC-6 of the 15-bit text ID."""
    reg = 0x35
    for shift in reversed(range(15)):
        top = (reg >> 5) ^ (value >> shift)
        reg = (reg << 1) & 63
        if top & 1:
            reg ^= 0x27
    return reg


def marker(value):
    if not 1 <= value < 32768:
        raise ValueError("Text reference exceeds 15 bits")
    word = (value << 6) | checksum(value)
    return bytes([HEADER] + [FIRST_DIGIT + ((word >> shift) & 7) for shift in range(18, -1, -3)])


def add_reference_font(raw):
    old_height, char_width, stride = struct.unpack_from('<3H', raw)
    height = max(old_height, 11)
    rows = [bytearray(stride) for _ in range(height)]
    pad = (height - old_height) // 2
    for y in range(old_height):
        rows[pad + y][:] = raw[FONT_HEADER + stride*y:FONT_HEADER + stride*(y+1)]
    offsets = list(struct.unpack_from('<256H', raw, 6))
    widths, bearings, advances = (bytearray(raw[i:i+256]) for i in (518, 774, 1030))
    symbols = {HEADER: MAGIC}
    for digit in range(8):
        symbols[FIRST_DIGIT+digit] = tuple((digit >> shift) & 1 for shift in (2, 1, 0))
    top = (height - 11) // 2
    for slot, bits in symbols.items():
        dots = [v for v in bits for _ in range(2)]
        width = len(dots)
        nbytes = (width + 7) // 8
        offsets[slot] = len(rows[0])
        widths[slot] = advances[slot] = width
        bearings[slot] = 0
        for y, row in enumerate(rows):
            dy = y - top
            value = 0
            for x, bit in enumerate(dots):
                on = dy in (0, 1, 9, 10) or (2 <= dy <= 4 and bit) or (6 <= dy <= 8 and not bit)
                if on:
                    value |= 1 << (nbytes*8-1-x)
            row.extend(value.to_bytes(nbytes, 'big'))
    return (struct.pack('<3H256H', height, char_width, len(rows[0]), *offsets)
            + widths + bearings + advances + b''.join(rows))


def build_full_fonts(resources, scripts, labels=(), profiles=(), font_path=None, native_labels=()):
    """Return (font resources, story encoding, UI encoding, catalog).

    Catalog rows are (id, category, Chinese), suitable for write_catalog().
    Optionally render a small set of short fixed UI labels directly in game.
    """
    scripts, labels, profiles = map(list, (scripts, labels, profiles))
    native_labels = list(dict.fromkeys(native_labels))
    if native_labels:
        if not font_path:
            raise ValueError('A typeface is required for native UI labels')
        resources, _, native_bytes = build_fonts(resources, [], native_labels, font_path)
    else:
        native_bytes = {}
    fonts = {i: add_reference_font(raw) for i, raw in resources.items()}
    catalog = []
    speech = {}
    ui = dict(native_bytes)
    for kind, values, target in [('S', scripts, speech), ('L', labels, ui), ('P', profiles, ui)]:
        for text in values:
            if not text or text in target:
                continue
            idx = len(catalog) + 1
            target[text] = marker(idx)
            catalog.append((idx, kind, text))
    return fonts, speech, ui, catalog


def write_catalog(path, catalog):
    with Path(path).open('w', encoding='utf-8', newline='\n') as dest:
        for idx, kind, text in catalog:
            dest.write(str(idx) + '\t' + kind + '\t' + ' '.join(text.splitlines()).replace('\t', ' ') + '\n')
