#!/usr/bin/env python3
import enum
from collections import namedtuple, OrderedDict
import struct

import codec
import utils
import mesh_tag
import loadtags
import mono2tag

GOR_HEADER_SIZE = 64
SB_MONO_HEADER_SIZE = 128
HALO_MONO_HEADER_SIZE = 128
TAG_HEADER_SIZE = 64
ENTRY_TAG_HEADER_SIZE = 112

HALO_VERSION = 99

class ArchiveType(enum.Enum):
    TAG = 0
    PLUGIN = enum.auto()
    PATCH = enum.auto()
    FOUNDATION = enum.auto()
    CACHE = enum.auto()
    INTERFACE = enum.auto()
    ADDON = enum.auto()
    METASERVER = enum.auto()
ArchivePriority = {
    ArchiveType.FOUNDATION: -3,
    ArchiveType.CACHE: -2,
    ArchiveType.PATCH: -2,
    ArchiveType.ADDON: -1,
    ArchiveType.PLUGIN: 0,
    ArchiveType.INTERFACE: 0,
    ArchiveType.TAG: 0,
    ArchiveType.METASERVER: 0,
}

# 
# Myth II: monolith header
# 
# 0003          0000
# 2: unknown    2: unknown
# 
# 696E7465726E6174696F6E616C206C6172676520696E7374616C6C0005920848
# 0000000000000000000000000000000000000000000000000000000000000000
# 0000000000000000000000000000000000000000000000000000000000000000
# 96: name
# 
# 0000
# 2: entrypoint tag count (at offset 100)
# 
# 001A
# 2: tag count (at offset 102)
# 
# 8194DA46
# 4: checksum
# 
# 00000000
# 4: flags
# 
# 03A699D0
# 4: size
# 
# A9C6F5AF
# 4: header_checksum
# 
# 42000028
# 4: unused
# 
#  d n g 2
# 646E6732
# 
# 4: myth 2 tag format signature
#  
# list of tags starts here
SBMonoHeaderFmt = ('SBMonoHeader', [
    ('h', 'type', ArchiveType),
    ('H', 'version'), # this is where the real flags are. see loadtags.PluginFlag
    ('32s', 'name', codec.String),
    ('64s', 'description', codec.String),
    ('H', 'entry_tag_count'),
    ('H', 'tag_list_count'),
    ('L', 'checksum'), # crc32_blam of the all tag data (not including their headers)
    ('L', 'flags'), # not really used for anything
    ('L', 'size'),
    ('L', 'header_checksum'), # crc32_blam of the mono header only, computed with its value set to 0
    ('4x', None),
    ('4s', 'signature', codec.String),
])
SBMonoHeader = codec.codec(SBMonoHeaderFmt)

#
# artsound.gor header
#
# 0001 0001
# 7075626C69632E676F7200000000000000000000000000000000000000000000
# A91A 76C1
# 131A 9884 <- tag headers offset
# 02FE      <- tag count
# 0040      <- header size
# 0001
# 00000000 00000000 00000000 0000
GORHeaderFmt = ('GORHeader', [
    ('H', 'type'),
    ('H', 'version'),
    ('32s', 'name', codec.String),
    ('L', 'checksum'),
    ('L', 'tag_list_offset'),
    ('H', 'tag_list_count'),
    ('H', 'header_size'),
    ('H', 'flags'),
    ('2x', None),
    ('L', 'mod_time'),
    ('8x', None),
])
GORHeader = codec.codec(GORHeaderFmt)

HaloMonoHeaderFmt = ('HaloMonoHeader', [
    ('h', 'type', ArchiveType),
    ('H', 'version'),
    ('32s', 'name', codec.String),
    ('64s', 'description', codec.String),
    ('H', 'entry_tag_count'),
    ('H', 'tag_list_count'),
    ('L', 'checksum'),
    ('L', 'flags'),
    ('L', 'size'),
    ('L', 'header_checksum'),
    ('4x', None),
    ('4s', 'signature', codec.String),
])
HaloMonoHeader = codec.codec(HaloMonoHeaderFmt)

UnifiedHeader = namedtuple('UnifiedHeader', [
    'filename',
    'game_version',
    'type',
    'version',
    'name',
    'description',
    'header',
    'header_size',
    'entry_tag_count',
    'entry_tag_list_start',
    'tag_count',
    'tag_list_start',
    'tag_list_size',
    'flags',
    'checksum',
])

