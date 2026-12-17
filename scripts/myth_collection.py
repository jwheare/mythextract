#!/usr/bin/env python3
import enum
import hashlib
import os
import struct

import codec
import myth_headers
import loadtags
import utils

DEBUG = (os.environ.get('DEBUG') == '1')
DEBUG_COLL = (os.environ.get('DEBUG_COLL') == '1')
DEBUG_RLE = (os.environ.get('DEBUG_RLE') == '1')
DEBUG_CHECKSUM = (os.environ.get('DEBUG_CHECKSUM') == '1')

PIXELS_TO_WORLD_MULTIPLIER_TFL=7
PIXELS_TO_WORLD_MULTIPLIER_SB=10

MAX_CORE_PERMS = 8
MAX_CORE_HUES = 5
CORE_COLORS = MAX_CORE_PERMS*MAX_CORE_HUES
CollectionRefFmt = ('CollectionRef', [
    ('4s', 'collection_tag'),
    ('H', 'number_of_permutations'),
    ('H', 'tint_fraction', codec.ShortFixed),
    ('320s', 'colors', codec.list_codec(CORE_COLORS, codec.ColorFmt)),
    ('8s', 'tint', codec.Color),
    ('36x', None),
    ('2x', None),
    ('10x', None),
])

D256HeadSize = 64
D256HeadFmt = ('D256Head', [
    ('L', 'flags'),
    ('4s', 'tag_id'),
    ('L', 'ref_count'),
    ('L', 'ref_offset'),
    ('L', 'ref_size'),
    ('20x', None),
    ('L', 'data_offset'),
    ('L', 'data_size'),
    ('L', 'data_delta'),
    ('L', 'hue_change_count'),
    ('L', 'hue_changes_offset'),
    ('L', 'hue_changes_size'),
])

class D256RefFlags(enum.Flag):
    UNMIRROR = enum.auto()

D256RefFmt = ('D256Ref', [
    ('64s', 'name', codec.String),
    ('L', 'offset'),
    ('L', 'size'),
    ('8x', None),
    ('H', 'width'),
    ('H', 'height'),
    ('L', 'original_checksum'),
    ('H', 'original_reference_point_x'),
    ('H', 'original_reference_point_y'),
    ('H', 'detail_reference_point_x'),
    ('H', 'detail_reference_point_y'),
    ('L', 'detail_pixels_to_world'),
    ('H', 'original_width'),
    ('H', 'original_height'),
    ('L', 'flags', D256RefFlags),
    ('20x', None),
])

class HueChangeFlag(enum.Flag, boundary=enum.CONFORM):
    PRIMARY = enum.auto()
    SECONDARY = enum.auto()

HueChangeFmt = ('HueChange', [
    ('64s', 'name', codec.String),
    ('H', 'hue0', codec.Angle),
    ('H', 'hue1', codec.Angle),
    ('32s', 'colors_effected', codec.list_pack('HueChangeColors', 32, '>B')),
    ('H', 'minimum_saturation', codec.Fixed),
    ('H', 'median_hue', codec.Angle),
    ('H', 'flags', HueChangeFlag),
    ('6x', None),
    ('16x', None),
])

class UserDataFlags(enum.Flag):
    CAN_BE_USED_FOR_TEXTURES = enum.auto()
    CAN_BE_USED_FOR_MONSTERS = enum.auto()
    CAN_BE_USED_FOR_PROJECTILES = enum.auto()
    CAN_BE_USED_FOR_SCENERY = enum.auto()
    CAN_BE_USED_FOR_ATMOSPHERIC_EFFECT = enum.auto()
    CAN_BE_USED_FOR_INTERFACE = enum.auto()
    CAN_BE_USED_FOR_UNKNOWN3 = enum.auto()
    CAN_BE_USED_FOR_UNKNOWN4 = enum.auto()

    IS_COLOR_MAP = enum.auto()

Header256Fmt = ("Header256", [
    ('I', 'flags'),
    ('I', 'user_data', UserDataFlags),
    ('56x', None),
    ('I', 'color_table_count'),
    ('I', 'color_tables_offset'),
    ('I', 'color_tables_size'),
    ('I', 'color_tables'),
    ('I', 'hue_change_count'),
    ('I', 'hue_changes_offset'),
    ('I', 'hue_changes_size'),
    ('I', 'hue_changes'),
    ('I', 'bitmap_reference_count'),
    ('I', 'bitmap_references_offset'),
    ('I', 'bitmap_references_size'),
    ('I', 'bitmap_references'),
    ('I', 'bitmap_instance_count'),
    ('I', 'bitmap_instances_offset'),
    ('I', 'bitmap_instances_size'),
    ('I', 'bitmap_instances'),
    ('I', 'sequence_reference_count'),
    ('I', 'sequence_references_offset'),
    ('I', 'sequence_references_size'),
    ('I', 'sequence_references'),
    ('I', 'shadow_map_count'),
    ('I', 'shadow_maps_offset'),
    ('I', 'shadow_maps_size'),
    ('I', 'shadow_maps'),
    ('I', 'blend_table_count'),
    ('I', 'blend_tables_offset'),
    ('I', 'blend_tables_size'),
    ('I', 'blend_tables'),
    ('I', 'remapping_table_count'),
    ('I', 'remapping_tables_offset'),
    ('I', 'remapping_tables_size'),
    ('I', 'remapping_tables'),
    ('I', 'shading_table_count'),
    ('I', 'shading_table_pointers'),
    ('48x', None),
    ('I', 'data_offset'),
    ('I', 'data_size'),
    ('I', 'data_delta'),
    ('I', 'data'),
    ('40x', None),
    ('16x', None),
])

