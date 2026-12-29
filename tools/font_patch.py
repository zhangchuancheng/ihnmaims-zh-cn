"""Generate native SAGA bitmap fonts and the corresponding single-byte text.

Build-time dependency: Pillow. The generated resources have no runtime dependencies.
"""

from functools import lru_cache
import math
import struct

from PIL import Image, ImageDraw, ImageFont


FONT_HEADER = 1286
SLOTS = tuple(range(0x80, 0xFF))
ENDING = "，。！？；：、」』）】"
OPENING = "「『（【"
# These printable characters occur zero times in the English release's story
# string tables. Use them only in the dedicated dialogue font. Keep '%' and
# nonprinting ASCII free. 0xe9 occurs in an untranslated English record.
STORY_SLOTS = tuple(b"#&*+/<>@\\^`{|}~") + tuple(c for c in SLOTS if c != 0xE9)


def split_caption(text, limit):
    """Prefer punctuation boundaries between the fixed number of fitting tokens."""
    if not text:
        return []
    count = math.ceil(len(text) / limit)

    @lru_cache(maxsize=None)
    def best(start, remaining):
        if remaining == 1:
            return (0, (text[start:],)) if len(text) - start <= limit else (float("inf"), ())
        answer = (float("inf"), ())
        minimum = max(start + 1, len(text) - (remaining - 1) * limit)
        maximum = min(start + limit, len(text) - remaining + 1)
        for end in range(minimum, maximum + 1):
            left, right = text[end - 1], text[end]
            cost = abs((end - start) - (len(text) / count)) / limit
            if left not in ENDING:
                cost += 4
            if right in ENDING or left in OPENING:
                cost += 30
            if left.isascii() and right.isascii() and left.isalpha() and right.isalpha():
                cost += 50
            subcost, rest = best(end, remaining - 1)
            if cost + subcost < answer[0]:
                answer = (cost + subcost, (text[start:end],) + rest)
        return answer

    return best(0, count)[1]


def encode_chunks(chunks, slots):
    phrases = list(dict.fromkeys(part for parts in chunks.values() for part in parts))
    if len(phrases) > len(slots):
        raise ValueError(f"{len(phrases)} tokens exceed {len(slots)} available SAGA glyphs")
    codes = dict(zip(phrases, slots))
    encoded = {
        text: b" ".join(bytes([codes[part]]) for part in parts)
        for text, parts in chunks.items()
    }
    return dict(zip(slots, phrases)), encoded


def make_dictionary(texts, max_chars):
    chunks = {text: split_caption(text, max_chars) for text in dict.fromkeys(texts)}
    return encode_chunks(chunks, SLOTS)


def story_parts(text, limit, weights):
    # Minimize the number of glyph slots first, then prefer punctuation and
    # similarly sized groups. A Chinese comma needs less space than a Hanzi.
    best = [(0, 0, ())] * (len(text) + 1)
    for start in range(len(text) - 1, -1, -1):
        choices = []
        width = 0
        for end in range(start + 1, len(text) + 1):
            width += weights[text[end - 1]]
            if width > limit:
                break
            n, penalty, rest = best[end]
            penalty += ((limit - width) / limit) ** 2
            if end < len(text):
                left, right = text[end - 1], text[end]
                penalty += 0 if left in ENDING else 0.85
                if right in ENDING or left in OPENING:
                    penalty += 10
                if left.isascii() and right.isascii() and left.isalpha() and right.isalpha():
                    penalty += 15
            choices.append((n + 1, penalty, (text[start:end],) + rest))
        best[start] = min(choices)
    return best[0][2]


def make_story_dictionary(texts, font):
    texts = list(dict.fromkeys(texts))
    weights = {c: story_letter(c, font, 18).width for text in texts for c in text}
    for limit in range(119, 251):
        chunks = {text: story_parts(text, limit, weights) for text in texts}
        if len(set(part for parts in chunks.values() for part in parts)) <= len(STORY_SLOTS):
            return encode_chunks(chunks, STORY_SLOTS)
    raise ValueError("The dialogue exceeds the native font dictionary")


def load_typeface(font_path, size, weight=520):
    font = ImageFont.truetype(str(font_path), size)
    try:
        axes = font.get_variation_axes()
    except OSError:
        return font
    values = [
        min(axis["maximum"], max(axis["minimum"], weight))
        if axis["name"] == b"Weight" else axis["default"]
        for axis in axes
    ]
    font.set_variation_by_axes(values)
    return font


def story_letter(char, font, height):
    mask = Image.new("L", (max(1, math.ceil(font.getlength(char))), height))
    top, bottom = font.getbbox("国鹏")[1::2]
    dy = (height - (bottom - top)) // 2 - top
    ImageDraw.Draw(mask).text((0, dy), char, 255, font=font)
    ink = mask.getbbox()
    if ink and char in ENDING + OPENING:
        # The outline of a Chinese comma occupies only a corner of its
        # full-width box. Keep the original outline and remove excess bearings.
        mask = mask.crop((max(0, ink[0] - 1), 0, min(mask.width, ink[2] + 1), height))
    return mask


