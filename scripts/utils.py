import re
import struct
import sys
import unicodedata
import math
import zlib

import cProfile
import pstats

import codec

import urllib.request
import urllib.parse

PROFILER = cProfile.Profile()

def myth_random(seed):
    RANDOM_A = 1664525
    RANDOM_C = 1013904223
    random_seed = (RANDOM_A * seed + RANDOM_C) & 0xFFFFFFFF
    return (random_seed >> 16) & 0xFFFF, random_seed

def all_on(val):
    return all(f == b'' for f in val.split(b'\xff'))

def all_off(val):
    return all(f == b'' for f in val.split(b'\x00'))

def all_printable(val):
    return all(32 <= b <= 126 for b in val)

def print_bytes(byte_sequence, group_size):
    group_i = 0
    for i, b in enumerate(byte_sequence):
        if i % group_size == 0:
            group_i += 1
        print(f'\x1b[3{(group_i % 6 + 1)}m{b}\x1b[0m', end=' ')
    print('---')

def val_repr(val, nt=None):
    if type(val) is bytes and all_off(val):
        return f'[00 x {len(val)}]'
    elif type(val) is bytes and all_on(val):
        return f'[FF x {len(val)}]'
    elif type(val) is bytes and all_printable(val):
        return val
    elif type(val) is bytes:
        return f'0x{val.hex()}'
    elif type(val) is float:
        return f'{val:.03f}'
    elif type(val) is list:
        return ''.join([f'\n{val_repr(item)}' for item in val])
    elif isinstance(val, codec._ListCodec):
        return ' '.join([val_repr(item) for item in val.items])
    elif isinstance(val, codec.Color):
        flags = ''
        if val.flags:
            flags = f' ({val.flags})'
        return f'{ansi_rgb(" ", val.r, val.g, val.b)} {codec.color_hex(val)}{flags}'
    elif nt and isinstance(val, codec._Delta):
        upper = val.upper_bound(nt)
        if upper:
            return f'{repr(val)} {val.lower_bound_str(nt)} -> {val.upper_bound_str(nt)}'
        else:
            return repr(val)
    else:
        return repr(val)

def iter_unpack(start, count, fmt, data):
    end = start + (count * struct.calcsize(fmt))
    yield from struct.iter_unpack(fmt, data[start:end])

def cap_title(string):
    return ' '.join([w.title() for w in string.split('_')])

def hue_to_rgb(h):
    return tuple(
        round(255 * max(0, min(1, abs(((h / 60 + k) % 6) - 3) - 1)))
        for k in (0, 4, 2)
    )

def ansi_rgb(text, r, g, b):
    return f'\x1b[48;2;{int(r)};{int(g)};{int(b)}m{text}\x1b[0m'

def ansi_format(text, color=None, lpad=None, rpad=None):
    text = str(text)
    stripped_len = len(strip_format(text))
    color_fmt = f'\x1b[38;5;{color}m' if color is not None else ''
    italic = re.sub(r'[\|]i', '\x1b[3m', text, flags=re.IGNORECASE)
    bold = re.sub(r'[\|]b', '\x1b[1m', italic, flags=re.IGNORECASE)
    plain = re.sub(r'[\|]p', f'\x1b[0m{color_fmt}', bold, flags=re.IGNORECASE)
    output = f'{color_fmt}{plain}\x1b[0m'
    if lpad is not None and lpad > stripped_len:
        output = (lpad - stripped_len) * ' ' + output
    if rpad is not None and rpad > stripped_len:
        output = output + (rpad - stripped_len) * ' '
    return output

def strip_format(text):
    return re.sub(r'([\|].)|[\n\r]', '', str(text), flags=re.IGNORECASE)

def strip_order(text):
    return re.sub(r'\s{3,}.*', '', str(text.strip()))

def decode_string(s):
    return codec.decode_string(s)

def flag(flag_class):
    return lambda index: flag_class(1 << index)

TagTypes = {
    'amso': "Ambient Sounds",
    'arti': "Artifacts",
    'core': "Collection References",
    '.256': "Collections",
    'conn': "Connectors",
    'ditl': "Dialog String Lists",
    'd256': "Detail Collections",
    'dmap': "Detail Maps",
    'dtex': "Detail Textures",
    'bina': "Dialogs",
    'font': "Fonts",
    'form': "Formations",
    'geom': "Geometries",
    'inte': "Interface",
    'ligh': "Lightning",
    'phys': "Local Physics",
    'lpgr': "Local Projectile Groups",
    'medi': "Media Types",
    'meef': "Mesh Effect",
    'meli': "Mesh Lighting",
    'mesh': "Meshes",
    'moov': "Movies", # TFL
    'anim': "Model Animations",
    'mode': "Models",
    'mons': "Monsters",
    'obje': "Objects",
    'obpc': "Observer Constants",
    'part': "Particle Systems",
    'pref': "Preferences",
    'prel': "Preloaded Data",
    'prgr': "Projectile Groups",
    'proj': "Projectiles",
    'reva': "Render Variables", # TFL
    'reco': "Recordings",
    'save': "Saved Games",
    'scen': "Scenery",
    'scri': "Scripts",
    'soli': "Sound Lists",
    'soun': "Sounds",
    'stli': "String Lists",
    'temp': "Templates",
    'text': "Text",
    'unit': "Units",
    'wind': "Wind",
}

def http_request(url, method='GET', data=None, headers={}):
    if method == 'POST' and data:
        data = urllib.parse.urlencode(data).encode('utf-8')
    elif method == 'GET' and data:
        url = f'{url}?{urllib.parse.urlencode(data)}'
        data = None
    req = urllib.request.Request(
        url=url,
        method=method,
        data=data,
        headers={
            'User-Agent': 'github.com/jwheare/mythextract',
        } | headers,
    )

    with urllib.request.urlopen(req) as response:
        return (response.status, response.headers, response.read().decode('utf-8', errors='replace'))