class ExtendedEncoding(enum.Enum):
    ORIGINAL = 0
    EXT_R8G8B8A5H = 1
    EXT_ARGB_8888_32 = enum.auto()
    EXT_RGB_888_24 = enum.auto()

class BitmapFlags(enum.Flag):
    POWER_OF_TWO = enum.auto() # runtime
    BITMAP_COLOR_KEY_TRANSPARENCY = enum.auto() # runtime
    TRANSPARENCY_ENCODED_1BIT = enum.auto()
    LIGHT_MASK_ENCODED_4BIT = enum.auto()
    TRANSPARENCY_ENCODED_4BIT = enum.auto()
    NO_ROW_ADDRESS_TABLE = enum.auto()
    WORD_ALIGNED_ENCODING = enum.auto()
    GRAYSCALE_BITMAP = enum.auto()
    PIXEL_FREE = enum.auto()
    POSTPROCESSED_BITMAP = enum.auto() # runtime
    PROTECTED_BITMAP = enum.auto()
    BITMAP_IS_OVERLAY = enum.auto()
    BITMAP_CHANGED = enum.auto() # runtime
    BITMAP_IN_COLLECTION = enum.auto()
    BITMAP_EXTENDED_ENCODING = enum.auto()

BITMAP_META_SIZE = 52
BitmapMetaFmt = ('BitmapMeta', [
    ('H', 'width'),
    ('H', 'height'),
    ('h', 'bytes_per_row'),
    ('H', 'flags', BitmapFlags),
    ('H', 'logical_bit_depth'),
    ('H', 'width_bits'),
    ('H', 'height_bits'),
    ('H', 'pixel_upshift'),
    ('H', 'encoding'),
    ('34x', None),
])

def print_core_info(core, core_id, hues):
    for i, (f, val) in enumerate(core._asdict().items()):
        if f != 'colors':
            print(f'{f:<42} {utils.val_repr(val, core)}')
    for p in range(core.number_of_permutations):
        if len(hues):
            print(f'- Permutation #{p:>02}')
            for j, hue_change in enumerate(hues):
                hue_label = f'Hue {j}: {hue_change.name}'
                h0 = utils.hue_to_rgb(hue_change.hue0)
                hm = utils.hue_to_rgb(hue_change.median_hue)
                h1 = utils.hue_to_rgb(hue_change.hue1)
                core_idx = p * MAX_CORE_PERMS + j
                print(
                    f'{hue_label:<42} {core_idx} {utils.val_repr(core.colors[core_idx])} '
                    f'minimum_saturation={hue_change.minimum_saturation} '
                    f'affects range: '
                    f'{utils.ansi_rgb(" ", h0[0], h0[1], h0[2])}'
                    f'{utils.ansi_rgb(" ", hm[0], hm[1], hm[2])}'
                    f'{utils.ansi_rgb(" ", h1[0], h1[1], h1[2])} '
                    f'{hue_change.hue0}/{hue_change.median_hue}/{hue_change.hue1} '
                    f'{hue_change.hue0.value}/{hue_change.median_hue.value}/{hue_change.hue1.value} '
                    f'{hue_change.flags}'
                )

def tfl2sb_collection_ref(tfl_header, tag_content, tag_map, coll_map=None):
    core = myth_headers.parse_tag_content(CollectionRefFmt, tag_content)
    coll_tag = utils.maybe_map(core.collection_tag, coll_map)

    # Write the potentially mapped collection tag into user data
    coll_tag_long = struct.unpack('>L', coll_tag)[0]
    sb_header = myth_headers.tfl2sb(
        tfl_header._replace(user_data=coll_tag_long),
        tag_content
    )

    # 2. Convert the tint
    (sb_tint, sb_tint_fraction) = utils.tfl2sb_tint(
        (core.tint.r.value, core.tint.g.value, core.tint.b.value),
        core.tint_fraction.value
    )

    # if utils.maybe_map(core.collection_tag, coll_map) != core.collection_tag:
    #     print('SWAPMAP CORE', core.collection_tag, utils.maybe_map(core.collection_tag, coll_map))

    # 2b. Minor hue change adjustment with no visible difference
    # fixes detail collection mismatch for the ghol :/
    # Hue changes swapped on the collection
    # Check against unmapped collection tag here
    if core.collection_tag == b'ghol':
        for p in range(core.number_of_permutations):
            idx0 = p * MAX_CORE_PERMS + 0
            idx1 = p * MAX_CORE_PERMS + 1
            col0 = core.colors[idx0]
            col1 = core.colors[idx1]
            core.colors[idx0] = col1
            core.colors[idx1] = col0

    new_core = core._replace_raw(
        # Map to existing port tag id, for detail matching
        collection_tag=coll_tag,

        # Remapped for ghol
        colors=codec.list_codec(CORE_COLORS, codec.ColorFmt)(core.colors.value),

        tint_fraction=codec.ShortFixed(sb_tint_fraction),
        tint=codec.input_codec(codec.ColorFmt)(
            r=sb_tint[0],
            g=sb_tint[1],
            b=sb_tint[2],
            flags=core.tint.flags.value
        )
    )
    sb_full_content = new_core.value
    return (sb_header, sb_full_content)

