#!/usr/bin/env python3
import enum
import struct
import os

import codec
import myth_headers
import myth_collection
import mesh_tag

DEBUG = (os.environ.get('DEBUG') == '1')

MAXIMUM_MATERIALS_PER_GEOMETRY = 32
ModelPermutationFmt = ('ModelPermutation', [
    ('H', 'collection_reference_permutation'),
    ('32s', 'views', codec.list_pack('ModelPermutationFrames', MAXIMUM_MATERIALS_PER_GEOMETRY, '>b')),
    ('26x', None),
    ('2x', None),
    ('2x', None),
])

class ModelMeshCellFlags(enum.Flag, boundary=enum.CONFORM):
    REPLACES_MESH = enum.auto()
    IS_IMPASSABLE_WALKING = enum.auto()
    IS_IMPASSABLE_FLYING = enum.auto()
    OVERLAPPED_BY_MODEL = enum.auto() # unused

ModelMeshCellFmt = ('ModelMeshCell', [
    ('h', 'x'),
    ('h', 'y'),
    ('h', 'flags', ModelMeshCellFlags),
    ('2x', None)
])

MAXIMUM_SURFACES_PER_GEOMETRY = 512
MAXIMUM_VERTICES_PER_GEOMETRY = 2048

class ModelVertexFlags(enum.Flag, boundary=enum.CONFORM):
    DEFORMS_MESH = enum.auto()
    IS_MEDIA = enum.auto()
    WOBBLES_WHEN_MEDIA = enum.auto()

ModelFmt = ('Model', [
    ('L', 'flags'),
    ('4s', 'geometry_tag'),
    ('h', 'geometry_index'),
    ('H', 'vertex_flags_count'),
    ('H', 'permutation_count'),
    ('H', 'mesh_cell_count'),

    ('L', 'geometry_vertex_offset'),
    ('L', 'geometry_vertex_size'),
    ('l', 'geometry_vertex_ptr'),
    
    ('L', 'permutations_offset'),
    ('L', 'permutations_size'),
    ('L', 'permutations_ptr'),
    
    ('L', 'mesh_cell_offset'),
    ('L', 'mesh_cell_size'),
    ('L', 'mesh_cell_ptr'),
    
    ('L', 'data_offset'),
    ('L', 'data_size'),
    ('L', 'data_ptr'),
])

GeomVertexFmt = ('GeomVertex', [
    ('h', 'x'),
    ('h', 'y'),
    ('h', 'z'),
])

class GeomSurfaceFlags(enum.Flag, boundary=enum.CONFORM):
    IS_TRANSPARENT = enum.auto()
    NO_BACKFACE_CULL = enum.auto()
    UNDER_MESH = enum.auto()
    REFLECTIVE = enum.auto()
    USES_CLOSEST_Z = enum.auto()
    NEGATIVE = enum.auto()
    DOES_NOT_STOP_PROJECTILES = enum.auto()

GeomCornerFmt = ('GeomCorner', [
    ('H', 'interpolant1', codec.ShortPercent),
    ('H', 'interpolant2', codec.ShortPercent),
    ('h', 'vertex_index'),
    ('H', 'encoded_normal'),
])
GeomCorner = codec.codec(GeomCornerFmt)
GeomCornerList = codec.list_codec(3, GeomCornerFmt)

GeomSurfaceFmt = ('GeomSurface', [
    ('h', 'flags', GeomSurfaceFlags),

    ('h', 'normal_x', codec.World),
    ('h', 'normal_y', codec.World),
    ('h', 'normal_z', codec.World),
    ('L', 'd', codec.World),

    ('h', 'min_corner_x', codec.World),
    ('h', 'min_corner_y', codec.World),
    ('h', 'min_corner_z', codec.World),
    ('h', 'max_corner_x', codec.World),
    ('h', 'max_corner_y', codec.World),
    ('h', 'max_corner_z', codec.World),

    ('H', 'transparency', codec.ShortPercent),
    ('h', 'material_index'),
    
    ('24s', 'corners', GeomCornerList),

    ('12x', None),
])

