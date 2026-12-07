"""Assemble the complete local translation from the owned English data."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from build import ORIGINAL, ROOT, emit, ranges, sha
from full_render import build_full_fonts, write_catalog
from stone import create_stone_patch


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def entries(data, index):
    start, length = ranges(data)[index]
    return data[start:start + length]


def records(raw):
    table_len = int.from_bytes(raw[:2], "little")
    if not 2 <= table_len <= len(raw) or table_len % 2:
        raise ValueError("Invalid string table")
    offsets = []
    bank = 0
    for p, in struct.iter_unpack("<H", raw[:table_len]):
        if offsets and p + bank < offsets[-1]:
            bank += 65536
        offsets.append(p + bank)
    if offsets[-1] > len(raw):
        raise ValueError("String pointer outside resource")
    return [raw[a:b] for a, b in zip(offsets, offsets[1:] + [len(raw)])]


def pack_table(old, translations, encode, aligned):
    old_rows = records(old)
    out = bytearray(2 * len(old_rows))
    for i, row in enumerate(old_rows):
        struct.pack_into("<H", out, 2 * i, len(out) & 65535)
        if str(i) in translations:
            value = encode(translations[str(i)])
            if not row.partition(b"\0")[0] or not value or b"\0" in value:
                raise ValueError(f"Invalid translation at {i}")
            out.extend(value + b"\0")
            if aligned and len(out) % 2:
                out.append(0)
        else:
            out.extend(row)
    if len(out) > 65535:
        raise ValueError(f"Translated resource requires {len(out)} bytes, exceeding DOS offsets")
    return bytes(out)


def merge_data(base, original):
    result = read_json(base)
    opening = read_json(ROOT / "translations.json")
    for p in sorted((ROOT / "full").glob("*-overrides.json")):
        for group, values in read_json(p).items():
            result["scripts"][group].update(values)
    for section, dest in [("scripts", "scripts"), ("profiles", "scripts"), ("labels", "labels")]:
        for k, v in opening[section].items():
            result[dest][k].update(v)
    expected_scripts = {str(x) for x in range(1, 16, 2)}
    if set(result["scripts"]) != expected_scripts or len(result["labels"]) != 92:
        raise ValueError("Incomplete set of translation tables")
    stats = {}
    for section, name in [("scripts", "SCRIPTS"), ("labels", "SCREAM")]:
        total = 0
        for k, values in result[section].items():
            raw = records(entries(original[name], int(k)))
            for i, row in enumerate(raw):
                if not row.partition(b"\0")[0].strip():
                    values.pop(str(i), None)
            expected = {str(i) for i, row in enumerate(raw) if row.partition(b"\0")[0].strip()}
            if expected != set(values):
                raise ValueError(f"Missing or surplus {section}/{k} indices: {expected ^ set(values)}")
            for idx, txt in list(values.items()):
                src = raw[int(idx)].partition(b"\0")[0]
                if not src.strip():
                    values[idx] = src.decode("ascii")
                elif not isinstance(txt, str) or not txt.strip():
                    raise ValueError(f"Empty translation in {k}/{idx}")
            total += len(values)
        stats[section] = total
    if stats != {"scripts": 4570, "labels": 524}:
        raise ValueError(stats)
    return result, stats


def big5_slots():
    low = tuple(range(0x40, 0x7f))
    both = low + tuple(range(0xa1, 0xff))
    for heads, tails in [(range(0xa4, 0xc6), both), ([0xc6], low),
                         (range(0xc9, 0xfa), both), (range(0xa1, 0xa3), both),
                         ([0xa3], low + tuple(range(0xa1, 0xc0)))]:
        for h in heads:
            for t in tails:
                yield bytes([h, t])


def bit_glyph(font, ch, width):
    # The original renderer takes fifteen 1-bit rows, most-significant bit first.
    mask = Image.new("L", (width, 15))
    if ch.strip():
        left, top, right, bottom = font.getbbox(ch)
        x = (width - (right - left)) // 2 - left
        y = -3
        ImageDraw.Draw(mask).text((x, y), ch, font=font, fill=255)
    return mask.point(lambda v: 255 if v >= 92 else 0).convert("1").tobytes()


def make_chinese_font(translations, font_path):
    chars = sorted({ch for s in translations for ch in s if ord(ch) > 127})
    slots = list(big5_slots())
    if len(chars) > len(slots):
        raise ValueError("Too many glyphs")
    font = ImageFont.truetype(str(font_path), 15)
    charmap = dict(zip(chars, slots))
    result = bytearray(1286 + len(slots) * 30)
    for i, ch in enumerate(chars):
        start = 1286 + i * 30
        result[start:start+30] = bit_glyph(font, ch, 16)
    latin = ImageFont.truetype(str(font_path), 13)
    for n in range(256):
        result.extend(bit_glyph(latin, chr(n) if 32 <= n < 127 else " ", 8))

    def encode(txt):
        return b"".join(bytes([ord(c)]) if ord(c) < 128 else charmap[c] for c in txt)
    return bytes(result), encode


def classic_catalog(original, patched, engine):
    # Adapt the four fields of the bundled GPL ScummVM 2.9.1 Chinese-CD
    # detection record to this fan translation. The original stays on disk.
    official_hash = "c1007d95a2bea317d11faafe795a297d6864fba41cfc91de73416ddec19c9629"
    if sha(original) != official_hash:
        raise ValueError("Unsupported bundled ScummVM build")
    target = bytearray(original)
    edits = []
    descriptions = [
        ("SCREAM", b"4de402af490920e4e5fbb4307d734aec", 78792732, 0x4753058),
        ("SCRIPTS", b"aac64f4359183a8bed48800be259dcb2", 428943, 0x4753098),
    ]
    for name, old_id, old_len, size_pos in descriptions:
        data = (patched / (name + ".RES")).read_bytes()
        pos = original.index(old_id)
        if original.count(old_id) != 1 or struct.unpack_from("<I", original, size_pos)[0] != old_len:
            raise ValueError("Unsupported ScummVM detection table")
        for off, before, after in [(pos, old_id, hashlib.md5(data[:5000]).hexdigest().encode()),
                                   (size_pos, struct.pack("<I", old_len), struct.pack("<I", len(data)))]:
            edits.append({"offset": off, "before": before.hex(), "after": after.hex()})
            target[off:off+len(after)] = after
    manifest = {"original": official_hash, "patched": sha(target), "edits": edits}
    engine.write_bytes(target)
    return manifest


def build(args, data, orig, stats):
    args.out.mkdir(parents=True, exist_ok=True)
    args.reference.mkdir(parents=True, exist_ok=True)
    speech = [s for table in data["scripts"].values() for s in table.values()]
    labels = [s for table in data["labels"].values() for s in table.values()]
    def sc(i):
        return entries(orig["SCREAM"], i)
    art = create_stone_patch({i: sc(i) for i in [1195, 1226, 1227]}, args.font)
    if args.mode == "classic":
        font, encode = make_chinese_font(speech + labels, args.font)
        graphics = {2: font, **art}
        speech_code = label_code = encode
    else:
        opening = read_json(ROOT / "translations.json")
        native_labels = list(data["labels"]["21"].values()) + [
            v for t in opening["labels"].values() for v in t.values()]
        headings = (b"CULTURAL REFERENCE.", b"GLOSSARY ENTRY.", b"HISTORICAL DATA.",
                    b"PSYCHOLOGICAL FRAMEWORK.", b"PSYCHOLOGICAL BASIS.", b"SCIENTIFIC BASIS.")
        profile_ids = {}
        for key, table in data["scripts"].items():
            source = records(entries(orig["SCRIPTS"], int(key)))
            profile_ids[key] = {i for i in table if source[int(i)].startswith(headings)}
        profiles = [data["scripts"][k][i] for k, indices in profile_ids.items() for i in indices]
        fonts, spoken, ui, catalog = build_full_fonts({i: sc(i) for i in range(2,9)},
            speech, labels, profiles, args.font, native_labels=native_labels)
        graphics = {**art, **fonts}
        speech_code, label_code = spoken.__getitem__, ui.__getitem__
        write_catalog(args.out / "Chinese.tsv", catalog)
    for name, section, encoder in [("SCREAM", "labels", label_code), ("SCRIPTS","scripts",speech_code)]:
        mods = dict(graphics) if name == "SCREAM" else {}
        for k, table in data[section].items():
            idx = int(k)
            local_encode = encoder
            if args.mode == "definitive" and name == "SCRIPTS":
                intended = {table[i] for i in profile_ids[k]}
                local_encode = lambda txt: ui[txt] if txt in intended else spoken[txt]
            mods[idx] = pack_table(entries(orig[name], idx), table, local_encode, name == "SCREAM")
        emit(orig[name], mods, name + ".RES", args.out, args.reference)
    if args.mode == "classic":
        manifest = classic_catalog((args.game / "Classic/ScummVM/scummvm.exe").read_bytes(),
                                   args.reference, args.reference / "scummvm-zh.exe")
        (args.out / "engine.json").write_text(json.dumps(manifest), encoding="ascii")
    print(stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("game", type=Path)
    p.add_argument("base", type=Path)
    p.add_argument("font", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("reference", type=Path)
    p.add_argument("--mode", choices=["classic","definitive"], default="classic")
    args = p.parse_args()
    orig = {k: (args.game / "Classic" / (k + ".RES")).read_bytes() for k in ORIGINAL}
    if any(sha(b) != ORIGINAL[k] for k,b in orig.items()):
        raise ValueError("Unsupported original files")
    data, stats = merge_data(args.base, orig)
    build(args, data, orig, stats)
