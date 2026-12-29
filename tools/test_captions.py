"""Offline regression checks. Run python tools/test_captions.py on Windows."""
import os
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from PIL import Image

from full_game import ROOT, profile_rows
from full_render import FIRST_DIGIT, MAGIC, marker


def draw_marker(image, index, x, y, color):
    bits = list(MAGIC)
    for byte in marker(index)[1:]:
        bits.extend(((byte - FIRST_DIGIT) >> shift) & 1 for shift in (2, 1, 0))
    for i, bit in enumerate(bits):
        for dy in (0, 1, 9, 10, *(range(2, 5) if bit else range(6, 9))):
            for dx in (0, 1):
                image.putpixel((x + i * 2 + dx, y + dy), color)


class Captions(unittest.TestCase):
    def test_profile_continuations(self):
        for key, page, first_dialogue in (("1", 22, 41), ("3", 48, 51),
                                          ("5", 25, 42), ("13", 33, 50)):
            table = {str(first_dialogue): "speech", str(page): "continued"}
            self.assertEqual(profile_rows(key, table), [str(page)])

    @unittest.skipUnless(os.name == "nt", "requires the packaged Windows player")
    def test_fractional_scaling(self):
        player = ROOT / "full-release/definitive/player"
        catalog = player / "Chinese.tsv"
        height = (12, 20, 12, 12, 12, 15, 18)
        colors = ((237, 211, 187), (244, 83, 57), (89, 247, 94))
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            source = Path(folder) / "source.png"
            overlay = Path(folder) / "overlay.png"
            # Mixed fonts, including close rows where a shifted read once
            # generated a second caption at the same position.
            for start in (1, 241):
                frame = Image.new("RGB", (640, 480), (39, 31, 26))
                positions = {}
                for n in range(240):
                    idx = start + n
                    x = 9 + (n % 10) * 63
                    y = 5 + (n // 10) * 19 + (height[n % 7] - 11) // 2
                    positions[idx] = (x, y)
                    draw_marker(frame, idx, x, y, colors[idx % 3])
                for w, h in ((960, 540), (1280, 720)):
                    picture = Image.new("RGB", (w, h))
                    scaled = h * 4 // 3
                    picture.paste(frame.resize((scaled, h), Image.Resampling.NEAREST),
                                  ((w - scaled) // 2, 0))
                    picture.save(source)
                    subprocess.run([player / "ChinesePlayer.exe", "--preview", catalog,
                                    source, overlay], check=True, timeout=20)
                    rows = overlay.with_suffix(".png.txt").read_text(encoding="utf8").splitlines()
                    found = Counter()
                    for row in rows:
                        key, xy, _ = row.split(" ", 2)
                        found[int(key)] += 1
                        x, y = map(int, xy.split(","))
                        tx, ty = positions[int(key)]
                        self.assertLessEqual(abs(x - tx), 1, row)
                        self.assertLessEqual(abs(y - ty), 1, row)
                    self.assertEqual(found, Counter(positions.keys()))


if __name__ == "__main__":
    unittest.main()