def parse_collection_ref(data):
    return myth_headers.parse_tag(CollectionRefFmt, data)

def word_align(value):
    return value + (value & 1)

def parse_color_table(data, coll_header):
    color_table_start = get_offset(coll_header, coll_header.color_tables_offset)
    color_table_end = color_table_start + coll_header.color_tables_size
    color_table_data = data[color_table_start:color_table_end]
    color_table_head_end = 32
    (ct_count,) = struct.unpack('>I 28x', color_table_data[:color_table_head_end])
    
    if DEBUG_COLL:
        print(f'color table {ct_count}')
    
    color_table = []
    for cc, (r, g, b, cc_flags) in enumerate(codec.iter_unpack(
        color_table_head_end, ct_count,
        '>Bx Bx Bx H', color_table_data
    )):
        color_table.append((r, g, b, cc_flags))
        if DEBUG_COLL:
            print(utils.ansi_rgb(" ", r, g, b), end='')
            if (cc == (ct_count - 1) or (cc % 25) == 24):
                print()
    return color_table

class InstanceFlags(enum.Flag):
    MIRROR_HORIZONTAL = enum.auto()
    MIRROR_VERTICAL = enum.auto()
    TRANSPARENT = enum.auto()
    KEYPOINT_OBSCURED = enum.auto()
    TEXTURE = enum.auto() # this is a texture, not a 1-bit transparency encoded rectangle
    HIGHRES = enum.auto()
    SEQUENCE_MIRRORED = enum.auto()

BitmapInstanceFmt = ('BitmapInstance', [
    ('L', 'flags', InstanceFlags),
    ('8x', None),
    ('h', 'reg_point_x'),
    ('h', 'reg_point_y'),
    ('8x', None),
    ('h', 'key_point_x'),
    ('h', 'key_point_y'),
    ('h', 'bitmap_index'),
    ('h', 'highres_bitmap_index'),
    ('l', 'highres_pixels_to_world', codec.Fixed),
    ('h', 'highres_reg_point_x'),
    ('h', 'highres_reg_point_y'),
    ('8x', None),
    ('16x', None),
])

def parse_bitmap_instance(data, coll_header):
    bitmap_instance_start = get_offset(coll_header, coll_header.bitmap_instances_offset)
    return codec.list_codec(
        coll_header.bitmap_instance_count,
        BitmapInstanceFmt
    )(data, offset=bitmap_instance_start)

SEQ_DATA_SIZE = 64
class SequenceFlags(enum.Flag):
    USES_MIRRORING = enum.auto() # right-facing views are mirrored from left-facing views
    HAS_FRAME_DATA = enum.auto() # sequence has the new-style frame_data structures (always set)
    HAS_NO_ROTATION = enum.auto() # instead of being different rotations of the same shape

SequenceDataFmt = ('SequenceData', [
    ('L', 'flags', SequenceFlags),
    ('l', 'pixels_to_world', codec.Fixed),
    ('h', 'number_of_views'),
    ('h', 'frames_per_view'),
    ('h', 'ticks_per_frame'),
    ('h', 'key_frame'),
    ('h', 'loop_frame'),
    ('2x', None), # runtime: sound_index_first
    ('2x', None), # runtime: sound_index_key
    ('2x', None), # runtime: sound_index_last
    ('4s', 'sound_tag_first'),
    ('4s', 'sound_tag_key'),
    ('4s', 'sound_tag_last'),
    ('h', 'transfer_mode'),
    ('h', 'transfer_period'),
    ('l', 'radius', codec.Fixed),
    ('l', 'height0', codec.Fixed),
    ('l', 'height1', codec.Fixed),
    ('2x', None), # runtime: world_radius
    ('2x', None), # runtime: world_height0
    ('2x', None), # runtime: world_height1
    ('6x', None),
])
SequenceData = codec.codec(SequenceDataFmt)

SequenceRefFmt = ('SequenceRef', [
    ('64s', 'name', codec.String),
    ('I', 'offset'),
    ('I', 'size'),
    ('56x', None),
])

SequenceFrameFmt = ('SequenceFrame', [
    ('h', 'shadow_map_index'),
    ('h', 'key_point_x'),
    ('h', 'key_point_y'),
    ('h', 'key_point_z'),
    ('38x', None),
])
SequenceFrame = codec.codec(SequenceFrameFmt)

def sequence(tags, data_map, collection_tag, sequence_index):
    (_, coll_header, coll_data) = loadtags.get_tag_info(
        tags, data_map, '.256', codec.decode_string(collection_tag)
    )
    if not coll_header:
        return
    coll_head = parse_collection_header(coll_data)
    seqs = parse_sequences(coll_data, coll_head)
    if sequence_index < 0 or sequence_index > len(seqs) - 1:
        return
    return seqs[sequence_index]

