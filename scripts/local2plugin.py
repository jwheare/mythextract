#!/usr/bin/env python3
import sys
import os
import pathlib

import codec
import loadtags
import myth_headers
import mesh_tag
import myth_model
import myth_tags
import myth_projectile
import myth_object
import myth_sound
import mons_tag
import myth_collection
import tfl2sb_collection_map
import tfl2sb_mesh_map
import tfl2sb_model_map
import mesh2web
import utils

DEBUG = (os.environ.get('DEBUG') == '1')
TFL = (os.environ.get('TFL') == '1')
STOCK = (os.environ.get('STOCK') == '1')
MESH_VTFL = (os.environ.get('MESH_VTFL') == '1')
TAGSETS_LAST = (os.environ.get('TAGSETS_LAST') == '1')
ADDON = os.environ.get('ADDON')
INTERFACE = os.environ.get('INTERFACE')
CUTSCENES = (os.environ.get('CUTSCENES') == '1')
SKIP_PROMPT = (os.environ.get('SKIP_PROMPT') == '1')
SKIP_TFL_DEFAULT = (os.environ.get('SKIP_TFL_DEFAULT') == '1')
DEFAULT_TAGS = os.environ.get('DEFAULT_TAGS')
MESH_MAP = os.environ.get('MESH_MAP')
MODEL_MAP = os.environ.get('MODEL_MAP')
LOCAL = (os.environ.get('LOCAL') == '1')


# It uses a number of environment variables to control its behaviour.

# TFL=1 converts tags from TFL to Myth 2 format during plugin creation
# FIX_INVIS_OBS=1 automatically attempts to prevent TFL-style invisible observers from resulting in a casualty in Myth 2. The method works well for all instances in the TFL campaign, but isn't fool proof, so it's not enabled by default.
# STOCK=1 used when converting the stock TFL meshes, replaces 3 multiplayer meshes patched by Bungie
# DEBUG=1 prints additional verbose debug information during the conversion process
# CUTSCENES=1 saves any cutscenes extracted from TFL moov tags into a separate folder in both smk and mov formats
# SKIP_PROMPT=1 auto accepts the confirmation prompt before saving the final plugin 
# LOCAL=1 writes converted tags back to a local folder instead of a plugin
# SKIP_TFL_DEFAULT=1 skips preset object tags and other internal hardcoded tags that aren't referenced by any mesh, like postgame music and some internal effects. This is only recommended when converting back to a local
# MESH_MAP=mauriac renames the meshes in Mauriac's Tale to ensure they're shown in the correct order in Myth 2. This flag references a source file that includes the rename map. This file needs to be edited to add more mesh name rewrites
# MODEL_MAP=mauriac replaces models that overlap in Mauriac's Tale with left/right versions, bundled in DEFAULT_TAGS. This flag references a source file that includes the replacement map. This file needs to be edited to add more model replacements

COLL_MAP = {}
SKIP_RLE = {}
TFL_CONVERTED = []

MESH_NAME_MAP = {}
if MESH_MAP and MESH_MAP in tfl2sb_mesh_map.MAP:
    MESH_NAME_MAP = tfl2sb_mesh_map.MAP[MESH_MAP]

MODEL_REPLACE_MAP = {}
if MODEL_MAP and MODEL_MAP in tfl2sb_model_map.MAP:
    MODEL_REPLACE_MAP = tfl2sb_model_map.MAP[MODEL_MAP]

def build_coll_map(coll_map):
    skipped = []
    both = []
    skipped_rles = 0
    for tfl_tag, (sb_tag, skip_rle) in coll_map.items():
        tag_match = tfl_tag == sb_tag
        has_rles = len(skip_rle) > 0
        if tag_match and not has_rles:
            skipped.append(tfl_tag)
        else:
            if not tag_match:
                COLL_MAP[tfl_tag] = sb_tag
            if has_rles:
                skipped_rles += len(skip_rle)
                SKIP_RLE[tfl_tag] = skip_rle
            if not tag_match and has_rles:
                both.append(tfl_tag)
    if DEBUG:
        print('---')
        print('COLL_MAP   total:', len(coll_map))
        print('COLL_MAP skipped:', len(skipped))
        print('COLL_MAP    rles:', len(SKIP_RLE), skipped_rles, b','.join(SKIP_RLE.keys()).decode())
        print('COLL_MAP   colls:', len(COLL_MAP), b','.join(COLL_MAP.keys()).decode())
        print('COLL_MAP    both:', len(both), b','.join(both).decode())

