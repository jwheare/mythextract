#!/usr/bin/env python3
import os
import sys
import struct
import pathlib
import re
from collections import OrderedDict

import codec
import myth_headers
import utils

DEBUG = (os.environ.get('DEBUG') == '1')

def main(mono_path, tag_type, tag_id, output_file):
    """
    Parse a Myth TFL or Myth II monolith file and export provided tag.
    If no tag provided, list all tags
    """
    mono_path = pathlib.Path(mono_path)
    data = utils.load_file(mono_path)

    try:
        mono_header = myth_headers.parse_mono_header(mono_path.name, data)

        debug_mono_header(mono_header, data)

        entrypoints = get_entrypoints(data, mono_header)
        if len(entrypoints):
            print_entrypoint_map(entrypoints)

        print(
            f"""
Tags ({tag_id})
-----+------+------+------+----------+-------
 idx | game | type | id   | hex      | name 
-----+------+------+------+----------+-------"""
        )
        for i, tag_header in enumerate(myth_headers.get_mono_tags(data, mono_header)):
            if tag_id and len(tag_id) > 4:
                for t_id in tag_id.split(','):
                    maybe_export_tag_header(i, tag_header, t_id, tag_type, data, output_file, do_prompt=False)
            else:
                maybe_export_tag_header(i, tag_header, tag_id, tag_type, data, output_file)

    except (struct.error, UnicodeDecodeError) as e:
        raise ValueError(f"Error processing binary data: {e}")

def maybe_export_tag_header(i, tag_header, tag_id, tag_type, data, output_file, do_prompt=True):
    tag_id_hex = tag_header.tag_id.value.hex()
    tag_id_print = tag_id_hex if myth_headers.is_halo_tag(tag_header) else tag_header.tag_id
    tag_id_col = '    ' if myth_headers.is_halo_tag(tag_header) else tag_header.tag_id
    if (
        (not tag_id and not tag_type)
        or tag_type == 'all'
        or (tag_type == tag_header.tag_type and (
            tag_id == tag_header.tag_id or
            tag_id == f'idx={i}' or
            tag_id == f'hex={tag_id_hex}' or
            tag_id == 'all' or
            not tag_id
        ))
    ):
        print(
            f' {i:03} | '
            f'{tag_header.signature} | '
            f'{tag_header.tag_type} | '
            f'{tag_id_col} | '
            f'{tag_id_hex} | '
            f'{tag_header.name}'
        )
        if tag_id and tag_type:
            if tag_type != 'all' and tag_id != 'all':
                export_tag(tag_header, data, tag_id_print, output_file, do_prompt=do_prompt)
                return
            else:
                export_tag(tag_header, data, tag_id_print, output_file, do_prompt=False)

def debug_mono_header(mono_header, data):
    if DEBUG:
        print(mono_header)
        print('     game version', mono_header.game_version)
        print('total file length', len(data))
        print('      header size', mono_header.header_size)
        if mono_header.entry_tag_count:
            print('    entry tag start', mono_header.entry_tag_list_start)
            print('    entry tag count', mono_header.entry_tag_count)
            print('     entry tag size', mono_header.entry_tag_count * myth_headers.ENTRY_TAG_HEADER_SIZE)
        print('   tag list start', mono_header.tag_list_start)
        print('        tag count', mono_header.tag_count)
        print('    tag list size', mono_header.tag_list_size)

def encode_entrypoints(data, sb_mono_header, entrypoints):
    current_size = sb_mono_header.entry_tag_count * myth_headers.ENTRY_TAG_HEADER_SIZE
    tag_list_start = myth_headers.SB_MONO_HEADER_SIZE + current_size
    tag_list_data = data[tag_list_start:]

    entry_tag_count = 0
    entry_tag_data = b''
    for entry_id, (entry_name, entry_long_name, archive_list) in entrypoints.items():
        entry_id = codec.encode_string(entry_id)
        entry_name = codec.encode_string(entry_name)
        entry_long_name = codec.encode_string(entry_long_name)
        entry_tag_data += struct.pack('>16s 32s 64s', entry_id, entry_name, entry_long_name)
        entry_tag_count += 1
    new_size = entry_tag_count * myth_headers.ENTRY_TAG_HEADER_SIZE
    size_diff = current_size - new_size
    new_mono_header = sb_mono_header._replace(
        entry_tag_count=entry_tag_count,
        size=sb_mono_header.size - size_diff
    )
    return myth_headers.encode_sb_mono_header(new_mono_header) + entry_tag_data + tag_list_data