def parse_sequences(data, coll_header):
    sequences = []
    if coll_header.sequence_reference_count:
        sequence_reference_start = get_offset(coll_header, coll_header.sequence_references_offset)
        for i, seq_ref in enumerate(codec.list_codec(
            coll_header.sequence_reference_count,
            SequenceRefFmt
        )(data, offset=sequence_reference_start)):
            seq_start = get_offset(coll_header, seq_ref.offset)
            seq_end = seq_start + SEQ_DATA_SIZE
            seq_data = SequenceData(data, offset=seq_start)

            view_length = seq_data.number_of_views * 2
            frames = []

            frame_start = seq_end
            for frame_i in range(seq_data.frames_per_view):
                frame = SequenceFrame(data, offset=frame_start)
                view_start = frame_start + frame._item_def_size
                views = codec.list_pack('SequenceView', seq_data.number_of_views, '>h', offset=view_start)(data)

                frames.append((frame, views))

                frame_start = view_start + view_length
            if DEBUG_COLL:
                print(
                    f'{i:>2} sequence: {seq_ref.name}\n'
                    f'frames: {frames}\n'
                    f'metadata: {seq_data}'
                )
            sequences.append({
                'name': seq_ref.name,
                'frames': frames,
                'metadata': seq_data,
            })

    return sequences

BitmapReferenceFmt = ('BitmapReference', [
    ('64s', 'name', codec.String),
    ('I', 'offset'),
    ('I', 'size'),
    ('H', 'data_1'),
    ('H', 'data_2'),
    ('H', 'width'),
    ('H', 'height'),
    ('32x', None),
    ('16x', None),
])

def get_bitmap_references(coll_header, data):
    bitmap_reference_start = get_offset(coll_header, coll_header.bitmap_references_offset)
    return codec.iter_decode(
        bitmap_reference_start, coll_header.bitmap_reference_count,
        BitmapReferenceFmt, data
    )

def zero_bitmap_padding(tag_id, data_array, coll_header, skip_rle):
    color_table = parse_color_table(data_array, coll_header)
    for i, bitref in enumerate(get_bitmap_references(coll_header, data_array)):
        if i in skip_rle:
            if DEBUG_RLE:
                print('SKIP_RLE', tag_id, i)
            continue
        bitmap_head_start = get_offset(coll_header, bitref.offset)
        (bitdata, bitmap_data, start, end) = parse_bitmap_data(
            bitref.size, bitmap_head_start, data_array
        )
        decode_bitmap(
            i, coll_header, bitdata, bitref, bitmap_data,
            color_table, zero_padding=True
        )
        data_array[start:end] = bitmap_data
        if DEBUG:
            print('.', end='', flush=True)
    if DEBUG:
        print()

def parse_bitmaps(data, coll_header, color_table):
    bitmaps = []
    for i, bitref in enumerate(get_bitmap_references(coll_header, data)):
        bitmap_head_start = get_offset(coll_header, bitref.offset)
        (bitdata, bitmap_data, _, _) = parse_bitmap_data(
            bitref.size, bitmap_head_start, data
        )

        rows = decode_bitmap(i, coll_header, bitdata, bitref, bitmap_data, color_table)

        if DEBUG_COLL:
            print(
                f"""---
                {i}: {bitref.name}
        data_size: {len(bitmap_data)}
            width: {bitdata.width}
           height: {bitdata.height}
           pixels: {bitdata.width * bitdata.height}
    bytes_per_row: {bitdata.bytes_per_row}
            flags: {list(bitdata.flags)}
logical_bit_depth: {bitdata.logical_bit_depth}
       width_bits: {bitdata.width_bits}
      height_bits: {bitdata.height_bits}
    pixel_upshift: {bitdata.pixel_upshift}
         encoding: {bitdata.encoding}
             rows: {len(rows) if rows else None}"""
            )
            if rows:
                print('rows 1-10 columns 1-150:')
                render_terminal(rows)
        if rows:
            bitmaps.append((bitref.name, bitdata.width, bitdata.height, rows))
    return bitmaps

def trim_landscape_tiles(tfl_header, tag_data, width, height):
    coll_header = parse_collection_header(tag_data)
    if UserDataFlags.IS_COLOR_MAP in coll_header.user_data:
        bitmap_count = coll_header.bitmap_reference_count
        expected_count = int(width * height * 2)
        if bitmap_count > expected_count:
            if DEBUG:
                print(f"TRIM_CMAP_BITMAPS {tfl_header.tag_id} [{tfl_header.name}] {bitmap_count} -> {expected_count}")
            # Just trim the bitmap reference count, leave the data as-is
            new_coll_header = coll_header._replace_raw(
                bitmap_reference_count=expected_count
            )
            return (
                tag_data[:myth_headers.TAG_HEADER_SIZE] +
                new_coll_header.value +
                tag_data[get_offset(coll_header, 0):]
            )
        elif bitmap_count != expected_count:
            print(f"WARNING: Too few bitmaps for landscape: {bitmap_count} -> {expected_count}")
    else:
        print("WARNING: Landscape tag isn't a color map")
    return tag_data

class ShadowMapFlags(enum.Flag, boundary=enum.CONFORM):
    IS_LIGHT_MAP = enum.auto() # changes application function
    MIRROR_HORIZONTAL = enum.auto()
    MIRROR_VERTICAL = enum.auto()

