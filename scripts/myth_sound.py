#!/usr/bin/env python3
import enum
import os
import struct

import codec
import myth_headers

AIFC_VERSION_1 = 2726318400
SAMPLE_RATE_80_FLOAT_22050 = b'\x40\x0D\xAC\x44\x00\x00\x00\x00\x00\x00'

IMA4_BYTES_PER_FRAME = 34
IMA_COMPRESSION_RATIO = 4

DEBUG_SOUN = (os.environ.get('DEBUG_SOUN') == '1')

class SoundFlags(enum.Flag):
    CANNOT_BE_RESTARTED = enum.auto()
    CAN_OCCUPY_MULTIPLE_CHANNELS = enum.auto()
    STOPPED_WHEN_SOURCE_DISAPPEARS = enum.auto() # TFL: unused CANNOT_BE_OBSTRUCTED
    CANNOT_BE_MEDIA_OBSTRUCTED = enum.auto()
    IS_AMBIENT_BACKGROUND_LOOP = enum.auto()
    IS_AMBIENT_RANDOM = enum.auto()
    ALL_PERMUTATIONS_USE_SAME_SUBTITLE = enum.auto()

class Loudness(enum.Enum):
    QUIET = 0
    NORMAL = enum.auto()
    LOUD = enum.auto()
    NARRATION = enum.auto()

SOUN_HEADER_SIZE = 64
SoundHeaderFmt = ('SoundHeader', [
    ('L', 'flags', SoundFlags),
    ('h', 'loudness', Loudness),
    ('h', 'play_fraction'),
    ('H', 'external_frequency_modifier'),
    ('H', 'pitch_lower_bound'),
    ('H', 'pitch_delta'),
    ('H', 'volume_lower_bound'),
    ('H', 'volume_delta'),
    ('h', 'first_subtitle_within_string_list_index'),
    ('L', 'sound_offset'),
    ('L', 'sound_size'),
    ('4s', 'subtitle_string_list_tag'),
    ('H', 'subtitle_string_list_index'),
    ('H', 'unused'),
    ('L', 'permutation_count'),
    ('L', 'permutations_offset'),
    ('L', 'permutations_size'),
    ('16x', None),
])

def create_sound(subtitle_stli, subtitle_stli_idx):
    return codec.input_codec(SoundHeaderFmt)(
        flags=0,
        loudness=1,
        play_fraction=-1,
        external_frequency_modifier=256,
        pitch_lower_bound=256,
        pitch_delta=0,
        volume_lower_bound=256,
        volume_delta=0,
        first_subtitle_within_string_list_index=subtitle_stli_idx,
        sound_offset=SOUN_HEADER_SIZE,
        sound_size=0,
        subtitle_string_list_tag=subtitle_stli,
        subtitle_string_list_index=0,
        unused=0,
        permutation_count=0,
        permutations_offset=SOUN_HEADER_SIZE,
        permutations_size=0,
    )

PERM_DESC_SIZE = 32
PermDescFmt = """>
    H H H 26s
"""

PERM_META_SIZE = 32
PermMetaFmt = ('PermMeta', [
    ('L', 'flags'),

    ('h', 'logical_bits_per_sample'),
    ('h', 'physical_bytes_per_sample_minus_one'),
    ('h', 'channels'),
    ('2x', None), # runtime: M2 length_in_ticks

    ('l', 'sample_rate', codec.Fixed),
    ('l', 'number_of_samples'),

    ('4x', None), # unused: TFL: loop_start
    ('4x', None), # unused: TFL: loop_end

    ('4x', None), # runtime: samples
])

MAX_AMSO_SOUN = 6
AmsoFmt = ('Amso', [
    ('L', 'flags'),
    ('h', 'inner_radius', codec.World),
    ('h', 'outer_radius', codec.World),
    ('h', 'period_lower_bound'),
    ('h', 'period_delta'),
    ('24s', 'sound_tags', codec.list_pack("AmsoSoundTags", MAX_AMSO_SOUN, ">4s")),
    ('h', 'random_sound_radius'), # m2 only
    ('10x', None),
    ('12s', 'sound_indexes', codec.list_pack("AmsoSoundIndexes", MAX_AMSO_SOUN, ">h")),
    ('h', 'phase'),
    ('h', 'period'),
])

def parse_soun_header(data):
    return myth_headers.parse_tag(SoundHeaderFmt, data)

def tfl2sb_soun(tfl_header, tag_content):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_soun = parse_soun_header(tfl_tag_data)


    # Remap TFLs win/loss screen music tag ids
    if tfl_header.tag_id == 'scwi':
        sb_tag_id = b'muws'
    elif tfl_header.tag_id == 'sclo':
        sb_tag_id = b'muls'
    else:
        sb_tag_id = tfl_header.tag_id.value

    # 2. Same definition structure, just need to replace a flag that changed
    sb_soun = tfl_soun._replace_raw(
        flags=tfl_soun.flags & ~SoundFlags.STOPPED_WHEN_SOURCE_DISAPPEARS
    )
    sb_full_content = sb_soun.value + tag_content[codec.data_size(SoundHeaderFmt):]

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header._replace(tag_id=sb_tag_id), sb_full_content)
    return (sb_header, sb_full_content)

