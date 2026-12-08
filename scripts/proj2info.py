#!/usr/bin/env python3
import sys
import os
import struct

import codec
import myth_collection
import myth_projectile
import tag2info
import loadtags

DEBUG = (os.environ.get('DEBUG') == '1')

TAG_TYPE = 'proj'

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

    proj = myth_projectile.parse_proj(game_version, tag_data)
    myth_projectile.print_proj(tag_header, proj)

    flight_seq = myth_collection.sequence(
        tags, data_map, proj.collection_tag, proj.flight_sequence
    )
    symmetrical = False
    bitshift_problem = False
    if flight_seq:
        seq_info = f"Flight sequence: {proj.collection_tag}: {proj.flight_sequence:<3} {flight_seq['name']}"
        print(seq_info)
        md = flight_seq['metadata']
        pix_to_world = myth_collection.PIXELS_TO_WORLD_MULTIPLIER_SB * md.pixels_to_world.value
        scaled_h0 = int(md.height0) * pix_to_world
        scaled_h1 = int(md.height1) * pix_to_world
        world_h0 = scaled_h0 >> 16
        world_h1 = scaled_h1 >> 16
        print(
            scaled_h0,
            scaled_h1,
            world_h0,
            world_h1
        )
        if -scaled_h0 == scaled_h1:
            symmetrical = True
            if -world_h0 != world_h1:
                bitshift_problem = True
        for f, val in md._asdict().items():
            if type(val) is bytes and codec.all_on(val):
                val = 'None'
            print(f"{f:<42} {str(val):<62}{seq_info}")

    det_prgr_tag = codec.decode_string(proj.detonation_projectile_group_tag)
    (det_prgr_location, det_prgr_header, det_prgr_tag_data) = loadtags.get_tag_info(
        tags, data_map, 'prgr', det_prgr_tag
    )
    det_proj_zero_pos = False
    det_proj_central = False
    det_proj_inertia = False
    if det_prgr_tag_data:
        (det_prgr, det_proj_list) = myth_projectile.parse_prgr(det_prgr_tag_data)
        print(f'Detonation: {proj.detonation_projectile_group_tag}')
        tag2info.print_tag_obj(det_prgr_header, det_prgr, 'det group:  ')
        for i, det_proj in enumerate(det_proj_list):
            if det_proj.position_lower_bound == 0 and det_proj.position_delta == 0:
                det_proj_zero_pos = True
            if myth_projectile.PrgrProjFlags.IS_CENTRAL in det_proj.flags:
                det_proj_central = True
            det_proj_tag = codec.decode_string(det_proj.projectile_tag)
            (det_proj_location, det_proj_header, det_proj_tag_data) = loadtags.get_tag_info(tags, data_map, 'proj', det_proj_tag)
            if det_proj_tag_data:
                det_proj_proj = myth_projectile.parse_proj(game_version, det_proj_tag_data)
                if det_proj_proj.inertia_delta.upper_bound(det_proj_proj) > 0:
                    det_proj_inertia = True
            tag2info.print_tag_obj(det_prgr_header, det_proj, f'det group {i} ')
    det_has_velocity = proj.detonation_velocity > 0

    if (
        bitshift_problem
        and (det_proj_zero_pos or det_proj_central)
        and det_proj_inertia
        and det_has_velocity
    ):
        print(
            'HOUSTON', symmetrical,
            tag_header.tag_id, tag_header.name,
            '->',
            det_proj_header.tag_id, det_proj_header.name)

    prom_proj_tag = codec.decode_string(proj.promoted_projectile_tag)
    (prom_proj_location, prom_proj_header, prom_proj_tag_data) = loadtags.get_tag_info(tags, data_map, 'proj', prom_proj_tag)
    if prom_proj_tag_data:
        prom_proj = myth_projectile.parse_proj(game_version, prom_proj_tag_data)
        print(f'Promotion: {proj.promoted_projectile_tag}')
        myth_projectile.print_proj(prom_proj_header, prom_proj, 'prom: ')

    prom_prgr_tag = codec.decode_string(proj.promotion_projectile_group_tag)
    (prom_prgr_location, prom_prgr_header, prom_prgr_tag_data) = loadtags.get_tag_info(tags, data_map, 'prgr', prom_prgr_tag)
    if prom_prgr_tag_data:
        (prom_prgr, prom_proj_list) = myth_projectile.parse_prgr(prom_prgr_tag_data)
        print(f'Promotion group: {proj.promotion_projectile_group_tag}')
        tag2info.print_tag_obj(prom_prgr_header, prom_prgr, 'promgr:  ')
        for i, prom_proj in enumerate(prom_proj_list):
            tag2info.print_tag_obj(prom_prgr_header, prom_proj, f'promgr {i} ')


# finding all symmetrical projectiles with a detonation projectile group that contains a projectile with either position 0 to 0 or the Is Central flag checked (and has inertia?)
# and the detonation needs to have a velocity:
# I think that should be narrow enough to capture situations where this would be a real issue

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