ShadowMapFmt = ('ShadowMap', [
    ('L', 'flags', ShadowMapFlags),
    ('l', 'reg_point_x', codec.FIXED_SF * 5),
    ('l', 'reg_point_y', codec.FIXED_SF * 5),
    ('h', 'bitmap_index'),
    ('2x', None),
    ('16x', None),
])

def parse_shadow_maps(data, coll_header):
    shadow_map_start = get_offset(coll_header, coll_header.shadow_maps_offset)
    return codec.list_codec(
        coll_header.shadow_map_count,
        ShadowMapFmt
    )(data, offset=shadow_map_start)

def render_terminal(rows):
    for pixels in rows[:20]:
        for (r, g, b, alpha) in pixels[:150]:
            if alpha == 0:
                print(' ', end='')
            else:
                if alpha == 255:
                    char = ' '
                else:
                    char = '.'
                print(utils.ansi_rgb(char, r, g, b), end='')
        print()

def parse_sequence_bitmaps(data):
    coll_header = parse_collection_header(data)
    color_table = parse_color_table(data, coll_header)
    bitmap_instances = parse_bitmap_instance(data, coll_header)
    sequences = parse_sequences(data, coll_header)
    bitmaps = parse_bitmaps(data, coll_header, color_table)
    return sequences_to_bitmaps(bitmaps, bitmap_instances, sequences)

def sequences_to_bitmaps(bitmaps, bitmap_instances, sequences):
    bms = []
    for seq in sequences:
        seq_bms = []
        for (frame, views) in seq['frames']:
            idx = views[0]
            bitmap_index = bitmap_instances[idx].bitmap_index
            if bitmap_index > -1 and bitmap_index < len(bitmaps):
               seq_bms.append(bitmaps[bitmap_index])
        bms.append({
            'name': seq['name'],
            'bitmaps': seq_bms
        })
    return bms

def parse_collection_header(data):
    return myth_headers.parse_tag(Header256Fmt, data)

def get_offset(coll_header, offset):
    return myth_headers.TAG_HEADER_SIZE + coll_header.data_offset + offset

def parse_bitmap_data(total_size, start, data):
    meta_end = start + BITMAP_META_SIZE
    bitmap_data_end = start + total_size

    bitmap_meta = codec.codec(BitmapMetaFmt)(data, offset=start)
    encoding = bitmap_meta.encoding
    if BitmapFlags.BITMAP_EXTENDED_ENCODING not in bitmap_meta.flags:
        encoding = 0
    bitmap_meta = bitmap_meta._replace(encoding=ExtendedEncoding(encoding))

    if BitmapFlags.NO_ROW_ADDRESS_TABLE in bitmap_meta.flags:
        bitmap_data_start = meta_end
    else:
        address_table_size = 4 * (bitmap_meta.height - 1)
        address_table_end = meta_end + address_table_size
        bitmap_data_start = address_table_end 

    bitmap_data = bytearray(memoryview(data)[bitmap_data_start:bitmap_data_end])
    return (bitmap_meta, bitmap_data, bitmap_data_start, bitmap_data_end)


def decode_bitmap(idx, coll_header, bitdata, bitref, bitmap_data, color_table=None, zero_padding=False):
    checksum = (
        hashlib.md5(bitmap_data).hexdigest()[:8],
        hex(utils.crc_32(bitmap_data)),
        bitref.name,
    )
    cmap = UserDataFlags.IS_COLOR_MAP in coll_header.user_data if coll_header else False
    force_gray = cmap and idx & 1
    force_raw = cmap and not idx & 1
    if bitdata.encoding == ExtendedEncoding.EXT_R8G8B8A5H:
        if DEBUG_CHECKSUM:
            print(idx, 'R8G8B8', checksum)
        return decode_bitmap_64(bitmap_data, bitdata.width, bitdata.height)
    elif bitdata.encoding == ExtendedEncoding.EXT_ARGB_8888_32:
        if DEBUG_CHECKSUM:
            print(idx, '8888', checksum)
        return decode_bitmap_32(bitmap_data, bitdata.width, bitdata.height)
    if BitmapFlags.TRANSPARENCY_ENCODED_1BIT in bitdata.flags:
        if DEBUG_CHECKSUM:
            print(idx, 'RLE', checksum)
        return decode_compressed_bitmap(
            color_table, bitmap_data, bitdata.width, bitdata.height, bitdata.flags,  zero_padding
        )
    elif BitmapFlags.TRANSPARENCY_ENCODED_4BIT in bitdata.flags:
        if DEBUG_CHECKSUM:
            print(idx, '4BIT', checksum)
        return decode_4bit_transparent_raw_bitmap(coll_header, color_table, bitmap_data, bitdata.width, bitdata.height, bitdata.flags)
    elif force_gray or not force_raw and BitmapFlags.GRAYSCALE_BITMAP in bitdata.flags:
        if DEBUG_CHECKSUM:
            print(idx, 'GRAY', checksum)
        return decode_grayscale_bitmap(coll_header, color_table, bitmap_data, bitdata.width, bitdata.height, bitdata.flags)
    else:
        if DEBUG_CHECKSUM:
            print(idx, 'RAW', checksum)
        return decode_raw_bitmap(coll_header, color_table, bitmap_data, bitdata.width, bitdata.height, bitdata.flags)

