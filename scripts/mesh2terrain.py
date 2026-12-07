#!/usr/bin/env python3
import sys
import os
import pathlib
import struct

import utils
import mesh2info
import mesh_tag
import mono2tag
import myth_headers
import loadtags
import tag2png

DEBUG = (os.environ.get('DEBUG') == '1')
SB_CONVERT = (os.environ.get('SB_CONVERT') == '1')

def main(game_directory, level, plugin_names):
    """
    Load Myth game tags and plugins and output terrain map for a mesh
    """
    output_dir = pathlib.Path(sys.path[0], '../output/mesh2terrain/').resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # make_legend(output_dir)

    if level == 'file' and len(plugin_names) == 1:
        export_mesh_terrain_file(output_dir, plugin_names[0])
    else:
        (game_version, tags, entrypoint_map, data_map, cutscenes) = loadtags.load_tags(game_directory, plugin_names)
        if not level or level == 'list':
            mono2tag.print_entrypoint_map(entrypoint_map, plugin_names=plugin_names)
            mesh_input = input('Choose a mesh id: ')
            main(game_directory, f'mesh={mesh_input}', plugin_names)
        else:
            for mesh_id in mesh2info.mesh_entries(game_version, level, entrypoint_map, tags, plugin_names):
                export_mesh_terrain_tag(
                    output_dir, tags, data_map, mesh_id, plugin_names
                )

def make_legend(output_dir):
    swatch_width = 50
    swatch_height = 50
    backing_width = 500
    total_width = swatch_width + backing_width
    total_height = 0
    rows = []
    white = (255,255,255,255)
    for flag, rgb in mesh_tag.MeshCellTerrainColors.items():
        r, g, b = rgb
        rgba = (r,g,b,255)
        print(flag.name, rgba)
        for r in range(swatch_height):
            rows.append([rgba] * swatch_height + [white] * backing_width)
        total_height += swatch_height
    legend_png = tag2png.make_png(total_width, total_height, rows)
    output_path = output_dir / 'legend_template.png'
    with open(output_path, 'wb') as png_file:
        png_file.write(legend_png)

def export_mesh_terrain_file(output_dir, tag_file):
    mesh_tag_data = utils.load_file(tag_file)
    slug_suffix = f'-{pathlib.Path(tag_file).name}'
    export_mesh_terrain(None, None, mesh_tag_data, output_dir, slug_suffix)

def export_mesh_terrain_tag(output_dir, tags, data_map, mesh_id, plugin_names):
    mesh_tag_data = loadtags.get_tag_data(tags, data_map, 'mesh', mesh_id)
    mesh_header = mesh_tag.parse_header(mesh_tag_data)
    level_name = mesh_tag.get_level_name(mesh_header, tags, data_map, strip_format=True)
    slug_suffix = f'-{level_name}'
    if len(plugin_names):
        slug_suffix = f'{slug_suffix}-{pathlib.Path(plugin_names[0]).name}'

    export_mesh_terrain(tags, data_map, mesh_tag_data, output_dir, slug_suffix)

def write_image(mesh_output_dir, mesh_slug, suffix, width, height, rows):
    output_path = mesh_output_dir / f'{mesh_slug}-{suffix}.png'
    output_png = tag2png.make_png(width, height, rows)
    with open(output_path, 'wb') as png_file:
        print(output_path)
        png_file.write(output_png)

def export_mesh_terrain(tags, data_map, mesh_tag_data, output_dir, slug_suffix=''):
    tag_header = myth_headers.parse_header(mesh_tag_data)
    game_version = myth_headers.game_version(tag_header)
    mesh_id = tag_header.tag_id
    mesh_slug = f'{tag_header.signature}-{tag_header.name}-{mesh_id}{slug_suffix}'
    mesh_header = mesh_tag.parse_header(mesh_tag_data)
    mesh_cells, mesh_cells_hash = mesh_tag.parse_mesh_cells(
        game_version, mesh_header, mesh_tag_data
    )
    if SB_CONVERT and game_version == 1:
        mesh_cells = mesh_tag.tfl2sb_cells(mesh_cells)
    print('hash', mesh_cells_hash)
    mesh_output_dir = output_dir / mesh_slug
    mesh_output_dir.mkdir(parents=True, exist_ok=True)

    (coverage_width, coverage_height, coverage_rows) = mesh_tag.export_media_coverage(mesh_header, mesh_tag_data)
    write_image(
        mesh_output_dir, mesh_slug, 'media-coverage',
        coverage_width, coverage_height, coverage_rows
    )

    if tags and data_map:
        (palette, _) = mesh_tag.parse_markers(mesh_header, mesh_tag_data)
        (scen, scen_hash) = mesh_tag.impassable_scenery(
            game_version, mesh_header, palette, tags, data_map
        )
        (scen_width, scen_height, scen_rows) = mesh_tag.export_impassable_scenery(
            mesh_cells, scen
        )
        write_image(
            mesh_output_dir, mesh_slug, 'scenery',
            scen_width, scen_height, scen_rows
        )

    if game_version == 2:
        mesh_lod_start = mesh_tag.get_offset(mesh_header.mesh_LOD_data_offset)
        mesh_lod_end = mesh_lod_start + mesh_header.mesh_LOD_data_size
        mesh_lod_data = mesh_tag_data[mesh_lod_start:mesh_lod_end]
        (lod_width, lod_height, lod_rows) = mesh_tag.export_mesh_lod(
            mesh_header, mesh_lod_data
        )
        write_image(
            mesh_output_dir, mesh_slug, 'lod',
            lod_width, lod_height, lod_rows
        )
    
    exporters = [
        (mesh_tag.export_terrain, 'terrain'),
        (mesh_tag.export_media, 'media'),
        (mesh_tag.export_terrain_height, 'height'),
        (mesh_tag.export_normals, 'normal'),
        (mesh_tag.export_vertex_media, 'vertex-media'),
        (mesh_tag.export_vertex_media_anim, 'vertex-media-anim'),
        (mesh_tag.export_cell_not_rendered, 'not-rendered'),
        (mesh_tag.export_cell_reflection, 'reflection'),
        (mesh_tag.export_cell_on_fire, 'fire'),
    ]
    if SB_CONVERT or game_version == 2:
        exporters.append((mesh_tag.export_media_height, 'media-height'))
        exporters.append((mesh_tag.export_terrain_below_media, 'terrain-below-media'))
    for exporter, suffix in exporters:
        (width, height, rows) = exporter(2 if SB_CONVERT else game_version, mesh_cells)
        write_image(mesh_output_dir, mesh_slug, suffix, width, height, rows)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <game_directory> [<level> [<plugin_names> ...]]")
        sys.exit(1)
    
    game_directory = sys.argv[1]

    level = None
    plugin_names = []
    if len(sys.argv) > 2:
        level = sys.argv[2]
        if len(sys.argv) > 3:
            plugin_names = sys.argv[3:]

    try:
        main(game_directory, level, plugin_names)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.stdout = None
        sys.exit(1)
