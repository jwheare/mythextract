#!/usr/bin/env python3
import sys
import os
import struct

import codec
import myth_collection
import loadtags

DEBUG = (os.environ.get('DEBUG') == '1')

TAG_TYPE = 'core'

def main(game_directory, tag_id, plugin_names):
    """
    Load Myth game tags and plugins and output header info for a mesh
    """
    (game_version, tags, entrypoint_map, data_map, cutscenes) = loadtags.load_tags(game_directory, plugin_names)

    try:
        if TAG_TYPE not in tags:
            print(f'No {TAG_TYPE} tags loaded')
            sys.exit(2)
        if tag_id == 'all':
            for tag_id, tag_headers in tags[TAG_TYPE].items():
                print('-'*64)
                parse_tag(game_version, tags, data_map, tag_id)
        elif tag_id:
            parse_tag(game_version, tags, data_map, tag_id)
        else:
            print_tags(tags)
    except (struct.error, UnicodeDecodeError) as e:
        raise ValueError(f"Error processing binary data: {e}")

def print_tags(tags):
    for tag_id, tag_headers in tags[TAG_TYPE].items():
        print(tag_id)
        for headers in tag_headers:
            print(f' - {headers[1].name} [{headers[0]}]')

def parse_tag(game_version, tags, data_map, tag_id):
    (tag_location, tag_header, tag_data) = loadtags.get_tag_info(
        tags, data_map, TAG_TYPE, tag_id
    )

    print(tag_header)
    print(tag_header.tag_id, tag_header.name, tag_location)
    print('-'*16)

    core = myth_collection.parse_collection_ref(tag_data)
    coll_tag = codec.decode_string(core.collection_tag)
    coll_tag_data = loadtags.get_tag_data(tags, data_map, '.256', coll_tag)
    if not coll_tag_data:
        print('Missing collection data')
        myth_collection.print_core_info(core, tag_id, [])
    else:
        coll_header = myth_collection.parse_collection_header(coll_tag_data)
        hues = myth_collection.parse_hues(coll_tag_data, coll_header)
        myth_collection.print_core_info(core, tag_id, list(hues))

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <game_directory> [<tag_id> [<plugin_names> ...]]")
        sys.exit(1)
    
    game_directory = sys.argv[1]

    tag_id = None
    plugin_names = []
    if len(sys.argv) > 2:
        tag_id = sys.argv[2]
        if len(sys.argv) > 3:
            plugin_names = sys.argv[3:]

    try:
        main(game_directory, tag_id, plugin_names)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.stdout = None
        sys.exit(1)