GeomMaterialFmt = ('GeomMaterial', [
    ('32s', 'name', codec.String),
    ('h', 'sequence_index'),
    ('h', 'collection_index'),
    ('h', 'color_table_index'),
    ('h', 'bitmap_index'),
    ('24x', None),
])
class GeomFlags(enum.Flag):
    MESH_ALIGNED = enum.auto()
    IS_OBJECT = enum.auto() # completely fits within one cell
GeomFmt = ('Geom', [
    ('L', 'flags', GeomFlags),
    ('4s', 'collection_reference_tag'),
    ('h', 'material_count'),
    ('h', 'vertex_count'),
    ('h', 'surface_count'),
    ('h', 'dependency_count'),
    ('h', 'center_x', codec.World),
    ('h', 'center_y', codec.World),
    ('h', 'center_z', codec.World),
    ('6x', None),

    ('L', 'materials_offset'),
    ('L', 'materials_size'),
    ('L', 'materials_ptr'),

    ('L', 'vertex_offset'),
    ('L', 'vertex_size'),
    ('L', 'vertex_ptr'),

    ('L', 'surface_offset'),
    ('L', 'surface_size'),
    ('L', 'surface_ptr'),

    ('L', 'dependency_offset'),
    ('L', 'dependency_size'),
    ('L', 'dependency_ptr'),

    ('L', 'data_offset'),
    ('L', 'data_size'),
    ('L', 'data_ptr'),

    ('h', 'bounds_min_x', codec.World), 
    ('h', 'bounds_min_y', codec.World),
    ('h', 'bounds_min_z', codec.World),
    ('h', 'bounds_max_x', codec.World),
    ('h', 'bounds_max_y', codec.World),
    ('h', 'bounds_max_z', codec.World),
    ('28x', None),
])
GeomFmtTFL = ('GeomTFL', [
    ('L', 'flags', GeomFlags),
    ('4s', 'collection_reference_tag'),
    ('h', 'material_count'),
    ('h', 'vertex_count'),
    ('h', 'surface_count'),
    ('h', 'dependency_count'),
    ('h', 'center_x', codec.WorldTFL),
    ('h', 'center_y', codec.WorldTFL),
    ('h', 'center_z', codec.WorldTFL),
    ('6x', None),
    ('L', 'materials_offset'),
    ('L', 'materials_size'),
    ('L', 'materials_ptr'),
    ('L', 'vertex_offset'),
    ('L', 'vertex_size'),
    ('L', 'vertex_ptr'),
    ('L', 'surface_offset'),
    ('L', 'surface_size'),
    ('L', 'surface_ptr'),
    ('L', 'dependency_offset'),
    ('L', 'dependency_size'),
    ('L', 'dependency_ptr'),
    ('L', 'data_offset'),
    ('L', 'data_size'),
    ('L', 'data_ptr'),
    ('8x', None),
])

MAX_ANIM_FRAMES = 31
AnimFrameFmt = ('AnimFrame', [
    ('L', 'flags'),
    ('4s', 'model_tag'),
    ('h', 'model_type'),
    ('h', 'permutation_index'),
    ('4x', None),
])
AnimFmt = ('Anim', [
    ('L', 'flags'),
    ('h', 'number_of_frames'),
    ('h', 'ticks_per_frame'),
    ('496s', 'frames', codec.list_codec(MAX_ANIM_FRAMES, AnimFrameFmt)),
    ('444x', None),
    ('h', 'shadow_map_width'),
    ('h', 'shadow_map_height'),
    ('h', 'shadow_bytes_per_row'),
    ('h', 'pad'),
    ('h', 'origin_offset_x'),
    ('h', 'origin_offset_y'),
    ('4s', 'forward_sound_tag'),
    ('4s', 'backward_sound_tag'),
    ('h', 'forward_sound_type'),
    ('h', 'backward_sound_type'),
    ('40x', None),
    ('L', 'shadow_maps_offset'),
    ('L', 'shadow_maps_size'),
    ('L', 'shadow_maps'),
])