def get_entrypoints(data, mono_header):
    entrypoints = []
    for (entry_id, entry_name, entry_long_name) in codec.iter_unpack(
        mono_header.header_size,
        mono_header.entry_tag_count,
        '>16s 32s 64s',
        data
    ):
        entry_id = codec.decode_string(entry_id)
        entry_name = codec.decode_string(entry_name)
        entry_long_name = codec.decode_string(entry_long_name)
        entrypoints.append((entry_name, (entry_id, (entry_name, entry_long_name, [mono_header.filename]))))
    return OrderedDict([item for (_, item) in sorted(entrypoints)])

NameColorMap = {
    '0': 245, # White
    '1': 26, # Blue
    '2': 98, # Purple
    '3': 88, # Red
    '4': 2, # Green
    '5': 64, # Yellow Green
    '6': 202, # Orange
    '7': 245, # White
}
def name2color(text):
    """If the name starts with a 3 digit number, apply a color"""
    m = re.search(r'^(\d)\d{2,2}', str(text))
    if m:
        return NameColorMap.get(m.group(1))

def format_entry_name(long_name, name):
    color = name2color(name)
    return utils.ansi_format(long_name, color, rpad=64)

def print_entrypoint_map(entrypoint_map, suffix='', plugin_names=None):
    print(
        f"""
Entrypoints{suffix}
------------------------------------------+----------------------------------+------+------------------------------------------------------------------+
 archive                                  | name                             | id   | printable name
------------------------------------------+----------------------------------+------+------------------------------------------------------------------+"""
    )
    plugin_set = set([os.path.basename(p) for p in plugin_names] if plugin_names else [])
    for entry_id, entrypoint in entrypoint_map.items():
        (entry_name, entry_long_name, archive_list) = entrypoint
        if not plugin_names or bool(plugin_set & set(archive_list)):
            print(entrypoint_entry(entry_id, entrypoint))
    print('---')

def entrypoint_entry(entry_id, entrypoint):
    (entry_name, entry_long_name, archive_list) = entrypoint
    archive_name = ' < '.join(archive_list)
    return (
        f' {archive_name: <40} |'
        f' {entry_name:<32} |'
        f' {entry_id: <4} |'
        f' {format_entry_name(entry_long_name, entry_name)}'
    )

def seek_tag(tags, tag_type, tag_id, data):
    for tag_header in tags:
        if (
            tag_header.tag_type == tag_type and
            tag_header.tag_id == tag_id
        ):
            tag_start = tag_header.tag_data_offset
            tag_end = tag_start + tag_header.tag_data_size
            return myth_headers.encode_header(tag_header) + data[tag_start:tag_end]

def export_tag(tag_header, data, tag_id_print, output_file, do_prompt=True):
    tag_start = tag_header.tag_data_offset
    tag_end = tag_start + tag_header.tag_data_size
    tag_data = data[tag_start:tag_end]

    if not output_file:
        output_file = f'../tags/{tag_header.signature}-{tag_header.tag_type}-{tag_id_print}-{tag_header.name}'
        tag_path = pathlib.Path(sys.path[0], output_file).resolve()
    else:
        tag_path = pathlib.Path(output_file)

    if not do_prompt or prompt(tag_path):
        pathlib.Path(tag_path.parent).mkdir(parents=True, exist_ok=True)
        with open(tag_path, 'wb') as tag_file:
            tag_file.write(myth_headers.encode_header(tag_header))
            tag_file.write(tag_data)
            print(f"Tag extracted. Output saved to {tag_path}")

def prompt(prompt_path):
    # return True
    response = input(f"Write to: {prompt_path} [Y/n]: ").strip().lower()
    return response in {"", "y", "yes"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <input_file> [<tag_type> <tag_id> [<output_file>]]")
        sys.exit(1)
    
    input_file = sys.argv[1]
    tag_type = None
    tag_id = None
    output_file = None

    if len(sys.argv) >= 3:
        tag_type = sys.argv[2]
        if len(sys.argv) >= 4:
            tag_id = sys.argv[3]
            if len(sys.argv) == 5:
                output_file = sys.argv[4]
    
    try:
        main(input_file, tag_type, tag_id, output_file)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.stdout = None
        sys.exit(1)