TFLHeaderFmt = ('TFLHeader', [
    ('32s', 'name', codec.String),
    ('4s', 'tag_type', codec.String),
    ('4s', 'tag_id', codec.String),
    ('L', 'version'),
    ('H', 'tag_version'),
    ('H', 'flags'),
    ('i', 'tag_data_offset'),
    ('l', 'tag_data_size'),
    ('L', 'user_data'),
    ('4s', 'signature', codec.String),
])
TFLHeader = codec.codec(TFLHeaderFmt)

SBHeaderFmt = ('SBHeader', [
    ('h', 'identifier'),
    ('b', 'flags'),
    ('b', 'type'),
    ('32s', 'name', codec.String),
    ('4s', 'tag_type', codec.String),
    ('4s', 'tag_id', codec.String),
    ('i', 'tag_data_offset'),
    ('l', 'tag_data_size'),
    ('L', 'user_data'),
    ('h', 'version'),
    ('b', 'destination'),
    ('b', 'owner_index'),
    ('4s', 'signature', codec.String),
])
SBHeader = codec.codec(SBHeaderFmt)

HaloHeaderFmt = ('HaloHeader', [
    ('h', 'identifier'),
    ('b', 'flags'),
    ('b', 'type'),
    ('32s', 'name', codec.String),
    ('4s', 'tag_type', codec.String),
    ('4s', 'tag_id', codec.String),
    ('i', 'tag_data_offset'),
    ('l', 'tag_data_size'),
    ('L', 'user_data'),
    ('h', 'version'),
    ('b', 'destination'),
    ('b', 'owner_index'),
    ('4s', 'signature', codec.String),
])
HaloHeader = codec.codec(HaloHeaderFmt)

def tfl2sb_text(tfl_header, tag_content):
    sb_full_content = tfl2sb_text_format(tag_content)
    sb_header = tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def tfl2sb_text_format(text_data):
    return text_data.replace(b'\\', b'|')

def tfl2sb_tag(tfl_header, tag_content):
    return (tfl2sb(tfl_header, tag_content), tag_content)

def tfl2sb(tfl_header, tag_content):
    SBHeaderI = codec.input_codec(SBHeaderFmt)
    sb_header = SBHeaderI(
        identifier=0,
        flags=0,
        type=ArchiveType.TAG.value,
        name=tfl_header.name.value,
        tag_type=tfl_header.tag_type.value,
        tag_id=tfl_header.tag_id.value,
        tag_data_offset=TAG_HEADER_SIZE,
        tag_data_size=len(tag_content),
        user_data=tfl_header.user_data,
        version=tfl_header.version,
        destination=0,
        owner_index=-1,
        signature=b'mth2'
    )
    return normalise_tag_header(sb_header)

def create_tag_header(tag_type, tag_id, tag_name, content_length):
    SBHeaderI = codec.input_codec(SBHeaderFmt)
    return SBHeaderI(
        identifier=0,
        flags=0,
        type=ArchiveType.TAG.value,
        name=tag_name,
        tag_type=tag_type,
        tag_id=tag_id,
        tag_data_offset=TAG_HEADER_SIZE,
        tag_data_size=content_length,
        user_data=0,
        version=1,
        destination=0,
        owner_index=-1,
        signature=b'mth2'
    )

def generate_tag_id(tag_name):
    slug = utils.slugify(tag_name).replace('-', '')[:4]
    while len(slug) < 4:
        slug += '0'
    return slug.encode('ascii')

def parse_gor_header(header):
    header_data = header[:GOR_HEADER_SIZE]
    if len(header_data) < GOR_HEADER_SIZE:
        raise ValueError("Invalid header")
    return GORHeader(header_data)

def parse_sb_mono_header(header):
    header_data = header[:SB_MONO_HEADER_SIZE]
    if len(header_data) < SB_MONO_HEADER_SIZE:
        raise ValueError("Invalid header")

    return SBMonoHeader(header_data)

def parse_halo_mono_header(header):
    header_data = header[:HALO_MONO_HEADER_SIZE]
    if len(header_data) < HALO_MONO_HEADER_SIZE:
        raise ValueError("Invalid header")

    return HaloMonoHeader(header_data)

def encode_sb_mono_header(mono):
    return mono.value