def parse_model(data):
    return myth_headers.parse_tag(ModelFmt, data)

def tfl2sb_model(tfl_header, model_data):
    model = myth_headers.parse_tag_content(ModelFmt, model_data)
    value_data = model_data[model.data_offset:]
    mesh_cells = model_mesh_cells(model, model_data)

    sb_mesh_cells = bytearray()
    MeshCell = codec.input_codec(ModelMeshCellFmt)
    mesh_cell_count = 0
    for cell in mesh_cells:
        new_cell0 = MeshCell(
            x=cell.x * 2,
            y=cell.y * 2,
            flags=cell.flags.value
        )
        new_cell1 = new_cell0._replace_raw(
            x=new_cell0.x + 1,
        )
        new_cell2 = new_cell0._replace_raw(
            y=new_cell0.y + 1
        )
        new_cell3 = new_cell0._replace_raw(
            x=new_cell0.x + 1,
            y=new_cell0.y + 1,
        )
        sb_mesh_cells += (
            new_cell0.value +
            new_cell1.value +
            new_cell2.value +
            new_cell3.value
        )
        mesh_cell_count += 4
    mesh_cell_data = bytes(sb_mesh_cells)
    mesh_cell_size = len(mesh_cell_data)
    sb_model_data = value_data[:model.mesh_cell_offset] + mesh_cell_data
    sb_model = model._replace_raw(
        mesh_cell_size=mesh_cell_size,
        mesh_cell_count=mesh_cell_count,
        data_offset=model._data_size(),
        data_size=len(sb_model_data),
    )
    sb_full_content = sb_model.value + sb_model_data
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def base_extents(vertices):
    x = []
    y = []
    for vert in vertices:
        if vert.z == 0:
            x.append(vert.x)
            y.append(vert.y)
    return min(x), min(y), max(x), max(y)

def clamp_verts_min(vertices, min_x):
    for i, vert in enumerate(vertices):
        if vert.x < min_x:
            vertices[i] = vert._replace(x=min_x)

def clamp_verts_max(vertices, max_x):
    for i, vert in enumerate(vertices):
        if vert.x > max_x:
            vertices[i] = vert._replace(x=max_x)


def print_model_info(model, data):
    model_data = myth_headers.content(data)
    permutations = model_permutations(model, model_data)
    for p in permutations:
        print(p.collection_reference_permutation, p.views)

    vertex_flags = model_vertex_flags(model, model_data)
    print('vertex_flags', vertex_flags)

    mesh_cells = model_mesh_cells(model, model_data)
    print('i    | x   | y   | flags')
    for i, c in enumerate(mesh_cells):
        print(f'{i:<4} | {c.x:<3} | {c.y:<3} | {c.flags:<3}')

def parse_geom(game_version, data):
    fmt = GeomFmtTFL if game_version == 1 else GeomFmt
    return myth_headers.parse_tag(fmt, data)