def tfl_convert(
    tag_type, converter, tag_map,
    pass_tag_map=True,
    cutscenes=None, name_map=None, extra_args=[]
):
    TFL_CONVERTED.append(tag_type)
    if tag_type not in tag_map:
        tag_map[tag_type] = {}
        return
    tag_count = len(tag_map[tag_type])
    if not tag_count:
        return
    if DEBUG:
        print('TFL_CONVERTING', tag_type, tag_count)
    new_map = {}
    del_map = []
    for (tag_header, tag_data) in tag_map[tag_type].values():
        if DEBUG:
            print(tag_header.tag_type, tag_header.tag_id, tag_header.name)
        if myth_headers.game_version(tag_header) == 2:
            if DEBUG:
                print('M2_TAG_SKIP_CONVERT', tag_header.tag_type, tag_header.tag_id, tag_header.name)
            continue
        del_map.append(tag_header.tag_id)
        args = [tag_header, myth_headers.content(tag_data)]
        if pass_tag_map:
            args.append(tag_map)
        if extra_args:
            args += extra_args
        if cutscenes is not None:
            (new_header, new_content, tag_cutscenes) = converter(*args)
            cutscenes += tag_cutscenes
        else:
            (new_header, new_content) = converter(*args)
        if name_map and new_header.tag_id in name_map:
            new_header = new_header._replace(
                name=codec.encode_string(name_map[new_header.tag_id])
            )
        new_map[new_header.tag_id] = (
            new_header, new_header.value + new_content
        )

    for k in del_map:
        del tag_map[tag_type][k]
    for k, v in new_map.items():
        tag_map[tag_type][k] = v

def add_tags(path, tag_map):
    for (header, tag_data) in read_tags(path):
        tag_type = header.tag_type.decode('ascii')
        if tag_type not in tag_map:
            tag_map[tag_type] = {}
        tag_map[tag_type][header.tag_id] = (header, tag_data)

def convert_tfl(tag_map, cutscenes):
    # We don't need these at all
    tag_map.pop('reva', None)

    if not SKIP_TFL_DEFAULT:
        myth_object.make_tfl_preset_objects(tag_map)
    # Convert tags that don't need to see other tags
    # (but we're providing them anyway)
    tfl_convert('geom', myth_model.tfl2sb_geom, tag_map, pass_tag_map=False)
    tfl_convert('mode', myth_model.tfl2sb_model, tag_map, pass_tag_map=False)
    tfl_convert('part', myth_tags.tfl2sb_particle_sys, tag_map, pass_tag_map=False)
    tfl_convert('meef', myth_tags.tfl2sb_mesh_effect, tag_map, pass_tag_map=False)
    tfl_convert('medi', myth_tags.tfl2sb_media, tag_map, pass_tag_map=False)
    tfl_convert('meli', myth_tags.tfl2sb_mesh_lighting, tag_map, pass_tag_map=False)
    tfl_convert('soun', myth_sound.tfl2sb_soun, tag_map, pass_tag_map=False)
    tfl_convert('lpgr', myth_projectile.tfl2sb_lpgr, tag_map, pass_tag_map=False)
    tfl_convert('ligh', myth_projectile.tfl2sb_lightning, tag_map, pass_tag_map=False)
    tfl_convert('stli', myth_headers.tfl2sb_text, tag_map, pass_tag_map=False)
    tfl_convert('text', myth_headers.tfl2sb_text, tag_map, pass_tag_map=False)
    # Convert tags that need to see other tags
    tfl_convert('arti', mons_tag.tfl2sb_artifact, tag_map, extra_args=[COLL_MAP])
    tfl_convert('core', myth_collection.tfl2sb_collection_ref, tag_map, extra_args=[COLL_MAP])
    tfl_convert('proj', myth_projectile.tfl2sb_proj, tag_map, extra_args=[COLL_MAP])
    tfl_convert('scen', myth_tags.tfl2sb_scenery, tag_map, extra_args=[COLL_MAP])
    tfl_convert('mons', mons_tag.tfl2sb_mons, tag_map, extra_args=[COLL_MAP])

    # Fix TFL Models
    if DEBUG:
        print('Fixing TFL models');
    fix_tfl_models(tag_map)

    tfl_convert(
        '.256', myth_collection.tfl2sb_collection, tag_map,
        extra_args=[COLL_MAP, SKIP_RLE])

    if STOCK:
        # Remove the patched stock netmaps
        tag_map['mesh'].pop('2 ml', None)
        tag_map['mesh'].pop('62ri', None)
        tag_map['mesh'].pop('20m2', None)
    tfl_convert(
        'mesh', mesh_tag.tfl2sb_mesh, tag_map, 
        extra_args=[
            COLL_MAP, (STOCK or MESH_VTFL), MODEL_REPLACE_MAP
        ], cutscenes=cutscenes, name_map=MESH_NAME_MAP
    )

    # Don't convert these now we're done with them
    tag_map.pop('moov', None)

    # Move new_obje to obje
    tag_map['obje'] = tag_map.pop('new_obje', {})
    if DEBUG and tag_map['obje']:
        print('TFL_CONVERTING', 'obje', len(tag_map['obje']))
    TFL_CONVERTED.append('obje')

    # Convert the rest
    for tag_type, tag_list in tag_map.items():
        if tag_type in TFL_CONVERTED:
            continue
        tfl_convert(tag_type, myth_headers.tfl2sb_tag, tag_map, pass_tag_map=False)