LIGATURES = {
    'æ': 'ae', 'Æ': 'AE',
    'œ': 'oe', 'Œ': 'OE',
    'ß': 'ss',
    'ð': 'd',  'Ð': 'D',
    'þ': 'th', 'Þ': 'Th',
    'ł': 'l',  'Ł': 'L',
    'ĳ': 'ij', 'Ĳ': 'IJ',
}
def slugify(name, strip_bracketed=True):
    # Strip myth formatting
    name = strip_format(name)

    if strip_bracketed:
        # Remove text in brackets (e.g. "Foo (Bar)" ➝ "Foo")
        name = re.sub(r"\s*\(.*?\)\s*", "", name)
    else:
        # Just remove brackets (e.g. "Foo (Bar)" ➝ "Foo Bar")
        name = re.sub(r"[()]", "", name)

    # Lowercase and replace ligatures
    name = ''.join(LIGATURES.get(c, c) for c in name.lower())

    # Normalize and convert accented chars to ASCII
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ascii", "ignore").decode("ascii")

    # Replace non-word characters with dashes
    name = re.sub(r"[^\w\s-]", "", name)

    # Replace spaces and underscores with a single dash
    name = re.sub(r"[\s_]+", "-", name.strip())

    # Collapse multiple dashes into one
    name = re.sub(r"-{2,}", "-", name)

    # Strip leading/trailing dashes
    name = name.strip("-")

    return name

def local_folder(tag_header):
    return tag_type_name(tag_header.tag_type)

def tag_type_name(tag_type):
    return TagTypes[tag_type.lower()].lower()

def load_file(path, length=None):
    try:
        with open(path, 'rb') as infile:
            if length:
                data = infile.read(length)
            else:
                data = infile.read()
    except FileNotFoundError:
        print(f"Error: File not found - {path}")
        sys.exit(1)

    return data

def profileStart():
    PROFILER.enable()

def profileEnd():
    PROFILER.disable()
    pstats.Stats(PROFILER).sort_stats(pstats.SortKey.CUMULATIVE).print_stats(100)

def clamp(val, min_val, max_val):
    return max(min(val, max_val), min_val)

# Rotation

FULL_CIRCLE = 65536
QUARTER_CIRCLE = FULL_CIRCLE // 4
HALF_CIRCLE = FULL_CIRCLE // 2
THREE_QUARTER_CIRCLE = QUARTER_CIRCLE * 3

def angle_to_float(v):
    return v * (2.0 * math.pi / FULL_CIRCLE)

def accurate_sinf(v):
    # Make sure we have very exact answers for 90 degree increments
    if v == 0:
        return 0.0
    if v == QUARTER_CIRCLE:
        return 1.0
    if v == HALF_CIRCLE:
        return 0.0
    if v == THREE_QUARTER_CIRCLE:
        return -1.0
    return math.sin(angle_to_float(v))

def accurate_cosf(v):
    # Make sure we have very exact answers for 90 degree increments
    if v == 0:
        return 1.0
    if v == QUARTER_CIRCLE:
        return 0.0
    if v == HALF_CIRCLE:
        return -1.0
    if v == THREE_QUARTER_CIRCLE:
        return 0.0
    return math.cos(angle_to_float(v))

def pos_rotator(yaw, pitch):
    sin_yaw = accurate_sinf(yaw)
    cos_yaw = accurate_cosf(yaw)
    sin_pitch = accurate_sinf(pitch)
    cos_pitch = accurate_cosf(pitch)

    def rotate(x, y, z):
        out_x = x * sin_yaw - y * cos_yaw
        out_y = -x * cos_yaw * sin_pitch - y * sin_yaw * sin_pitch + z * cos_pitch
        out_z = -x * cos_yaw * cos_pitch - y * sin_yaw * cos_pitch - z * sin_pitch
        return out_x, out_y, out_z

    return rotate

def magnitude(a, b, c):
    return math.sqrt(a * a + b * b + c * c)

def tfl2sb_tint(tfl_rgb, tfl_fraction):
    """
    tfl_rgb:    (red, green, blue), each 0..65535
    tfl_fraction: 0..256
    Returns (sb_rgb, sb_fraction) for the equation that uses the /5 luminance.
    """
    minimum_tint_channel = min(tfl_rgb)
    one_minus_minimum_tint = codec.FIXED_SF - minimum_tint_channel

    sb_fraction = tfl_fraction * one_minus_minimum_tint // codec.FIXED_SF

    # Pure white tint: nothing to add
    if one_minus_minimum_tint == 0:
        return (0, 0, 0), sb_fraction

    # Chroma-only tint colour, divided by 1.2 to cancel the /5 brightening.
    # Darkest channel -> 0, brightest channel -> at most 1/1.2, so no clamp needed.
    sb_rgb = tuple(
        (channel - minimum_tint_channel) * codec.FIXED_SF * 5 // (6 * one_minus_minimum_tint)
        for channel in tfl_rgb
    )

    return sb_rgb, sb_fraction

def maybe_map(key, mapping):
    if not mapping:
        return key
    return mapping.get(key, key)

CRC_NEW = 0xFFFFFFFF
def crc_32_new():
    return CRC_NEW

def crc_32_checksum(crc, buffer):
    return zlib.crc32(buffer, crc ^ 0xFFFFFFFF) ^ 0xFFFFFFFF

def crc_32(buffer):
    return crc_32_checksum(crc_32_new(), buffer)