#!/usr/bin/env python3
import sys
import os
import struct

import codec
import myth_collection
import mons_tag
import loadtags
import utils

DEBUG = (os.environ.get('DEBUG') == '1')

def main(game_directory, mons_id, plugin_names):
    """
    Load Myth game tags and plugins and output header info for a mons
    """
    (game_version, tags, entrypoint_map, data_map, cutscenes) = loadtags.load_tags(game_directory, plugin_names)

    try:
        if mons_id == 'all':
            for mons_id, mons_headers in tags['mons'].items():
                print_mons_tag(game_version, tags, data_map, mons_id)
        elif mons_id and mons_id != 'list':
            if len(mons_id) > 4 and ',' in mons_id:
                for m_id in mons_id.split(','):
                    print('================================')
                    print_mons_tag(game_version, tags, data_map, m_id)
            else:
                print_mons_tag(game_version, tags, data_map, mons_id)
        else:
            # print_mons_debug(game_version, tags, data_map)
            print_mons_tags(tags)
    except (struct.error, UnicodeDecodeError) as e:
        raise ValueError(f"Error processing binary data: {e}")

def print_mons_tag(game_version, tags, data_map, mons_id):
    mons = parse_mons_tag(game_version, tags, data_map, mons_id)
    locations = tags['mons'][mons_id]
    (location, tag_header) = locations[-1]
    print(mons_id, tag_header.name)
    print(location)
    print_tag(game_version, mons_id, tag_header, mons, tags, data_map, location)

def print_mons_debug(game_version, tags, data_map):
    for mons_id, mons_headers in tags['mons'].items():
        mons = parse_mons_tag(game_version, tags, data_map, mons_id)
        if mons.use_attack_frequency:
            print(mons_id)

def print_mons_tags(tags):
    for mons_id, mons_headers in tags['mons'].items():
        print(mons_id)
        for headers in mons_headers:
            print(f' - {headers[1].name} [{headers[0]}]')

def parse_mons_tag(game_version, tags, data_map, mons_id):
    mons_tag_data = loadtags.get_tag_data(tags, data_map, 'mons', mons_id)
    return mons_tag.parse_tag(game_version, mons_tag_data)

def coll_sequences(tags, data_map, coll_tag):
    collection = codec.decode_string(coll_tag)
    (location, header, data) = loadtags.get_tag_info(tags, data_map, '.256', collection)
    if data:
        coll_header = myth_collection.parse_collection_header(data)
        return myth_collection.parse_sequences(data, coll_header)

def print_tag(game_version, mons_id, tag_header, mons, tags=None, data_map=None, location=None):
    for i, (f, val) in enumerate(mons._asdict().items()):
        if f == 'attacks':
            for attack_i in range(mons.number_of_attacks):
                attack = val[attack_i]
                if not attack:
                    print(f'{f:<42} [{attack_i}]: None')
                else:
                    attack_d = attack._asdict()
                    for a_f in attack._fields:
                        a_v = attack_d[a_f]
                        if a_f == 'sequences':
                            for seq_i, seq in enumerate(a_v):
                                print(f'{f:<42} [{attack_i}]: {a_f}[{seq_i}]: {seq}')
                                # print(f'{mons_id} {f:<42} [{attack_i}]: {a_f}[{seq_i}]: {seq} {location}')
                        else:
                            print(f'{f:<42} [{attack_i}]: {a_f:<32}: {utils.val_repr(a_v, attack)}')
                            # print(f'{mons_id} {tag_header.name:<32} {f:<42} [{attack_i}]: {a_f}: {a_v} {location}')
        elif f == 'terrain_costs':
            passability = mons_tag.terrain_passability(mons)
            print(f'{"terrain":<42} | terrain_costs | movement_modifiers | real_passability')
            for terrain_type, terrain_cost in mons.terrain_costs._asdict().items():
                movement_modifier = getattr(mons.movement_modifiers, terrain_type)
                real_passability = passability[terrain_type]
                print(
                    f'{terrain_type:>42} | '
                    f'{terrain_cost:<13} | '
                    f'{movement_modifier:<18} | '
                    f'{real_passability:<16}'
                )

            if game_version == 2:
                use_extended = mons_tag.use_extended(mons)
                print("-" * 84)
                print(f'{"use_extended":<42} {use_extended}')
                if use_extended:
                    for k, v in mons_tag.extended_flags(mons).items():
                        print(f'{k:<42} {v}')
                        # print(f'{mons_id} {k:<42} {v} {tag_header.name:<32} {location}')
                print("-" * 84)
        elif f == 'movement_modifiers':
            pass
        elif f == 'sound_tags':
            for i, sound_tag in enumerate(val):
                sound_type = mons_tag.SoundTypes(mons.sound_types[i])
                print(f'{f:<42} [{i}]: tag={sound_tag} type={sound_type.name}')
        elif f == 'sound_types':
            pass
        elif f == 'sequence_indexes' and tags and data_map:
            sequences = coll_sequences(tags, data_map, mons.collection_tag)
            for seq, idx in enumerate(val):
                print(f'{f:<42} [{seq:>2}]: {mons_tag.sequence_name(seq):<16} {idx:>3} ', end='')
                # print(f'{mons_id} {location} {tag_header.name:<32} {f:<42} [{seq:>2}]: {mons_tag.sequence_name(seq):<16} {idx:>3} ', end='')
                if not sequences:
                    print(f'<missing collection>')
                else:
                    sequence = None
                    if idx > len(sequences) - 1:
                        print(idx)
                    elif idx > -1:
                        sequence = sequences[idx]
                        print(f'{sequence['name']}')
                    else:
                        print()
        else:
            print(f'{f:<42} {utils.val_repr(val, mons)}')
            # print(f'{mons_id} {tag_header.name:<32} {f:<42} {utils.val_repr(val, mons)} [{location}]')
            if f == 'attack_frequency_delta':
                post_delta = max(val.decode(), val.lower_bound_field(mons))
                post_lower = min(val.lower_bound_field(mons), val.decode())
                post_delay = post_delta - post_lower
                print(f'{"  attack_frequency_delta (post)":<42} {codec.fmt(post_delta, False, 3)}')
                print(f'{"  attack_frequency_lower_bound (post)":<42} {codec.fmt(post_lower, False, 3)}')
                print(f'{"  attack_frequency MAX delay":<42} {codec.fmt(post_delay, False, 3)} ({val.upper_bound_str(mons)})')

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <game_directory> [<mons_id> [<plugin_names> ...]]")
        sys.exit(1)
    
    game_directory = sys.argv[1]

    mons_id = None
    plugin_names = []
    if len(sys.argv) > 2:
        mons_id = sys.argv[2]
        if len(sys.argv) > 3:
            plugin_names = sys.argv[3:]

    try:
        main(game_directory, mons_id, plugin_names)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.stdout = None
        sys.exit(1)
