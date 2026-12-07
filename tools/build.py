"""Build the opening sample from a matching local Steam copy."""
import argparse
import base64
import hashlib
import json
import struct
from pathlib import Path

from font_patch import build_fonts
from stone import create_stone_patch


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = {
    "SCREAM": "0a2f59a8fdea8c9685cb5a3665dd9b5754dd8a1020c4de8ac2747caad43bf276",
    "SCRIPTS": "a4a1f9812025c56a73402213ca0c01a21d67c3875beaa8a1211b537dd6cf985b",
}
PAIR = struct.Struct("<II")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ranges(data):
    directory, count = PAIR.unpack_from(data, len(data) - 8)
    if directory + 8 * count + 8 != len(data):
        raise ValueError("Invalid resource directory")
    return [PAIR.unpack_from(data, directory + 8 * i) for i in range(count)]


def change_strings(resource, replacements, even):
    """Replace only strings selected by id, preserving untouched records and end markers."""
    count = struct.unpack_from("<H", resource)[0] // 2
    offsets = struct.unpack_from(f"<{count}H", resource)
    result = bytearray(2 * count)
    for i, start in enumerate(offsets):
        end = offsets[i + 1] if i + 1 < count else len(resource)
        struct.pack_into("<H", result, 2 * i, len(result))
        if i in replacements:
            value = replacements[i]
            if not value or 0 in value:
                raise ValueError(f"Invalid encoded text at {i}")
            result.extend(value + b"\0")
            if even and len(result) % 2:
                result.append(0)
        else:
            result.extend(resource[start:end])
    if len(result) > 65535 or not all(int(k) < count for k in replacements):
        raise ValueError("Invalid string table")
    return bytes(result)


class Delta:
    """Record slices of the owned original plus literal bytes containing changes."""
    def __init__(self):
        self.operations = []

    def copy(self, offset, size):
        if size == 0:
            return
        if self.operations:
            last = self.operations[-1]
            if isinstance(last, list) and last[0] + last[1] == offset:
                last[1] += size
                return
        self.operations.append([offset, size])

    def literal(self, data):
        if data:
            self.operations.append(base64.b64encode(data).decode("ascii"))

    def diff(self, start, old, new):
        if old == new:
            self.copy(start, len(old))
            return
        block = 16
        anchors = {}
        for pos in range(0, len(old) - block + 1, 4):
            key = old[pos:pos + block]
            anchors.setdefault(key, pos)
        pos = literal = 0
        while pos + block <= len(new):
            match = anchors.get(new[pos:pos + block])
            if match is None:
                pos += 1
                continue
            self.literal(new[literal:pos])
            size = block
            while (match + size < len(old) and pos + size < len(new)
                   and old[match + size] == new[pos + size]):
                size += 1
            self.copy(start + match, size)
            pos += size
            literal = pos
        self.literal(new[literal:])


def emit(original, changed, filename, output, reference):
    directory = bytearray()
    result = bytearray()
    delta = Delta()
    for i, (start, length) in enumerate(ranges(original)):
        if start != len(result) and i == 0:
            raise ValueError("Unexpected resource header")
        old = original[start:start + length]
        new = changed.get(i, old)
        directory.extend(PAIR.pack(len(result), len(new)))
        result.extend(new)
        if i in changed:
            delta.diff(start, old, new)
        else:
            delta.copy(start, length)
    directory.extend(PAIR.pack(len(result), len(directory) // 8))
    result.extend(directory)
    tab = PAIR.unpack_from(original, len(original) - 8)[0]
    delta.diff(tab, original[tab:], bytes(directory))
    full = reference / filename
    full.write_bytes(result)
    data = {"file": filename, "original": sha(original), "patched": sha(result),
            "length": len(result), "operations": delta.operations}
    (output / (filename + ".json")).write_text(json.dumps(data, separators=(",", ":")), encoding="ascii")
    print(filename, data["patched"], len(delta.operations), "operations")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("game", type=Path)
    parser.add_argument("font", type=Path)
    parser.add_argument("reference", type=Path, help="private output directory for patched local resources")
    args = parser.parse_args()
    game = args.game / "IHNMAIMS_Data/StreamingAssets/disk_EN/scream"
    if game.resolve() == args.reference.resolve():
        raise ValueError("Choose a separate output directory")
    original = {}
    for name, expected in ORIGINAL.items():
        original[name] = (game / (name + ".RES")).read_bytes()
        if sha(original[name]) != expected:
            raise ValueError("Unsupported original " + name)
    data = json.loads((ROOT / "translations.json").read_text(encoding="utf-8"))
    all_text = lambda group: [s for table in data[group].values() for s in table.values()]
    ids = ranges(original["SCREAM"])
    fonts = {i: original["SCREAM"][ids[i][0]:sum(ids[i])] for i in range(2, 9)}
    changed_fonts, speech, labels = build_fonts(fonts, all_text("scripts"),
                                               all_text("labels"), args.font,
                                               line_limits={data["scripts"]["1"]["632"]: 540},
                                               profiles=all_text("profiles"))
    stone = {i: original["SCREAM"][ids[i][0]:sum(ids[i])] for i in (1195, 1226, 1227)}
    artwork = create_stone_patch(stone, args.font)
    out = ROOT / "patch"
    out.mkdir(exist_ok=True)
    args.reference.mkdir(parents=True, exist_ok=True)
    # Profiles live in SCRIPTS but the placard draws them with the UI font.
    for name, groups in [("SCREAM", [("labels", labels)]),
                         ("SCRIPTS", [("scripts", speech), ("profiles", labels)])]:
        changed = {**changed_fonts, **artwork} if name == "SCREAM" else {}
        tables = {}
        for group, encoding in groups:
            for key, strings in data[group].items():
                entries = tables.setdefault(int(key), {})
                for index, value in strings.items():
                    index = int(index)
                    if index in entries:
                        raise ValueError(f"Duplicate string {name}/{key}/{index}")
                    entries[index] = encoding[value]
        for idx, entries in tables.items():
            start, size = ranges(original[name])[idx]
            changed[idx] = change_strings(original[name][start:start + size], entries, name == "SCREAM")
        emit(original[name], changed, name + ".RES", out, args.reference)


if __name__ == "__main__":
    main()