def tfl2sb_geom(tfl_header, geom_data):
    # Parse TFL data straight into SB format, it's a strict subset,
    # so we just need to make sure we add the data at the end and adjust the offset
    geom = myth_headers.parse_tag_content(GeomFmt, geom_data)

    xx = []
    yy = []
    zz = []
    vertices = geom_vertices(geom, geom_data)
    for vert in vertices:
        xx.append(vert.x)
        yy.append(vert.y)
        zz.append(vert.z)


    data_offset = geom._data_size()
    sb_geom = geom._replace_raw(
        data_offset=data_offset,
        center_z=0,
        bounds_min_x=codec.World(min(xx)),
        bounds_min_y=codec.World(min(yy)),
        bounds_min_z=codec.World(min(zz)),
        bounds_max_x=codec.World(max(xx)),
        bounds_max_y=codec.World(max(yy)),
        bounds_max_z=codec.World(max(zz)),
    )

    sb_full_content = sb_geom.value + geom_data[geom.data_offset:]
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def fix_model_views(
    model_header, geom, geom_data, model, model_data, coll_head, coll_data
):
    permutations = model_permutations(model, model_data)
    materials = geom_materials(geom, geom_data)
    for perm_idx, perm in enumerate(permutations):
        for mat_idx, mat in enumerate(materials):
            seqs = myth_collection.parse_sequences(coll_data, coll_head)
            if mat.sequence_index > len(seqs) - 1:
                continue

            sequence = seqs[mat.sequence_index]
            md = sequence['metadata']
            original_view = perm.views[mat_idx]
            if original_view > -1 and original_view >= md.number_of_views:
                perm.views[mat_idx] = original_view % md.number_of_views
                if DEBUG:
                    print(f'FIX_MODEL_VIEWS {model_header.tag_id} [{model_header.name}] perm={perm_idx} material={mat_idx} view_count={md.number_of_views} {original_view} -> {perm.views[mat_idx]}')


    permutations_start = model.data_offset + model.permutations_offset
    permutations_end = permutations_start + model.permutations_size
    model_data[permutations_start:permutations_end] = permutations.value

def fix_tfl_model(geom, geom_data, model, model_data):
    split_count = 0
    # Do three passes to cover potentially all three sides of an existing triangle
    for i in range(3):
        (geom, geom_data, model, model_data, split_count) = fix_tfl_model_pass(
            geom, geom_data, model, model_data, split_count
        )

    return (geom, geom_data, model, model_data, split_count)

def fix_tfl_model_pass(geom, geom_data, model, model_data, split_count):
    vertex_flags = model_vertex_flags(model, model_data)
    surfaces = geom_surfaces(geom, geom_data)
    vertices = geom_vertices(geom, geom_data)

    # Setup shared edge lookup
    edge_triangles = {}
    for surf_idx, surf in enumerate(surfaces):
        for edge in range(3):
            a, b = surface_corners(surf, edge)
            tri_edge = (a.vertex_index, b.vertex_index)
            if tri_edge not in edge_triangles:
                edge_triangles[tri_edge] = []
            edge_triangles[tri_edge].append(surf_idx)

    # Now check each edge
    for surf_idx, surf in enumerate(surfaces):
        edge_to_split = None
        for edge in range(3):
            a, b = surface_corners(surf, edge)

            # Skip any edges that are shared by multiple triangles
            if len(edge_triangles.get((a.vertex_index, b.vertex_index), [])) != 1:
                continue

            # Do both corners deform the mesh
            if (
                ModelVertexFlags.DEFORMS_MESH in ModelVertexFlags(vertex_flags[a.vertex_index]) and
                ModelVertexFlags.DEFORMS_MESH in ModelVertexFlags(vertex_flags[b.vertex_index])
            ):
                av = vertices[a.vertex_index]
                bv = vertices[b.vertex_index]
                delta_x = abs(av.x - bv.x)
                delta_y = abs(av.y - bv.y)
                split_x = delta_x == codec.WORLD_POINT_SF_TFL
                split_y = delta_y == codec.WORLD_POINT_SF_TFL

                if split_x or split_y:
                    edge_to_split = edge
                    split_count += 1

        try:
            if edge_to_split is not None:
                (geom, geom_data, model, model_data) = split_surface(
                    geom, geom_data, model, model_data, surf_idx, edge_to_split
                )
        except SplitSurfaceException as exc:
            print(exc)
            return

    return (geom, geom_data, model, model_data, split_count)

def surface_corners(surf, edge):
    return (
        surf.corners[edge],
        surf.corners[(edge + 1) % 3]
    )