def decode_4bit_transparent_raw_bitmap(coll_header, color_table, bitmap_data, width, height, flags):
    rows = []
    for row_i in range(height):
        row_start = row_i * width * 2
        row_end = row_start + (width * 2)
        row = []
        row_data = bitmap_data[row_start:row_end]
        for i in range(0, len(row_data), 2):
            alpha, b_ix = row_data[i:i+2]
            (r, g, b, _) = color_table[b_ix]
            row.append((r, g, b, decode_alpha(alpha)))
        rows.append(row)
    return rows

def decode_grayscale_bitmap(coll_header, color_table, bitmap_data, width, height, flags):
    rows = []
    for row_i in range(height):
        row_start = row_i * width
        row_end = row_start + width
        row = []
        row_data = bitmap_data[row_start:row_end]
        for value in bytearray(row_data):
            r = g = b = value
            alpha = 255
            row.append((r, g, b, alpha))
        rows.append(row)
    return rows

def decode_raw_bitmap(coll_header, color_table, bitmap_data, width, height, flags):
    rows = []
    for row_i in range(height):
        row_start = row_i * width
        row_end = row_start + width
        row = []
        row_data = bitmap_data[row_start:row_end]
        for b_ix in bytearray(row_data):
            if b_ix < len(color_table):
                if b_ix > 0 or (coll_header and UserDataFlags.IS_COLOR_MAP in coll_header.user_data):
                    alpha = 255
                else:
                    alpha = 0
                (r, g, b, _) = color_table[b_ix]
            else:
                r = g = b = alpha = 255
            row.append((r, g, b, alpha))
        rows.append(row)
    return rows

# decode_compressed_bitmap:
# 
# for each row in the bitmap
# 
# 000F
# 2 bytes: number of color spans
# 
# 0050
# 2 bytes: number of color pixels
# 
# 003D 0045
# 0047 004B
# 0051 0055
# ...
# 4 bytes: range of color span
#    - 2 byte: span range start
#    - 2 byte: span range end
# These represent the x coord or column in the pixel row for the fully decoded image. x=0:width
# 
# 0C 45 04 AE 00 7E 00 6E 02 67...
# EITHER:
# 1 byte per color pixel: index into the color table
# OR (if the TRANSPARENCY_ENCODED_4BIT flag is set
# 2 byte per color pixel:
#   - 1 byte: encoded alpha value
#   - 1 byte: index into the color table

# e.g. a row of pixels:
# [t c c c t c t t c c] where t = transparent and c = color
# there would be three color spans of 3/1/2 pixels with the following start and ends:
# span 1: start: 1 end: 4
# span 2: start: 5 end: 6
# span 3: start: 8 end: 10
# 
# when iterating over spans, fill the gaps with transparent pixels

def decode_alpha(alpha):
    return (15 - (alpha & 15)) * 17

def decode_compressed_bitmap(color_table, bitmap_data, width, height, flags,  zero_padding):
    if DEBUG_RLE:
        print(bitmap_data.hex())
    start = 0
    rows = []
    trans_4bit = BitmapFlags.TRANSPARENCY_ENCODED_4BIT in flags
    is_overlay = BitmapFlags.BITMAP_IS_OVERLAY in flags
    word_aligned = BitmapFlags.WORD_ALIGNED_ENCODING in flags
    for row_i in range(height):
        span_start = start + 4
        (num_spans, num_pixels) = struct.unpack_from('>H H', bitmap_data, offset=start)
        span_end = span_start + (num_spans * 4)
        if DEBUG_RLE:
            print(num_spans, num_pixels, bitmap_data[start:span_start].hex())
        if num_spans > width or num_pixels > width:
            print(row_i, num_spans, num_pixels, width)
            return
        spans = []
        for span in codec.iter_unpack(
            span_start, num_spans,
            '>H H', bitmap_data
        ):
            spans.append(span)
        if DEBUG_RLE:
            print(spans, bitmap_data[span_start:span_end].hex())

        pixel_start = span_start + (num_spans * 4)
        pixel_end = pixel_start
        col_i = 0
        row = []
        total_opaque = 0
        total_transparent = 0
        for (span_range_start, span_range_end) in spans:
            num_preceding_transparent = span_range_start - col_i
            total_transparent += num_preceding_transparent
            row += num_preceding_transparent * [(0,0,0, 0)]

            span_size = span_range_end - span_range_start
            total_opaque += span_size

            for p_i in range(span_size):
                if trans_4bit:
                    # In 4bit transparency, pixel data is stored as a two byte sequence:
                    # alpha, index
                    pixel_end = pixel_start + 2
                    (alpha, ct_idx) = struct.unpack('>B B', bitmap_data[pixel_start:pixel_end])
                    if DEBUG_RLE:
                        print('4BIT', p_i, alpha, ct_idx, bitmap_data[pixel_start:pixel_end].hex())

                    (r, g, b, _) = color_table[ct_idx]
                    row.append((r, g, b, decode_alpha(alpha)))
                else:
                    pixel_end = pixel_start + 1
                    (ct_idx,) = struct.unpack('>B', bitmap_data[pixel_start:pixel_end])
                    if DEBUG_RLE:
                        print('1BIT', p_i, ct_idx, bitmap_data[pixel_start:pixel_end].hex())
                    (r, g, b, _) = color_table[ct_idx]

                    if is_overlay:
                        alpha = max([r, g, b])
                    else:
                        alpha = 255 if ct_idx else 0
                    row.append((r, g, b, alpha))
                pixel_start = pixel_end

            col_i = col_i + num_preceding_transparent + span_size

        remaining = (width - col_i)
        total_transparent += remaining
        row += remaining * [(0,0,0, 0)]

        rows.append(row)

        if word_aligned:
            aligned = word_align(pixel_end)
            if aligned != pixel_end:
                if DEBUG_RLE:
                    padding = bitmap_data[pixel_end:aligned]
                    print('pad', padding.hex(), padding == b'\x00')
                if zero_padding:
                    if DEBUG_RLE:
                        print('zero')
                    bitmap_data[pixel_end:aligned] = b'\x00'
            pixel_end = aligned
        start = pixel_end

    if DEBUG_CHECKSUM and start != len(bitmap_data):
        print('trailing data')
    if DEBUG_RLE:
        print(rows)
    return rows