def add_default_tfl_tags(tag_map):
    dirs = [
        '../input/tfl/tfl-default'
        # detail collections
        # builtin: Additional hard coded tags
        # - prgr.in01 - internal hold effect
        # - TODO check to make sure other internal effects are included
        # - soun.scwi - win screen (postgame music) -> muws
        # - soun.sclo - loss screen (postgame music) -> muls
        # override: tags to replace built ins for detail matching
    ]
    if STOCK:
        # TFL has 3 patched maps released in a Local
        # 63fx (2 ml)
        # 64fx (62ri)
        # 65fx (20m2)
        # We remove the old ones in brackets below
        dirs.append('../input/tfl/tfl-stock')
    for tfl_tag_dir in dirs:
        tfl_tag_path = pathlib.Path(sys.path[0], tfl_tag_dir).resolve()
        add_tags(tfl_tag_path, tag_map)

def main(local_folder, plugin_name, plugin_desc, output_dir):
    """
    Build a local folder of tags into a plugin
    """
    if not plugin_name:
        plugin_name = input(f"Choose a plugin name: ").strip()

    if plugin_desc is None:
        plugin_desc = input(f"Choose a plugin description (optional): ").strip()

    tag_map = {}
    cutscenes = []
    version = 0
    plugin_flags = loadtags.PluginFlag(0)
    plugin_type = myth_headers.ArchiveType.PLUGIN

    if TAGSETS_LAST:
        plugin_flags |= loadtags.PluginFlag.TAGSETS_LAST

    add_tags(local_folder, tag_map)
    if DEFAULT_TAGS:
        add_tags(DEFAULT_TAGS, tag_map)
    if TFL:
        build_coll_map(tfl2sb_collection_map.MAP)
        if not SKIP_TFL_DEFAULT:
            add_default_tfl_tags(tag_map)
        convert_tfl(tag_map, cutscenes)
        plugin_flags |= loadtags.PluginFlag.VTFL

    if ADDON:
        plugin_type = myth_headers.ArchiveType.ADDON
        version = int(ADDON)
    elif INTERFACE:
        plugin_type = myth_headers.ArchiveType.INTERFACE
        vesion = int(INTERFACE)
    else:
        version = plugin_flags.value

    if not output_dir:
        output_dir = '../output/local2plugin'
        output_path = pathlib.Path(sys.path[0], output_dir).resolve()
    else:
        output_path = pathlib.Path(output_dir)

    plugin_path = output_path / plugin_name

    if LOCAL:
        if SKIP_PROMPT or prompt(plugin_path, 'Save local to'):
            for tag_type, tag_list in tag_map.items():
                if tag_list:
                    print(tag_type, end='')
                    local_path = (plugin_path / f'local/{utils.tag_type_name(tag_type)}')
                    for (tag_header, tag_data) in tag_list.values():
                        file_path = local_path / tag_header.name
                        pathlib.Path(file_path.parent).mkdir(parents=True, exist_ok=True)
                        with open(file_path, 'wb') as tag_file:
                            tag_file.write(tag_data)
                        print('.', end='', flush=True)
                    print()
            print('Done')
    else:
        plugin_data = myth_headers.make_plugin(
            tag_map, plugin_name, plugin_desc,
            plugin_type=plugin_type, version=version
        )
        if SKIP_PROMPT or prompt(plugin_path, 'Save plugin to'):
            output_path.mkdir(parents=True, exist_ok=True)
            with open(plugin_path, 'wb') as plugin_file:
                plugin_file.write(plugin_data)

    if cutscenes:
        print(f'Cutscenes: {len(cutscenes)}')
        for (cutscene_name, cutscene_data) in cutscenes:
            print(cutscene_name, len(cutscene_data))
        if CUTSCENES:
            cutscenes_path = output_path / f'{plugin_name}Cutscenes'
            if prompt(cutscenes_path, 'Save cutscenes to'):
                cutscenes_path.mkdir(parents=True, exist_ok=True)
                for (cutscene_name, cutscene_data) in cutscenes:
                    cutscene_path = cutscenes_path / f'{cutscene_name}.smk'
                    with open(cutscene_path, 'wb') as cutscene_file:
                        cutscene_file.write(cutscene_data)
                    print('Wrote', cutscene_path)
                    mov_path = mesh2web.convert_smk(cutscene_path, 'mov')
                    print('Re-encoded', mov_path)

    print('All done!')