def get_split_vertex(vertices, surface, edge):
    a, b = surface_corners(surface, edge)
    va = vertices[a.vertex_index]
    vb = vertices[b.vertex_index]

    vertex = codec.input_codec(GeomVertexFmt)(
        x=int((va.x + vb.x) / 2),
        y=int((va.y + vb.y) / 2),
        z=int((va.z + vb.z) / 2),
    )
    return vertex

def get_vertex_index(vert, vertices):
    for i, v in enumerate(vertices):
        if v.x == vert.x and v.y == vert.y and v.z == vert.z:
            return i
    return -1

class SplitSurfaceException(Exception):
    pass

def split_surface(geom, geom_data, model, model_data, surf_idx, edge):
    vertex_flags = model_vertex_flags(model, model_data)
    vertices = geom_vertices(geom, geom_data)
    surfaces = geom_surfaces(geom, geom_data)

    if len(surfaces) >= MAXIMUM_SURFACES_PER_GEOMETRY:
        raise SplitSurfaceException('max surfaces exceeded')

    surface = surfaces[surf_idx]
    cornerA, cornerB = surface_corners(surface, edge)

    new_vert = get_split_vertex(vertices, surface, edge)
    vert_index = get_vertex_index(new_vert, vertices)
    new_vertex_flags = vertex_flags.value
    new_vertices_data = vertices.value
    new_vertex_count = len(vertices)
    if vert_index == -1:
        if new_vertex_count >= MAXIMUM_VERTICES_PER_GEOMETRY:
            raise SplitSurfaceException('max vertices exceeded')
        new_vertex_flags += vertex_flags.item_encode(vertex_flags[cornerA.vertex_index])
        new_vertices_data += new_vert.value
        vert_index = new_vertex_count
        new_vertex_count += 1

    # Split interpolants
    sum1 = cornerA.interpolant1.value + cornerB.interpolant1.value
    sum2 = cornerA.interpolant2.value + cornerB.interpolant2.value
    split_interpolant1 = int(sum1 / 2)
    split_interpolant2 = int(sum2 / 2)

    # Create new corner
    new_corner = codec.input_codec(GeomCornerFmt)(
        interpolant1=split_interpolant1,
        interpolant2=split_interpolant2,
        vertex_index=vert_index,
        encoded_normal=cornerA.encoded_normal
    )

    # Create a new surface from the existing one
    # Replace cornerB with the new corner on the new surface
    new_surf_corners = bytearray()
    for i, c in enumerate(surface.corners):
        if i == (edge + 1) % 3:
            new_surf_corners += new_corner.value
        else:    
            new_surf_corners += c.value
    new_surf = surface._replace_raw(
        corners=GeomCornerList(bytes(new_surf_corners))
    )

    # Replace cornerA with the new corner on the the existing surface
    surf_corners = bytearray()
    for i, c in enumerate(surface.corners):
        if i == edge:
            surf_corners += new_corner.value
        else:    
            surf_corners += c.value

    # Rebuild the surfaces list
    new_surfaces = bytearray()
    for i, s in enumerate(surfaces):
        if i == surf_idx:
            # Replace the modified existing surface
            new_surfaces += s._replace_raw(
                corners=GeomCornerList(bytes(surf_corners))
            ).value
        else:
            new_surfaces += s.value
    # Add the new surface
    new_surfaces_data = bytes(new_surfaces) + new_surf.value
    new_surface_count = geom.surface_count + 1
    
    # Rewrite model data
    new_model_values = bytearray()

    # Rewrite
    geometry_vertex_size = len(new_vertex_flags)
    new_model_values += new_vertex_flags

    # Get new offset
    permutations_offset = len(new_model_values)
    # Get unchanged existing data
    permutations_start = model.data_offset + model.permutations_offset
    permutations_end = permutations_start + model.permutations_size
    permutations_data = model_data[permutations_start:permutations_end]
    new_model_values += permutations_data

    # Get new offset
    mesh_cell_offset = len(new_model_values)
    # Get unchanged existing data
    mesh_cell_start = model.data_offset + model.mesh_cell_offset
    mesh_cell_end = mesh_cell_start + model.mesh_cell_size
    mesh_cell_data = model_data[mesh_cell_start:mesh_cell_end]
    new_model_values += mesh_cell_data

    new_model = model._replace_raw(
        vertex_flags_count=new_vertex_count,
        geometry_vertex_size=geometry_vertex_size,
        permutations_offset=permutations_offset,
        mesh_cell_offset=mesh_cell_offset,
        data_offset=model._data_size(),
        data_size=len(new_model_values)
    )
    new_model_data = new_model.value + bytes(new_model_values)

    # Rewrite geom data
    new_geom_values = bytearray()

    # Unchanged
    materials_start = geom.data_offset + geom.materials_offset
    materials_end = materials_start + geom.materials_size
    materials_data = geom_data[materials_start:materials_end]
    new_geom_values += materials_data

    # Rewrite
    vertex_offset = len(new_geom_values)
    vertex_size = len(new_vertices_data)
    new_geom_values += new_vertices_data

    # Rewrite
    surface_offset = len(new_geom_values)
    surface_size = len(new_surfaces_data)
    new_geom_values += new_surfaces_data

    # Unchanged - except offset
    dependency_offset = len(new_geom_values)
    dependency_start = geom.data_offset + geom.dependency_offset
    dependency_end = dependency_start + geom.dependency_size
    dependency_data = geom_data[dependency_start:dependency_end]
    new_geom_values += dependency_data

    new_geom = geom._replace_raw(
        vertex_count=new_vertex_count,
        vertex_offset=vertex_offset,
        vertex_size=vertex_size,
        surface_count=new_surface_count,
        surface_offset=surface_offset,
        surface_size=surface_size,
        dependency_offset=dependency_offset,
        data_size=len(new_geom_values)
    )
    new_geom_data = new_geom.value + bytes(new_geom_values)

    return (new_geom, new_geom_data, new_model, new_model_data)