A5H3PIXEL_A_MASK = 0x1f
def a5h3pixel(a, h):
    return a | (h << 5)
def a5h3pixel_a(v):
    return v & A5H3PIXEL_A_MASK
def a5h3pixel_h(v):
    return v >> 5

def a5h3_pixel_a_int(v):
    return round(255 * a5h3pixel_a(v) / A5H3PIXEL_A_MASK)

def is_transparent_or_opaque(s):
    return ((a5h3pixel_a(s) + 1) & A5H3PIXEL_A_MASK) <= 1
def is_opaque(s):
    return a5h3pixel_a(s) == A5H3PIXEL_A_MASK

def decode_bitmap_32(bitmap_data, width, height):
    pixel_count = width * height
    pixels = []
    for (b, g, r, a) in codec.iter_unpack(
        0, pixel_count,
        ">B B B B", bitmap_data
    ):
        pixels.append((r, g, b, a))
    
    rows = []
    pix_i = 0
    for row_i in range(height):
        row = []
        for col_i in range(width):
            pixel = pixels[pix_i]
            row.append(pixel)
            pix_i += 1
        rows.append(row)
    return rows

def decode_pix_64(alpha_state, bitmap_data, byte_index):
    pix = {
        'a': a5h3_pixel_a_int(alpha_state),
        'b': bitmap_data[byte_index],
        'g': bitmap_data[byte_index+1],
        'r': bitmap_data[byte_index+2],
    }
    byte_index += 3
    if pix['b'] & 1:
        pix['b2'] = bitmap_data[byte_index]
        pix['g2'] = bitmap_data[byte_index+1]
        pix['r2'] = bitmap_data[byte_index+2]
        pix['a2'] = a5h3_pixel_a_int(bitmap_data[byte_index+3])
        byte_index += 4
    return (pix, byte_index)

def decode_bitmap_64(bitmap_data, width, height):
    pixels = []
    pixel_count = width * height

    alpha_state = 0
    byte_index = 0
    pixel_length = 0
    while pixel_length < pixel_count:
        if is_transparent_or_opaque(alpha_state):
            # Decode RLE
            run_length = bitmap_data[byte_index]
            byte_index += 1
            for i in range(run_length):
                if is_opaque(alpha_state):
                    (pix, byte_index) = decode_pix_64(alpha_state, bitmap_data, byte_index)
                else:
                    pix = {'a': a5h3pixel_a(alpha_state), 'r': 0, 'g': 0, 'b': 0}
                pixels.append(pix)
            pixel_length += run_length
            alpha_state = a5h3pixel(1, 0)
        else:
            # // Decode Plain
            alpha_state = bitmap_data[byte_index]
            byte_index += 1
            if a5h3pixel_a(alpha_state):
                (pix, byte_index) = decode_pix_64(alpha_state, bitmap_data, byte_index)
            else:
                pix = {'a': a5h3pixel_a(alpha_state), 'r': 0, 'g': 0, 'b': 0}
            pixels.append(pix)
            pixel_length += 1

    rows = []
    pix_i = 0
    for row_i in range(height):
        row = []
        for col_i in range(width):
            pixel = pixels[pix_i]
            row.append((pixel['r'], pixel['g'], pixel['b'], pixel['a']))
            pix_i += 1
        rows.append(row)
    return rows

def parse_d256_header(data):
    return myth_headers.parse_tag(D256HeadFmt, data)

def parse_d256_bitmaps(data, head):
    head_end = myth_headers.TAG_HEADER_SIZE + D256HeadSize
    total_ref_start = head_end + head.ref_offset
    total_ref_end = total_ref_start + head.ref_size
    total_ref_data = data[total_ref_start:total_ref_end]

    ret = []
    for i, ref in enumerate(codec.iter_decode(
        0, head.ref_count,
        D256RefFmt, total_ref_data
    )):
        if DEBUG_COLL:
            print(f'{ref.name:<64} {ref.width:>3}x{ref.height:<3} orig={ref.original_width:>2}x{ref.original_height:<2} {ref.flags}')
        bitmap_meta_start = head_end + ref.offset
        (bitmap_meta, bitmap_data, _, _) = parse_bitmap_data(ref.size, bitmap_meta_start, data)
        rows = decode_bitmap(i, None, bitmap_meta, ref, bitmap_data)
        if DEBUG_COLL:
            print(bitmap_meta, 'datalen:', len(bitmap_data))
            render_terminal(rows)

        ret.append((ref.name, bitmap_meta.width, bitmap_meta.height, rows))
    return ret