def fix_model_views(model_header, tag_map, geom, geom_data, model, model_data):
    core_tag = codec.String(geom.collection_reference_tag)
    if core_tag not in tag_map.get('core', {}):
        return

    (core_header, core_tag_data) = tag_map['core'][core_tag]
    core = myth_collection.parse_collection_ref(core_tag_data)
    coll_tag = codec.String(core.collection_tag)
    if coll_tag not in tag_map.get('.256', {}):
        return

    (coll_header, coll_tag_data) = tag_map['.256'][coll_tag]
    if not coll_tag_data:
        return

    coll_head = myth_collection.parse_collection_header(coll_tag_data)
    return myth_model.fix_model_views(
        model_header,
        geom, geom_data,
        model, model_data,
        coll_head, coll_tag_data
    )

def fix_tfl_models(tag_map):
    new_tags = {'mode': {}, 'geom': {}}
    for model_id, (model_header, model_tag_data) in tag_map.get('mode', {}).items():
        model = myth_model.parse_model(model_tag_data)
        model_data = bytearray(myth_headers.content(model_tag_data))

        geom_tag = codec.String(model.geometry_tag)
        if geom_tag not in tag_map.get('geom', {}):
            print('missing geom for model', model_id, geom_tag)
            return

        (geom_header, geom_tag_data) = tag_map['geom'][geom_tag]
        geom = myth_model.parse_geom(myth_headers.game_version(geom_header), geom_tag_data)
        geom_data = myth_headers.content(geom_tag_data)

        # Fix permutations that have wrapped view indices (updates model_data in place)
        fix_model_views(model_header, tag_map, geom, geom_data, model, model_data)

        # Split edges to match new cell tesselation
        (
            new_geom, new_geom_data, new_model, new_model_data, split_count
        ) = myth_model.fix_tfl_model(geom, geom_data, model, model_data)
        if DEBUG and split_count > 0:
            print(f'SPLIT_MODEL_EDGES {model_header.tag_id} [{model_header.name}] count: {split_count}')

        new_geom_header = myth_headers.normalise_tag_header(
            geom_header,
            tag_data_size=len(new_geom_data)
        )
        tag_map['geom'][new_geom_header.tag_id] = (
            new_geom_header, new_geom_header.value + new_geom_data
        )
        new_model_header = myth_headers.normalise_tag_header(
            model_header,
            tag_data_size=len(new_model_data)
        )

        tag_map['mode'][new_model_header.tag_id] = (
            new_model_header, new_model_header.value + new_model_data
        )

        if MODEL_REPLACE_MAP and new_model_header.tag_id in MODEL_REPLACE_MAP:
            for tag_id, tag_name, minmax in MODEL_REPLACE_MAP[new_model_header.tag_id]:
                clamped_model(
                    tag_id, tag_name, minmax,
                    new_model_header, new_model, new_model_data,
                    new_geom_header, new_geom, new_geom_data,
                    new_tags
                )
    for tt, ts in new_tags.items():
        for ti, tv in ts.items():
            tag_map[tt][ti] = tv