def geom_materials(geom, geom_data):
    return codec.list_codec(
        geom.material_count,
        GeomMaterialFmt
    )(geom_data, offset=geom.data_offset + geom.materials_offset)

def geom_vertices(geom, geom_data):
    return codec.list_codec(
        geom.vertex_count,
        GeomVertexFmt
    )(geom_data, offset=geom.data_offset + geom.vertex_offset)

def geom_surfaces(geom, geom_data):
    return codec.list_codec(
        geom.surface_count,
        GeomSurfaceFmt
    )(geom_data, offset=geom.data_offset + geom.surface_offset)

def model_vertex_flags(model, model_data):
    return codec.list_pack(
        'ModelVertexFlags', model.vertex_flags_count, '>L',
        offset=model.data_offset + model.geometry_vertex_offset
    )(model_data)

def model_permutations(model, model_data):
    return codec.list_codec(
        model.permutation_count,
        ModelPermutationFmt
    )(model_data, offset=model.data_offset + model.permutations_offset)

def model_mesh_cells(model, model_data):
    return codec.list_codec(
        model.mesh_cell_count,
        ModelMeshCellFmt
    )(model_data, offset=model.data_offset + model.mesh_cell_offset)

def print_geom_info(geom, data):
    geom_data = myth_headers.content(data)
    
    materials = geom_materials(geom, geom_data)
    for mi, mat in enumerate(materials):
        print(mi, mat)

    for si, surf in enumerate(geom_surfaces(geom, geom_data)):
        print(si, surf)

    for vi, vert in enumerate(geom_vertices(geom, geom_data)):
        print(vi, vert)

def parse_anim(data):
    return myth_headers.parse_tag(AnimFmt, data)