def make_plugin(
    tag_map, plugin_name, plugin_desc,
    plugin_type=None, version=None
):
    entrypoint_mesh_headers = []
    for (tag_header, tag_data) in tag_map.get('mesh', {}).values():
        entrypoint_mesh_headers.append((tag_header, mesh_tag.parse_header(tag_data)))

    entrypoint_data = b''
    entrypoints = []
    for (tag_header, mesh_header) in entrypoint_mesh_headers:
        long_name = tag_header.name
        desc_tag = codec.String(mesh_header.map_description_string_list_tag)
        if desc_tag in tag_map.get('stli', {}):
            (desc_header, desc_data) = tag_map['stli'][desc_tag]
            (_, desc_text) = parse_text_tag(desc_data)
            long_name = parse_stli(desc_text)[0]

        entrypoint_data += struct.pack(
            '>16s 32s 64s',
            codec.encode_string(tag_header.tag_id),
            codec.encode_string(tag_header.name),
            codec.encode_string(long_name)
        )
        entrypoints.append(
            (tag_header.name, (tag_header.tag_id, (tag_header.name, long_name, [plugin_name])))
        )

    entrypoint_map = OrderedDict([item for (_, item) in sorted(entrypoints)])
    mono2tag.print_entrypoint_map(entrypoint_map)

    tag_count = sum([len(tag_list) for tag_list in tag_map.values()])

    entrypoint_size = len(entrypoint_mesh_headers) * ENTRY_TAG_HEADER_SIZE
    tag_header_data = bytearray()
    tag_list_data = bytearray()
    tag_list_checksum = utils.crc_32_new()
    initial_tag_data_offset = SB_MONO_HEADER_SIZE + entrypoint_size + tag_count * TAG_HEADER_SIZE
    tag_data_offset = initial_tag_data_offset

    print(f'{len(entrypoints)} entrypoints, {tag_count} tags, encoding...')

    for tag_type, tag_list in tag_map.items():
        print(tag_type, end='')
        for (tag_header, tag_data) in tag_list.values():
            tag_header = tag_header._replace(
                tag_data_offset = tag_data_offset
            )
            tag_header_data += tag_header.value
            tag_body = tag_data[TAG_HEADER_SIZE:]
            tag_list_data += tag_body
            tag_list_checksum = utils.crc_32_checksum(tag_list_checksum, tag_body)

            tag_data_offset += len(tag_body)
            print('.', end='', flush=True)
        print()

    print('Done, building plugin header')

    if plugin_type is None:
        plugin_type = ArchiveType.PLUGIN
    if version is None:
        version = 0
    sb_mono_header = codec.input_codec(SBMonoHeaderFmt)(
        type=plugin_type.value,
        version=version,
        name=codec.encode_string(plugin_name[:32]),
        description=codec.encode_string(plugin_desc[:64]),
        entry_tag_count=len(entrypoint_mesh_headers),
        tag_list_count=tag_count,
        checksum=tag_list_checksum,
        flags=0,
        size=initial_tag_data_offset + len(tag_list_data),
        header_checksum=0,
        signature=b'dng2',
    )
    header_checksum = utils.crc_32(sb_mono_header.value)
    final_mono_header = sb_mono_header._replace_raw(header_checksum=header_checksum)
    for (f, val) in final_mono_header._asdict().items():
        if f == 'version' and final_mono_header.type == ArchiveType.PLUGIN:
            repr = loadtags.PluginFlag(val)
        elif f in ['checksum', 'header_checksum']:
            repr = hex(val)
        elif type(val) == codec.String:
            repr = str(val)
        else:
            repr = utils.val_repr(val, final_mono_header)
        print(f'{f:<16} {repr}')
    return final_mono_header.value + entrypoint_data + tag_header_data + tag_list_data

def mono_header_size(header):
    if type(header).__name__ == 'GORHeader':
        return GOR_HEADER_SIZE
    elif type(header).__name__ == 'SBMonoHeader':
        return SB_MONO_HEADER_SIZE