def parse_hues(data, coll_header):
    total_hue_start = get_offset(coll_header, coll_header.hue_changes_offset)
    total_hue_end = total_hue_start + coll_header.hue_changes_size
    total_hue_data = data[total_hue_start:total_hue_end]

    return codec.list_codec(coll_header.hue_change_count, HueChangeFmt)(total_hue_data)

def parse_d256_hues(data, head):
    head_end = myth_headers.TAG_HEADER_SIZE + D256HeadSize

    total_hue_start = head_end + head.hue_changes_offset
    total_hue_end = total_hue_start + head.hue_changes_size
    total_hue_data = data[total_hue_start:total_hue_end]

    hues = []
    for hue_change in codec.iter_decode(
        0, head.hue_change_count,
        HueChangeFmt, total_hue_data
    ):
        hues.append(hue_change)
        if DEBUG_COLL:
            print(
                f'{hue_change.name:<64} '
                f'  0={round(hue_change.hue0):<3} 1={round(hue_change.hue1):<3} '
                f'median={round(hue_change.median_hue):<3} min_sat={round(hue_change.minimum_saturation):<3}'
            )
            print(hue_change.colors_effected)
    return hues

def tfl2sb_collection(tfl_header, tag_content, tag_map, coll_map=None, skip_rle={}):
    # 0. Map to existing port tag id, for detail matching
    mapped_tag_id = tfl_header._replace_raw(
        tag_id=codec.String(utils.maybe_map(tfl_header.tag_id.value, coll_map))
    )

    if tfl_header.tag_id != mapped_tag_id.tag_id:
        # print('SWAPMAP .256', tfl_header.tag_id, mapped_tag_id.tag_id)
        if mapped_tag_id.tag_id in tag_map['.256']:
            print('!SWAPMAP clobbered', tfl_header.tag_id, mapped_tag_id.tag_id)

    # 1. Parse TFL content
    sb_header = myth_headers.tfl2sb(mapped_tag_id, tag_content)
    sb_data = bytearray(sb_header.value) + tag_content
    coll_header = parse_collection_header(sb_data)

    zero_bitmap_padding(tfl_header.tag_id, sb_data, coll_header, skip_rle.get(tfl_header.tag_id.value, []))

    # 2a. Scale pixels_to_world. TFL applied a multiplier of 7, M2 applies 10
    if coll_header.sequence_reference_count:
        # Rewrite sequence references, no size or offset changes needed
        sequence_reference_start = get_offset(coll_header, coll_header.sequence_references_offset)
        sequence_reference_end = sequence_reference_start + coll_header.sequence_references_size
        for i, seq_ref in enumerate(codec.list_codec(
            coll_header.sequence_reference_count,
            SequenceRefFmt
        )(sb_data, offset=sequence_reference_start)):
            seq_start = get_offset(coll_header, seq_ref.offset)
            seq_end = seq_start + SEQ_DATA_SIZE
            seq_data = SequenceData(sb_data, offset=seq_start)

            pixels_to_world = codec.Fixed(int(
                (seq_data.pixels_to_world.value * PIXELS_TO_WORLD_MULTIPLIER_TFL)
                / PIXELS_TO_WORLD_MULTIPLIER_SB
            ))
            new_seq_data = seq_data._replace_raw(pixels_to_world=pixels_to_world)

            # Override the data directly
            sb_data[seq_start:seq_end] = new_seq_data.value

    # 2b. Minor hue change adjustment with no visible difference
    # fixes detail collection mismatch for the ghol :/
    # All CORE tags that reference this also need their hue changes swapped
    if tfl_header.tag_id == 'ghol':
        huedata = bytearray()
        hues = parse_hues(sb_data, coll_header)
        # They're in the wrong order, and the values are off by a rounding error
        # hues
        huedata += hues[1].value
        bad_hue = hues[0]._replace(
            hue0=9127,
            hue1=12778,
            median_hue=10952
        )
        huedata += bad_hue.value

        total_hue_start = get_offset(coll_header, coll_header.hue_changes_offset)
        total_hue_end = total_hue_start + coll_header.hue_changes_size
        sb_data[total_hue_start:total_hue_end] = huedata

    # 2c. Fix data_size to match the actual data size
    data_size = len(sb_data) - get_offset(coll_header, 0)
    if coll_header.data_size != data_size:
        if DEBUG:
            print(
                f'DATAMISMATCH {tfl_header.tag_id} '
                f'orig={coll_header.data_size} '
                f'actual={data_size} '
                f'diff={coll_header.data_size - data_size} '
                f'full={len(sb_data)}'
            )
        new_coll_header = coll_header._replace(data_size=data_size)
        coll_header_start = myth_headers.TAG_HEADER_SIZE
        coll_header_end = coll_header_start + coll_header.data_offset
        sb_data[coll_header_start:coll_header_end] = new_coll_header.value

    # 3. Make new SB headers
    return (sb_header, myth_headers.content(bytes(sb_data)))