def draw_phrase(phrase, font, height, max_width, compact):
    # Use the same baseline across phrases, including the ones ending in punctuation.
    if compact:
        letters = [story_letter(c, font, height) for c in phrase]
        width = sum(m.width for m in letters)
        mask = Image.new("L", (width, height))
        x = 0
        for letter in letters:
            mask.paste(letter, (x, 0))
            x += letter.width
    else:
        width = max(1, math.ceil(font.getlength(phrase)))
        mask = Image.new("L", (width, height))
        top, bottom = font.getbbox("国鹏")[1::2]
        dy = (height - (bottom - top)) // 2 - top
        ImageDraw.Draw(mask).text((0, dy), phrase, 255, font=font)
    if width > max_width:
        width = max_width
        mask = mask.resize((width, height), Image.Resampling.LANCZOS)
    threshold = 100 if compact else 80
    mask = mask.point(lambda gray: 255 if gray >= threshold else 0).convert("1")
    if not mask.getbbox() and phrase.strip():
        raise ValueError(f"Missing bitmap for {phrase!r}")
    return width, mask.tobytes()


def patch_font(original, phrases, font_path, point_size, min_height=0, compact=False, width_limits=None):
    old_height, default_width, old_stride = struct.unpack_from("<3H", original)
    if len(original) != FONT_HEADER + old_stride * old_height:
        raise ValueError("Unexpected SAGA font dimensions")
    height = max(old_height, min_height)
    offsets = list(struct.unpack_from("<256H", original, 6))
    widths = bytearray(original[518:774])
    bearings = bytearray(original[774:1030])
    tracking = bytearray(original[1030:1286])
    bitmap = original[FONT_HEADER:]
    padding = (height - old_height) // 2
    rows = [bytearray(old_stride) for _ in range(height)]
    for row in range(old_height):
        rows[row + padding][:] = bitmap[row * old_stride:(row + 1) * old_stride]

    font = load_typeface(font_path, point_size)
    for slot, phrase in phrases.items():
        # The original DOS renderer used by the Definitive Edition only draws
        # narrow resources reliably. ScummVM also accepts much wider glyphs.
        limit = width_limits.get(slot, 119) if width_limits else 119
        width, glyph = draw_phrase(phrase, font, height, limit, compact)
        byte_width = (width + 7) // 8
        offsets[slot] = len(rows[0])
        widths[slot] = tracking[slot] = width
        bearings[slot] = 0
        for row, data in enumerate(rows):
            data.extend(glyph[row * byte_width:(row + 1) * byte_width])

    return (struct.pack("<3H256H", height, default_width, len(rows[0]), *offsets)
            + widths + bearings + tracking + b"".join(rows))


def build_fonts(resource_dict, scripts, labels, font_path, line_limits=None, profiles=()):
    """Return (SCREAM.RES resource replacements, encoded scripts, encoded labels).

    resource_dict[id] is the original complete bitmap resource. Both text inputs
    are iterables of Unicode captions.
    """
    script_size = 14
    typeface = load_typeface(font_path, script_size)
    script_glyphs, encoded_scripts = make_story_dictionary(scripts, typeface)
    width_limits = {}
    for caption, limit in (line_limits or {}).items():
        slots = [code for code in encoded_scripts[caption] if code != ord(" ")]
        widths = [min(119, sum(story_letter(c, typeface, 18).width for c in script_glyphs[code])) for code in slots]
        space_width = resource_dict[8][1030 + ord(" ")]
        available = limit - (len(slots) - 1) * space_width
        if sum(widths) > available:
            for code, width in zip(slots, widths):
                fitting = max(1, int(width * available / sum(widths)))
                width_limits[code] = min(width_limits.get(code, 119), fitting)
    ui_glyphs, encoded_labels = make_dictionary(labels, 8)
    # The profile book remaps bytes above 127 in its centered text. Use the
    # same unmapped low glyph codes on the DOS and ScummVM renderers.
    profile_chunks = {text: split_caption(text, 8) for text in dict.fromkeys(profiles)}
    profile_glyphs, encoded_profiles = encode_chunks(profile_chunks, range(0x11, 0x20))
    ui_glyphs.update(profile_glyphs)
    script_glyphs.update(profile_glyphs)
    encoded_labels.update(encoded_profiles)
    fonts = {}
    for resource_id in range(2, 9):
        original = resource_dict[resource_id]
        if resource_id == 8:
            fonts[resource_id] = patch_font(original, script_glyphs, font_path, script_size,
                                            compact=True, width_limits=width_limits)
        else:
            height = struct.unpack_from("<H", original)[0]
            fonts[resource_id] = patch_font(original, ui_glyphs, font_path,
                                            min(15, max(12, height - 1)), min_height=12)
    return fonts, encoded_scripts, encoded_labels
