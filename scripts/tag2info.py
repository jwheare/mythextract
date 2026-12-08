#!/usr/bin/env python3
import sys
import os
import struct

import myth_headers
import myth_tags
import mesh_tag
import myth_collection
import myth_sound
import myth_projectile
import myth_model
import myth_object
import mons_tag
import mons2info
import mesh2info
import utils

DEBUG = (os.environ.get('DEBUG') == '1')

def main(input_file):
    """
    Prints header info for an extracted tag file
    """
    tag_data = utils.load_file(input_file)
    try:
        print(input_file)
        print_tag_info(tag_data)
    except (struct.error, UnicodeDecodeError) as e:
        raise ValueError(f"Error processing binary data: {e}")

def print_tag_obj(tag_header, tag_obj, prefix=''):
    print(f'{" "*len(prefix)}{"field":<42} value')
    print(f'{"-"*len(prefix)}{"-"*42     }-{"-"*16}')
    # print(f'{" "*len(prefix)}tag  {"name":<32} {"field":<42} value')
    # print(f'{"-"*len(prefix)}-----{"-"*32    }-{"-"*42     }-{"-"*16}')
    for i, (f, val) in enumerate(tag_obj._asdict().items()):
        # decoder = tag_obj._decoders[i]
        # dec = ''
        # if callable(decoder):
        #     dec = decoder.__name__
        # elif decoder:
        #     dec = str(decoder)
        print(f'{prefix}{f:<42} {utils.val_repr(val, tag_obj)}')
        # print(f'{prefix}{tag_header.tag_id} {tag_header.name:<32} {f:<42} {utils.val_repr(val, tag_obj)}')

def print_tag_info(tag_data):
    tag_header = myth_headers.parse_header(tag_data)
    game_version = myth_headers.game_version(tag_header)
    print(tag_header)
    print(f'data size: {len(tag_data)}')
    match tag_header.tag_type:
        case 'mesh':
            mesh_header = mesh_tag.parse_header_version(game_version, tag_data)
            mesh2info.print_header(mesh_header, tag_header.tag_id, tag_data)
        case 'soun':
            print_tag_obj(tag_header, myth_sound.parse_soun_header(tag_data))
        case 'amso':
            print_tag_obj(tag_header, myth_sound.parse_amso(tag_data))
        case 'lpgr':
            print_tag_obj(tag_header, myth_projectile.parse_lpgr(tag_data))
        case 'core':
            core = myth_collection.parse_collection_ref(tag_data)
            myth_collection.print_core_info(core, tag_header.tag_id, [])
        case 'unit':
            print_tag_obj(tag_header, mons_tag.parse_unit(tag_data))
        case 'conn':
            print_tag_obj(tag_header, myth_tags.parse_connector(tag_data))
        case 'part':
            print_tag_obj(tag_header, myth_tags.parse_particle_sys(tag_data))
        case 'medi':
            print_tag_obj(tag_header, myth_tags.parse_media(tag_data))
        case 'wind':
            print_tag_obj(tag_header, myth_tags.parse_wind(tag_data))
        case 'meli':
            print_tag_obj(tag_header, myth_tags.parse_mesh_lighting(game_version, tag_data))
        case 'meef':
            print_tag_obj(tag_header, myth_tags.parse_mesh_effect(game_version, tag_data))
        case 'prgr':
            (prgr_head, proj_list) = myth_projectile.parse_prgr(tag_data)
            print_tag_obj(tag_header, prgr_head)
            for i, proj in enumerate(proj_list):
                print_tag_obj(tag_header, proj, f'{i} ')
        case 'mode':
            model = myth_model.parse_model(tag_data)
            print_tag_obj(tag_header, model)
            myth_model.print_model_info(model, tag_data)
        case 'geom':
            geom = myth_model.parse_geom(game_version, tag_data)
            print_tag_obj(tag_header, geom)
            myth_model.print_geom_info(geom, tag_data)
        case 'mons':
            mons_obj = mons_tag.parse_tag(game_version, tag_data)
            mons2info.print_tag(game_version, tag_header.tag_id, tag_header, mons_obj)
        case 'anim':
            print_tag_obj(tag_header, myth_model.parse_anim(tag_data))
        case 'scen':
            print_tag_obj(tag_header, myth_tags.parse_scenery(game_version, tag_data))
        case 'proj':
            proj = myth_projectile.parse_proj(game_version, tag_data)
            myth_projectile.print_proj(tag_header, proj)
            # print_tag_obj(tag_header, proj)
        case 'arti':
            print_tag_obj(tag_header, mons_tag.parse_artifact(game_version, tag_data))
        case '.256':
            coll_header = myth_collection.parse_collection_header(tag_data)
            print_tag_obj(tag_header, coll_header)
            for i, bitref in enumerate(myth_collection.get_bitmap_references(coll_header, tag_data)):
                print(bitref.name, bitref.width, bitref.height, bitref.size)
        case 'ligh':
            print_tag_obj(tag_header, myth_projectile.parse_lightning(tag_data))
        case 'obje':
            print_tag_obj(tag_header, myth_object.parse_obje(game_version, tag_data))
        case 'd256':
            print_tag_obj(tag_header, myth_collection.parse_d256_header(tag_data))
        case _:
            print(f"Unhandled tag type: {tag_header.tag_type}")
            print(tag_data.hex())
            sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <input_file>")
        sys.exit(1)
    
    input_file = sys.argv[1]

    try:
        main(input_file)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.stdout = None
        sys.exit(1)