def parse_mono_header(filename, data):
    is_sb = data[124:128] == b'dng2'
    is_halo = data[124:128] == b'ding'
    is_tfl = not is_sb and not is_halo and data[:4] == b'\x00\x01\x00\x01'

    if not is_tfl and not is_sb and not is_halo:
        raise ValueError("Incompatible game version")

    if is_tfl:
        version = 1
        header = parse_gor_header(data)
        description = None

        tag_count = header.tag_list_count
        header_size = header.header_size
        header_type = ArchiveType.FOUNDATION

        entry_tag_count = 0
        entry_tag_list_start = header_size

        tag_list_start = header.tag_list_offset
    elif is_sb:
        version = 2
        header = parse_sb_mono_header(data)
        description = header.description
        tag_count = header.tag_list_count
        header_size = SB_MONO_HEADER_SIZE
        header_type = header.type

        entry_tag_count = header.entry_tag_count
        entry_tag_list_start = header_size

        tag_list_start = entry_tag_list_start + (entry_tag_count * ENTRY_TAG_HEADER_SIZE)
    elif is_halo:
        version = HALO_VERSION
        header = parse_halo_mono_header(data)
        print(header)
        description = header.description
        tag_count = header.tag_list_count
        header_size = HALO_MONO_HEADER_SIZE
        header_type = header.type

        entry_tag_count = header.entry_tag_count
        entry_tag_list_start = header_size

        tag_list_start = entry_tag_list_start + (entry_tag_count * ENTRY_TAG_HEADER_SIZE)

    tag_list_size = tag_count * TAG_HEADER_SIZE

    return UnifiedHeader(
        filename=filename,
        game_version=version,
        type=header_type,
        version=header.version,
        name=header.name,
        description=description,
        header=header,
        header_size=header_size,
        entry_tag_count=entry_tag_count,
        entry_tag_list_start=entry_tag_list_start,
        tag_count=tag_count,
        tag_list_start=tag_list_start,
        tag_list_size=tag_list_size,
        flags=header.flags,
        checksum=header.checksum,
    )

def tag_has_data(data):
    return len(data) > TAG_HEADER_SIZE

def content(data):
    return data[TAG_HEADER_SIZE:]

def parse_header(data):
    version = data[60:64]
    is_sb = version == b'mth2'
    is_halo = version == b'blam'
    is_tfl = version == b'myth'
    if version == b'\x00\x00\x00\x00':
        print('MISSING TAG SIGNATURE')
        return

    if not is_tfl and not is_sb and not is_halo:
        raise ValueError(f"Incompatible game version: {version}")

    if is_tfl:
        return parse_tfl_header(data)
    elif is_sb:
        return parse_sb_header(data)
    elif is_halo:
        return parse_halo_header(data)

def parse_tfl_header(header):
    return TFLHeader(header)

def parse_sb_header(header):
    return SBHeader(header)

def parse_halo_header(header):
    return HaloHeader(header)

def get_mono_tags(data, mono_header):
    if mono_header.game_version == 1:
        head_codec = TFLHeader
    elif mono_header.game_version == 2:
        head_codec = SBHeader
    elif mono_header.game_version == HALO_VERSION:
        head_codec = HaloHeader
    else:
        raise ValueError(f"Incompatible game version: {mono_header.game_version}")
    return codec.list_codec(mono_header.tag_count, head_codec)(data, offset=mono_header.tag_list_start)

def parse_tag(fmt, data):
    return codec.codec(fmt)(data, offset=TAG_HEADER_SIZE)

def parse_tag_content(fmt, data):
    return codec.codec(fmt)(data)

def parse_text_tag(data):
    header = parse_header(data)

    text = data[TAG_HEADER_SIZE:]

    return (header, text)

def parse_stli(tag_text):
    strings = []
    current = bytearray()
    for char in tag_text:
        if char in [b'\0'[0], b'\n'[0], b'\r'[0]]:
            if len(current):
                strings.append(codec.decode_string(bytes(current)))
                current = bytearray()
        else:
            current.append(char)
    if len(current):
        strings.append(codec.decode_string(bytes(current)))
    return strings

def update_stli(tag_text, target_idx, new_content):
    updated = bytearray()
    current = bytearray()
    idx = 0
    for char in tag_text:
        if char in [b'\0'[0], b'\n'[0], b'\r'[0]]:
            updated.append(char)
            if len(current):
                current = bytearray()
                idx += 1
        else:
            if idx == target_idx:
                if not len(current):
                    current = bytearray(new_content)
                    updated += current
            else:
                current.append(char)
                updated.append(char)
    return bytes(updated)

def game_version(header):
    if header.signature == 'myth':
        return 1
    elif header.signature == 'mth2':
        return 2
    elif header.signature == 'blam':
        return HALO_VERSION

def is_halo_tag(header):
    return game_version(header) == HALO_VERSION

def normalise_tag_header(header, **kwargs):
    return header._replace(
        tag_data_offset=TAG_HEADER_SIZE,
        identifier=0,
        type=0,
        destination=0,
        owner_index=-1,
        **kwargs
    )

def encode_header(header):
    return normalise_tag_header(header).value