def clamped_model(
    tag_id, tag_name, minmax,
    model_header, model, model_data,
    geom_header, geom, geom_data,
    new_tags
):
    model_header = model_header._replace(tag_id=tag_id, name=tag_name)
    geom_header = geom_header._replace(tag_id=tag_id, name=tag_name)
    model = model._replace(geometry_tag=tag_id)
    model_data = model.value + model_data[model.data_offset:]
    geom_data = bytearray(geom_data)
    vertices = myth_model.geom_vertices(geom, geom_data)
    min_x, _, max_x, _ = myth_model.base_extents(vertices)
    if minmax == 'min':
        geom = geom._replace(bounds_min_x=min_x)
        myth_model.clamp_verts_min(vertices, min_x)
    elif minmax == 'max':
        geom = geom._replace(bounds_max_x=max_x)
        myth_model.clamp_verts_max(vertices, max_x)
    vertex_start = geom.data_offset + geom.vertex_offset
    vertex_end = vertex_start + geom.vertex_size
    geom_data[vertex_start:vertex_end] = vertices.value
    geom_data[:geom.data_offset] = geom.value
    new_tags['mode'][model_header.tag_id] = (
        model_header, model_header.value + model_data
    )
    new_tags['geom'][geom_header.tag_id] = (
        geom_header, geom_header.value + geom_data
    )

def prompt(plugin_path, text):
    exists = "[Exists] " if plugin_path.exists() else ""
    response = input(f"{exists}{text}: {plugin_path} [Y/n]: ").strip().lower()
    return response in {"", "y", "yes"}

def read_tags(root_dir):
    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            file_path = os.path.join(dirpath, filename)
            if filename == '.DS_Store':
                continue
            with open(file_path, 'rb') as f:
                header_data = f.read(myth_headers.TAG_HEADER_SIZE)
                header = myth_headers.parse_header(header_data)
                if not header:
                    print('Skip', file_path)
                    continue

                if DEBUG:
                    print(header.tag_type, header.tag_id, file_path)

                # if header.tag_type != 'part':
                #     continue
                mesh_filter = [
                    # 'rock',
                    # 'zm26',
                    # 'zm00',
                    # 'ambu',
                    # '12so',
                    # '03di',
                    # '09sm',
                    # 'land',
                    # 'cama',
                    # '23ro',
                    # '25gd',
                    # 'dehc',
                    # 'zm16',
                    # '18al',
                    # '06ft',
                    # 'mall',
                    # '04co',
                    # 'juni',
                ]
                if len(mesh_filter) and header.tag_type == 'mesh' and header.tag_id not in mesh_filter:
                    if DEBUG:
                        print('skip', header.tag_type, header.tag_id)
                    continue
                tag_content = f.read()
                tag_data = header_data + tag_content
                yield (header, tag_data)

# TODO:

# lightning
# what we might have to do is remove lightning projectiles from any death projectile groups if the fade duration was 0
# or set fade_duration to 0 if damage type is none? (probs not)

# mesh
# - mesh lod deviation - silvermines graves. homecoming 2 knot models. possible oak rotation related bug
# - vertex media model blocking - move to triangle media?
# - make sure blocking media for height > 0 is ok

# scen
# - vitality - test thorougly godhead and stakes vs TFL
# -- maybe give stakes more vitality?
# -- look into another way to make the satchel -> large object interaction on knots work
# - solid vs impassable?

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <local_folder> [<plugin_name> [<plugin_desc> [<output_dir>]]]")
        # FOUNDATION=1 ./scripts/tag2local.py tfl mesh all <plugin>
        # MESH_VTFL=1 FIX_INVIS_OBS=1 STOCK=1 CUTSCENES=1 TFL=1 DEBUG=1 ./scripts/local2plugin.py input/tfl/tfl AllFallen "All Your Fallen Are Belong to Us" m2/plugins
        # MODEL_MAP=mauriac MESH_MAP=mauriac MESH_VTFL=1 FIX_INVIS_OBS=1 TFL=1 DEBUG=1 ./scripts/local2plugin.py input/tfl/tfl Mauriac "Sir Mauriac's Tale" m2/plugins
        # LOCAL=1 SKIP_TFL_DEFAULT=1 TFL=1 DEBUG=1 ./scripts/local2plugin.py ~/Downloads/tfl-locals tfl-locals-converted blah ~/Downloads/

        sys.exit(1)
    
    local_folder = sys.argv[1]

    plugin_name = None
    if len(sys.argv) > 2:
        plugin_name = sys.argv[2]

    plugin_desc = None
    if len(sys.argv) > 3:
        plugin_desc = sys.argv[3]

    output_dir = None
    if len(sys.argv) > 4:
        output_dir = sys.argv[4]

    try:
        main(local_folder, plugin_name, plugin_desc, output_dir)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.stdout = None
        sys.exit(1)