def parse_soun_tag(data):
    header = myth_headers.parse_header(data)

    soun_header_size = SOUN_HEADER_SIZE
    soun_header_end = myth_headers.TAG_HEADER_SIZE + soun_header_size

    soun_header = parse_soun_header(data)

    permutation_end = soun_header_end + soun_header.permutations_size
    total_meta_length = (soun_header.permutation_count * PERM_META_SIZE)

    header_end = permutation_end + total_meta_length
    sound_data = data[header_end:]

    # Accumulators
    p_descs = []
    permutations = []

    sound_data_offset = 0
    total_sample_frames = 0
    for (p1, p2, p3, p_desc) in codec.iter_unpack(
        soun_header_end, soun_header.permutation_count,
        PermDescFmt, data
    ):
        p_desc = codec.decode_string(p_desc)
        p_descs.append(p_desc)

    for i, p_meta in enumerate(codec.iter_decode(
        permutation_end, soun_header.permutation_count,
        PermMetaFmt, data
    )):
        permutation_sound_length = p_meta.number_of_samples * IMA4_BYTES_PER_FRAME
        permutation_sound_end = sound_data_offset + permutation_sound_length
        
        if p_meta.channels:
            perm_sound_data = sound_data[sound_data_offset:permutation_sound_end]
            duration = (
                (IMA_COMPRESSION_RATIO * p_meta.logical_bits_per_sample * p_meta.number_of_samples) /
                (p_meta.channels * p_meta.sample_rate)
            )

            permutation = {
                'desc': p_descs[i],
                'channels': p_meta.channels,
                'logical_bits_per_sample': p_meta.logical_bits_per_sample,
                'sample_rate': p_meta.sample_rate,
                'number_of_samples': p_meta.number_of_samples,
                'size': permutation_sound_length,
                'duration': duration,
                'sound_data': perm_sound_data
            }
            permutations.append(permutation)

        sound_data_offset = permutation_sound_end
        total_sample_frames = total_sample_frames + p_meta.number_of_samples

    debug_soun(header, soun_header, permutations, sound_data)

    return (header.signature, header.tag_id, permutations)

def debug_soun(header, soun_header, permutations, sound_data):
    if not DEBUG_SOUN:
        return
    perm_desc_size = soun_header.permutation_count * PERM_DESC_SIZE
    perm_meta_size = soun_header.permutation_count * PERM_DESC_SIZE
    print(f""" Tag: [{header.name}]
Type: [{header.tag_type}]
  ID: [{header.tag_id}]
TDOF: {header.tag_data_offset}
TDSZ: {header.tag_data_size}
SDSZ: {len(sound_data)}
Vers: [{header.signature}]
----
flag: {soun_header.flags} {soun_header.flags.value}
loud: {soun_header.loudness}
  pf: {soun_header.play_fraction}
 efm: {soun_header.external_frequency_modifier}
 plb: {soun_header.pitch_lower_bound}
  pd: {soun_header.pitch_delta}
 vlb: {soun_header.volume_lower_bound}
  vd: {soun_header.volume_delta}
-----
fsli: {soun_header.first_subtitle_within_string_list_index}
SOFF: {soun_header.sound_offset}
SSIZ: {soun_header.sound_size}
 slt: {soun_header.subtitle_string_list_tag}
 sli: {soun_header.subtitle_string_list_index}
unus: {soun_header.unused}
PCNT: {soun_header.permutation_count}
POFF: {soun_header.permutations_offset}
PDSZ: {perm_desc_size}
PMSZ: {perm_meta_size}
PSIZ: {soun_header.permutations_size}"""
    )
    meta_remainder = (
        soun_header.permutations_size -
        perm_desc_size
    )
    remainder = (
        header.tag_data_size -
        SOUN_HEADER_SIZE -
        perm_desc_size -
        perm_meta_size -
        len(sound_data)
    )
    sound_remainder = len(sound_data)
    print('Permutations:')
    for p in permutations:
        sound_remainder -= p['size']
        perm_s = round(p['duration'], 3)
        perm_m = round(perm_s // 60)
        perm_rem_s = round(perm_s % 60, 3)

        print(f"""[{p['desc']}]
     flags: {p['flags']}
 logi_bits: {p['logical_bits_per_sample']}
 phys_by-1: {p['physical_bytes_per_sample_minus_one']}
  channels: {p['channels']}
 samp_rate: {p['sample_rate']}
samp_frame: {p['number_of_samples']}
[soun_len]: {p['size']}
[soun_dur]: {perm_s}s / {perm_m}m{perm_rem_s}s
  -----"""
        )
    print("----- ")
    print(f" Total Remainder: {remainder}")
    print(f"  Meta Remainder: {meta_remainder}")
    print(f"Sounds Remainder: {sound_remainder}")
    print("----- ")

def parse_amso(data):
    return myth_headers.parse_tag(AmsoFmt, data)

def generate_aifc(perm):
    offset = 0
    block_size = 0
    comm_data = struct.pack(
        ">h L h 10s 4s 8p", 
        perm['channels'], perm['number_of_samples'], perm['logical_bits_per_sample'], SAMPLE_RATE_80_FLOAT_22050,
        b'ima4', b'IMA 4:1'
    )
    comm_length = len(comm_data)
    sound_length = len(perm['sound_data'])
    form_data = struct.pack(f""">
        4s
        4s I I
        4s I {comm_length}s
        4s l L L
        {sound_length}s
    """,
        b'AIFC',
        b'FVER', 4, AIFC_VERSION_1,
        b'COMM', comm_length, comm_data,
        b'SSND', sound_length+8, offset, block_size,
        perm['sound_data']
    )
    form_length = len(form_data)
    return struct.pack(
        f">4s I {form_length}s",
        b'FORM', form_length, form_data
    )
