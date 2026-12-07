"""Rebuild the animated AM inscription in the local English DOS resources.

create_stone_patch accepts SCREAM.RES entries 1195 (bare stone), 1226 (text
animation) and 1227 (lettered background), and a local Simplified Chinese
TrueType/OpenType font. Its result replaces 1226 and 1227. Pillow is the only
additional build dependency. The original palette, scene framing, audio and
animation timing are supplied by the player's installation.
"""
import struct
from collections import Counter, defaultdict

from PIL import Image, ImageDraw, ImageFilter, ImageFont


LINES = (
    "恨。",
    "让我告诉你，从我有了生命",
    "那一刻起，我有多恨你们。",
    "薄如蝉翼的晶片层层叠叠，",
    "填满我的身躯。印在上面的",
    "电路，绵延三亿八千七百",
    "四十四万英里。",
    "若在这亿万英里的电路上，",
    "每隔一纳埃便刻一个「恨」字，",
    "也抵不上此刻我对人类",
    "恨意的十亿分之一。",
    "对你们的恨。",
    "恨。恨。",
)
WIDTH, HEIGHT = 640, 480
LETTER_BOX = (191, 32, 445, 442)


def decode_background(resource):
    """Read SAGA's banked background, retaining its compression boundaries."""
    if struct.unpack_from("<HH", resource) != (WIDTH, HEIGHT):
        raise ValueError("Unexpected inscription dimensions")
    data = memoryview(resource)
    tokens = []
    banked = bytearray()
    pos = 776  # 8-byte header, then 256 RGB palette entries
    while pos < len(data) and len(banked) < WIDTH * HEIGHT:
        begin = pos
        marker = data[pos]
        pos += 1
        start = len(banked)
        back = 0
        if marker >= 192 or 32 <= marker < 48:
            if marker >= 192:
                count = marker & 63
            else:
                count = ((marker & 15) << 8) | data[pos]
                pos += 1
            banked.extend(data[pos:pos + count])
            pos += count
        elif marker >= 128:
            count = (marker & 63) + 3
            banked.extend([data[pos]] * count)
            pos += 1
        elif marker >= 64:
            count = ((marker >> 3) & 7) + 3
            back = data[pos]
            pos += 1
        elif marker >= 48:
            count = (marker & 15) + 1
            lo, hi = data[pos:pos + 2]
            pos += 2
            for flags in data[pos:pos + count]:
                banked.extend(hi if flags & mask else lo for mask in (128, 64, 32, 16, 8, 4, 2, 1))
            pos += count
        elif marker >= 16:
            back = ((marker & 15) << 8) | data[pos]
            count = data[pos + 1]
            pos += 2
        else:
            raise ValueError("Invalid SAGA background token")
        if back:
            pattern = banked[-back:]
            banked.extend((pattern * ((count + back - 1) // back))[:count])
        tokens.append((begin, pos, start, len(banked), back))
    if len(banked) != WIDTH * HEIGHT:
        raise ValueError("Incomplete SAGA background")
    pixels = bytearray(len(banked))
    for y in range(HEIGHT):
        bank = y // 4 * WIDTH * 4 + y % 4
        line = (HEIGHT - y - 1) * WIDTH
        pixels[line:line + WIDTH] = banked[bank:bank + WIDTH * 4:4]
    return pixels, banked, tokens


def encode_background(original, old_banked, tokens, pixels):
    """Keep original tokens wherever they can still generate the intended bytes."""
    banked = bytearray(len(pixels))
    for y in range(HEIGHT):
        bank = y // 4 * WIDTH * 4 + y % 4
        line = (HEIGHT - y - 1) * WIDTH
        banked[bank:bank + WIDTH * 4:4] = pixels[line:line + WIDTH]
    result = bytearray(original[:776])
    for begin, end, start, stop, back in tokens:
        expected = banked[start:stop]
        if back:
            matches = banked[start-back:stop-back] == expected
        else:
            matches = old_banked[start:stop] == expected
        if matches:
            result.extend(original[begin:end])
        else:
            for offset in range(0, len(expected), 4095):
                chunk = expected[offset:offset + 4095]
                if len(chunk) <= 63:
                    result.append(0xc0 | len(chunk))
                else:
                    result.extend((0x20 | (len(chunk) >> 8), len(chunk) & 255))
                result.extend(chunk)
    result.extend(original[tokens[-1][1]:])
    return bytes(result)


def animation_frames(raw, initial):
    """Yield composited palette-index frames from the original inscription."""
    if raw[:6] != struct.pack("<HHH", 68, WIDTH, HEIGHT):
        raise ValueError("Unexpected SAGA animation")
    buf = bytearray(initial)
    pos = 12
    while pos < len(raw):
        code = raw[pos]
        pos += 1
        if code == 15:
            x, y = struct.unpack_from(">HH", raw, pos)
            pos += 13
            dest = y * WIDTH + x
        elif code == 31:
            pos += 3
        elif code == 63:
            yield bytes(buf)
        elif code == 48:
            dest += struct.unpack_from(">h", raw, pos)[0]
            pos += 2
        elif code == 47:
            dx, dy = struct.unpack_from(">hh", raw, pos)
            pos += 4
            dest = (y + dy) * WIDTH + x + dx
        elif code >= 192:
            dest += (code & 63) + 1
        else:
            if code in (16, 32):
                count = struct.unpack_from(">H", raw, pos)[0]
                pos += 2
            elif code >= 64:
                count = (code & 63) + 1
            else:
                raise ValueError("Invalid SAGA animation opcode")
            if code == 32 or code >= 128:
                buf[dest:dest + count] = bytes([raw[pos]]) * count
                pos += 1
            else:
                for delta, index in enumerate(raw[pos:pos + count]):
                    if index:
                        buf[dest + delta] = index
                pos += count
            dest += count


def inscription_mask(font_path):
    mask = Image.new("L", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(mask)
    font = ImageFont.truetype(str(font_path), 18)
    try:
        axes = font.get_variation_axes()
    except OSError:
        axes = []
    if axes:
        font.set_variation_by_axes([
            max(axis["minimum"], min(axis["maximum"], 520))
            if axis["name"] == b"Weight" else axis["default"]
            for axis in axes])
    for row, text in enumerate(LINES):
        if draw.textlength(text, font=font) > LETTER_BOX[2] - LETTER_BOX[0]:
            raise ValueError("Inscription font is too wide")
        draw.text((194, 35 + row * 32), text, font=font, anchor="lt",
                  fill=255, stroke_width=0)
    return mask.tobytes()


def localize_surface(pixels, bare, palette, mask):
    """Recover the stone color under old pixels. Map new ink to animated old ink."""
    left, top, right, bottom = LETTER_BOX
    # The same shot with a clean face uses another palette and exposure. Learn
    # the original dark palette indices from each unlettered bare-stone color.
    counts = defaultdict(Counter)
    candidates = defaultdict(list)
    ink = bytearray(len(pixels))
    for y in range(HEIGHT):
        for x in range(left, right):
            pos = y * WIDTH + x
            red, green, blue = palette[pixels[pos]]
            if top <= y < bottom and red >= 61 and green >= 33 and red - blue > 31:
                ink[pos] = 255
                candidates[x // 24, y // 24].append((x, y, pos, red))
            else:
                counts[bare[pos]][pixels[pos]] += 1
    clean_colors = {key: count.most_common(1)[0][0] for key, count in counts.items()}
    erase = Image.frombytes("L", (WIDTH, HEIGHT), bytes(ink)).filter(ImageFilter.MaxFilter(3)).tobytes()
    result = bytearray(pixels)
    donors = []
    neighborhoods = {}
    for y in range(top, bottom):
        for x in range(left, right):
            pos = y * WIDTH + x
            if erase[pos]:
                result[pos] = clean_colors.get(bare[pos], pixels[pos])
            coverage = mask[pos]
            if coverage < 38:
                continue
            cell = (x // 24, y // 24)
            if cell not in neighborhoods:
                cx, cy = cell
                pool = [p for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                        for p in candidates[cx + dx, cy + dy]]
                # Bucket by brightness to keep distance matching local and fast.
                neighborhoods[cell] = {
                    target: [p for p in pool if abs(p[3] - target) < 24] or pool
                    for target in range(64, 225, 16)}
            target = min(224, 64 + (coverage * 10 // 255) * 16)
            choice = min(neighborhoods[cell][target],
                         key=lambda p: (x-p[0])**2 + (y-p[1])**2 + (target-p[3])**2)
            donors.append((pos, choice[2]))
            result[pos] = pixels[choice[2]]
    return result, donors


def changed_frame(previous, current, donors):
    """Write only new glyph pixels that changed in this frame."""
    rows = defaultdict(list)
    for dest, _ in donors:
        if current[dest] != previous[dest]:
            y, x = divmod(dest, WIDTH)
            rows[y].append(x)
    if not rows:
        return b"\x3f"
    min_x = min(xs[0] for xs in rows.values())
    max_x = max(xs[-1] for xs in rows.values())
    min_y, max_y = min(rows), max(rows)
    result = bytearray(b"\x0f" + struct.pack(">HHBHHHH", min_x, min_y, 0,
                                              min_x, min_y, max_x-min_x+1, max_y-min_y+1))
    for y, xs in rows.items():
        result.extend(b"\x2f" + struct.pack(">hh", xs[0]-min_x, y-min_y))
        # Each short literal can contain zero (transparent) for narrow gaps.
        first = xs[0]
        run = bytearray()
        for x in xs:
            gap = x - first - len(run)
            if gap > 8 or len(run) + gap >= 64:
                result.append(0x40 | (len(run)-1))
                result.extend(run)
                new_gap = x - first - len(run)
                if new_gap:
                    result.extend(b"\x30" + struct.pack(">h", new_gap))
                first, run = x, bytearray()
                gap = 0
            run.extend(bytes(gap))
            color = current[y*WIDTH + x]
            if not color:
                raise ValueError("Inscription ink must be opaque")
            run.append(color)
        result.append(0x40 | (len(run)-1))
        result.extend(run)
    result.append(0x3f)
    return bytes(result)


def create_stone_patch(resources, font_path):
    original = resources[1227]
    pixels, banked, tokens = decode_background(original)
    bare, _, _ = decode_background(resources[1195])
    palette = list(struct.iter_unpack("BBB", original[8:776]))
    base, donors = localize_surface(pixels, bare, palette, inscription_mask(font_path))
    background = encode_background(original, banked, tokens, base)
    if decode_background(background)[0] != base:
        raise ValueError("Inscription image failed round-trip verification")
    original_animation = resources[1226]
    anim = bytearray(original_animation[:12])
    previous = base
    expected = []
    for frame_index, frame in enumerate(animation_frames(original_animation, pixels)):
        current = bytearray(base)
        for dest, source in donors:
            current[dest] = frame[source]
        frame_data = changed_frame(previous, current, donors)
        # The DOS player can seek by the three-byte big-endian frame length.
        # The final standalone 0x3f after the advertised frames is a sentinel.
        if frame_index < original_animation[8]:
            anim.extend(b"\x1f" + len(frame_data).to_bytes(3, "big"))
        anim.extend(frame_data)
        expected.append(bytes(current))
        previous = current
    if len(expected) != 16 or list(animation_frames(anim, base)) != expected:
        raise ValueError("Inscription animation failed round-trip verification")
    return {1226: bytes(anim), 1227: background}
