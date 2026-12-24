#!/usr/bin/env python3
from collections import OrderedDict
import enum
import functools
import hashlib
import json
import math
import os
import struct
import tag2png

import codec
import myth_headers
import loadtags
import utils
import myth_tags
import myth_collection
import myth_object
import myth_model
import mesh_normals

DEBUG = (os.environ.get('DEBUG') == '1')
DEBUG_ACTIONS = (os.environ.get('DEBUG_ACTIONS') == '1')
DEBUG_MARKERS = (os.environ.get('DEBUG_MARKERS') == '1')
FIX_INVIS_OBS = (os.environ.get('FIX_INVIS_OBS') == '1')
STOCK = (os.environ.get('STOCK') == '1')

MESH_HEADER_SIZE = 1024
ACTION_HEAD_SIZE = 64
SUBMESH_SIZE_SB = 32
SUBMESH_SIZE_TFL = 16
SUBMESH_CELL_TEXTURE_WIDTH_SB = 8
SUBMESH_CELL_TEXTURE_WIDTH_TFL = 16
SUBMESH_TEXTURE_WIDTH = 256

class MeshCellTerrain(enum.Enum):
    MEDIA_DWARF_DEPTH = 0
    MEDIA_HUMAN_DEPTH = enum.auto()
    MEDIA_GIANT_DEPTH = enum.auto()
    MEDIA_DEEP = enum.auto()
    SLOPED = enum.auto()
    STEEP = enum.auto()
    GRASS = enum.auto()
    DESERT = enum.auto()
    ROCKY = enum.auto()
    MARSH = enum.auto()
    SNOW = enum.auto()
    FOREST = enum.auto()
    LOATHING_SPECIAL = enum.auto()
    UNUSED = enum.auto()
    WALKING_IMPASSABLE = enum.auto()
    FLYING_IMPASSABLE = enum.auto()

MeshCellTerrainColors = {
    MeshCellTerrain.MEDIA_DWARF_DEPTH: (255,255,0),
    MeshCellTerrain.MEDIA_HUMAN_DEPTH: (255,165,0),
    MeshCellTerrain.MEDIA_GIANT_DEPTH: (255,0,0),
    MeshCellTerrain.MEDIA_DEEP: (128,0,128),
    MeshCellTerrain.SLOPED: (100,100,100),
    MeshCellTerrain.STEEP: (255,192,203),
    MeshCellTerrain.GRASS: (255,255,255, 0),
    MeshCellTerrain.DESERT: (245,245,150),
    MeshCellTerrain.ROCKY: (200,200,200),
    MeshCellTerrain.MARSH: (215,175,135),
    MeshCellTerrain.SNOW: (200,230,250),
    MeshCellTerrain.FOREST: (100,200,100),
    MeshCellTerrain.LOATHING_SPECIAL: (0,255,255),
    MeshCellTerrain.UNUSED: (255,0,255),
    MeshCellTerrain.WALKING_IMPASSABLE: (0,0,255),
    MeshCellTerrain.FLYING_IMPASSABLE: (0,0,0),
}

def is_media_terrain(terrain):
    return terrain in [
        MeshCellTerrain.MEDIA_DWARF_DEPTH,
        MeshCellTerrain.MEDIA_HUMAN_DEPTH,
        MeshCellTerrain.MEDIA_GIANT_DEPTH,
        MeshCellTerrain.MEDIA_DEEP,
    ]

class MeshCellFlag(enum.Flag, boundary=enum.CONFORM):
    VERTEX_IS_MEDIA = enum.auto()
    CELL_WAS_OR_IS_ON_FIRE = enum.auto()
    VERTEX_IS_ANIMATED_MEDIA = enum.auto()
    CELL_TRIANGLE0_IS_MEDIA = enum.auto()
    CELL_TRIANGLE1_IS_MEDIA = enum.auto()
    CELL_HAS_REFLECTION = enum.auto()
    CELL_IS_NOT_RENDERED = enum.auto()

class MeshCellFlagTFL(enum.Flag, boundary=enum.CONFORM):
    VERTEX_IS_MEDIA = enum.auto()
    CELL_IS_ON_FIRE = enum.auto()
    VERTEX_IS_ANIMATED_MEDIA = enum.auto()
    CELL_IS_PARTIALLY_MEDIA = enum.auto()
    CELL_IS_WHOLLY_MEDIA = enum.auto()
    CELL_HAS_REFLECTION = enum.auto()
    CELL_IS_NOT_RENDERED = enum.auto()
    CELL_HAS_MODEL = enum.auto()

def decode_cell_terrain(byte):
    return (
        MeshCellTerrain((byte >> 4) & 0x0F),
        MeshCellTerrain(byte & 0x0F)
    )

def encode_cell_terrain(cell_terrain):
    return (cell_terrain[0].value << 4) | cell_terrain[1].value


MeshCellFmt = ('MeshCell', [
    ('h', 'height', codec.World),
    ('B', 'normal0'),
    ('B', 'normal1'),
    ('B', 'flags', MeshCellFlag),
    ('B', 'terrain_type', decode_cell_terrain, encode_cell_terrain),
    ('H', 'first_object_index'),
    ('h', 'media_height', codec.World),
    ('h', 'model_index'),
])

MeshCellFmtTFL = ('MeshCell', [
    ('h', 'height', codec.World),
    ('b', 'normal0'),
    ('b', 'normal1'),
    ('B', 'flags', MeshCellFlagTFL),
    ('B', 'terrain_type', decode_cell_terrain, encode_cell_terrain),
    ('H', 'first_object_index'),
])

# 887E <- action_id
# 0000 <- expiration_mode
# 61636C69 <- action_type
# 0000 0001 <- flags
# 0000 0000 <- trigger_time_lower_bound
# 0000 0000 <- trigger_time_delta
# 0002 <- num_params
# 002C <- size
# 0000 320C <- offset
# 0000 <- indent
# unused
# 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0000

class ActionExpiration(enum.Enum):
    TRIGGER = 0
    EXECUTION = enum.auto()
    SUCCESSFUL_EXECUTION = enum.auto()
    NEVER = enum.auto()
    FAILED_EXECUTION = enum.auto()

class ActionFlag(enum.Flag):
    INITIALLY_ACTIVE = enum.auto()
    ACTIVATES_ONLY_ONCE = enum.auto()
    NO_INITIAL_DELAY = enum.auto()
    ONLY_INITIAL_DELAY = enum.auto()
    DELETED_ON_DEACTIVATION = enum.auto()

ActionHeadFmt = ('ActionHead', [
    ('H', 'id'),
    ('H', 'expiration_mode', ActionExpiration),
    ('4s', 'type', codec.decode_string_none, codec.encode_string_none),
    ('L', 'flags', ActionFlag),
    ('L', 'trigger_time_lower_bound', codec.TIME_SF),
    ('L', 'trigger_time_delta', codec.TIME_SF),
    ('H', 'num_params'),
    ('H', 'size'),
    ('L', 'offset'),
    ('H', 'indent'),
    ('34x', None),
])

class MeshFlags(enum.Flag, boundary=enum.CONFORM):
    BODY_COUNT = enum.auto()
    STEAL_THE_BACON = enum.auto()
    LAST_MAN_ON_THE_HILL = enum.auto()
    SCAVENGER_HUNT = enum.auto()
    FLAG_RALLY = enum.auto()
    CAPTURE_THE_FLAG = enum.auto()
    BALLS_ON_PARADE = enum.auto()
    TERRITORIES = enum.auto()
    CAPTURES = enum.auto()
    KING_OF_THE_HILL = enum.auto()
    STAMPEDE = enum.auto()
    ASSASSIN = enum.auto()
    HUNTING = enum.auto()
    CUSTOM = enum.auto()
    KING_OF_THE_HILL_TFL = enum.auto() # Currently non functional?
    KING_OF_THE_MAP = enum.auto() # Currently non functional?
    SINGLE_PLAYER_MAP = enum.auto()
    SUPPORTS_UNIT_TRADING = enum.auto()
    SUPPORTS_VETERANS = enum.auto()
    HAS_LIMITED_TERRAIN_VISIBILITY = enum.auto()
    IS_COMPLETE = enum.auto()
    CAN_BE_USED_BY_DEMO = enum.auto()
    LEAVES_OVERHEAD_MAP_CLOSED = enum.auto()
    IS_TRAINING_MAP = enum.auto()
    CAN_CATCH_FIRE = enum.auto()
    HAS_CEILING = enum.auto()
    HAS_TERRAIN_FOLLOWING_CAMERA = enum.auto()
    OVERHEAD_MAP_DOESNT_SCROLL = enum.auto()
    MODELS_DONT_LIMIT_RENDERING = enum.auto()
    USES_ANTICLUMP = enum.auto()
    USES_VTFL = enum.auto()
    REQUIRES_PLUGIN = enum.auto()

class MeshFlagsTFL(enum.Flag, boundary=enum.CONFORM):
    BODY_COUNT = enum.auto()
    STEAL_THE_BACON = enum.auto()
    LAST_MAN_ON_THE_HILL = enum.auto()
    SCAVENGER_HUNT = enum.auto()
    FLAG_RALLY = enum.auto()
    CAPTURE_THE_FLAG = enum.auto()
    BALLS_ON_PARADE = enum.auto()
    TERRITORIES = enum.auto()
    CAPTURES = enum.auto()
    KING_OF_THE_HILL = enum.auto()
    STAMPEDE = enum.auto()
    CUSTOM = enum.auto()
    UNUSED1 = enum.auto()
    UNUSED2 = enum.auto()
    UNUSED3 = enum.auto()
    UNUSED4 = enum.auto()
    SINGLE_PLAYER_MAP = enum.auto()
    SUPPORTS_UNIT_TRADING = enum.auto()
    SUPPORTS_VETERANS = enum.auto()
    HAS_LIMITED_TERRAIN_VISIBILITY = enum.auto()
    IS_COMPLETE = enum.auto()
    CAN_CATCH_FIRE = enum.auto()
    LEAVES_OVERHEAD_MAP_CLOSED = enum.auto()

# Up to stampede is shared
SHARED_MESH_FLAG_MASK = ((1 << 11) - 1)

class ExtraFlags(enum.Flag):
    LAST_LEVEL = enum.auto()
    PREGAME_CUTSCENE_BEFORE_NARRATION = enum.auto()
    PREGAME_CUTSCENE_AFTER_NARRATION = enum.auto()
    SECRET_LEVEL = enum.auto()

MeshHeaderFmt = ('MeshHeader', [
    ('4s', 'landscape_collection_tag'),
    ('4s', 'media_tag'),
    ('H', 'submesh_width'),
    ('H', 'submesh_height'),
    ('L', 'mesh_offset'),
    ('L', 'mesh_size'),
    ('4x', None), # runtime: mesh_ptr
    ('L', 'data_offset'),
    ('L', 'data_size'),
    ('4x', None), # runtime: data_ptr
    ('L', 'marker_palette_entries'),
    ('L', 'marker_palette_offset'),
    ('L', 'marker_palette_size'),
    ('4x', None), # runtime: marker_palette_ptr
    ('L', 'marker_count'),
    ('L', 'markers_offset'),
    ('L', 'markers_size'),
    ('4x', None), # runtime: markers_ptr
    ('4s', 'mesh_lighting_tag'),
    ('4s', 'connector_tag'),
    ('L', 'flags', MeshFlags),
    ('4s', 'particle_system_tag'),
    ('L', 'team_count'),
    ('h', 'dark_fraction', codec.ShortFixed),
    ('h', 'light_fraction', codec.ShortFixed),
    ('8s', 'dark_color', codec.Color),
    ('8s', 'light_color', codec.Color),
    ('l', 'transition_point', codec.Fixed),
    ('h', 'ceiling_height'),
    ('B', 'min_vtfl_version'),
    ('B', 'max_vtfl_version'),
    # edge_of_mesh_buffer_zones
    ('h', 'mesh_edge_top'),
    ('h', 'mesh_edge_left'),
    ('h', 'mesh_edge_bottom'),
    ('h', 'mesh_edge_right'),
    ('4s', 'global_ambient_sound_tag'),
    ('L', 'map_action_count'),
    ('L', 'map_actions_offset'),
    ('L', 'map_action_buffer_size'),
    ('4s', 'map_description_string_list_tag'),
    ('4s', 'postgame_collection_tag'),
    ('4s', 'pregame_collection_tag'),
    ('4s', 'overhead_map_collection_tag'),
    ('4s', 'next_mesh'),
    ('4s', 'next_mesh_alternate'),
    ('4s', 'cutscene_tag_pregame'),
    ('4s', 'cutscene_tag_success'),
    ('4s', 'cutscene_tag_failure'),
    ('4s', 'pregame_storyline_tag'),
    ('4s', 'storyline_string_tags_2'),
    ('4s', 'storyline_string_tags_3'),
    ('4s', 'storyline_string_tags_4'),
    ('L', 'media_coverage_region_offset'),
    ('L', 'media_coverage_region_size'),
    ('4x', None), # runtime: media_coverage_region_ptr
    ('L', 'mesh_LOD_data_offset'),
    ('L', 'mesh_LOD_data_size'),
    ('4x', None), # runtime: mesh_LOD_data_ptr
    ('8s', 'global_tint_color', codec.Color),
    ('h', 'global_tint_fraction'),
    ('H', 'pad'),
    ('4s', 'wind_tag'),
    ('4s', 'screen_collection_tags_1'),
    ('4s', 'screen_collection_tags_2'),
    ('4s', 'screen_collection_tags_3'),
    ('8s', 'blood_color', codec.Color),
    ('4s', 'picture_caption_string_list_tag'),
    ('4s', 'narration_sound_tag'),
    ('4s', 'win_ambient_sound_tag'),
    ('4s', 'loss_ambient_sound_tag'),
    ('l', 'reverb_environment'),
    ('f', 'reverb_volume'),
    ('f', 'reverb_decay_time'),
    ('f', 'reverb_damping'),
    ('L', 'connector_count'),
    ('l', 'connectors_offset'),
    ('L', 'connectors_size'),
    ('4x', None), # runtime: connectors_ptr
    ('64s', 'cutscene_file_pregame', codec.String),
    ('64s', 'cutscene_file_success', codec.String),
    ('64s', 'cutscene_file_failure', codec.String),
    ('4s', 'hints_string_list_tag'),
    ('8s', 'fog_color', codec.Color),
    ('f', 'fog_density'),
    ('4s', 'difficulty_level_override_string_list_tag'),
    ('4s', 'team_names_override_string_list_tag'),
    ('32s', 'plugin_name'),
    ('L', 'extra_flags', ExtraFlags),
    ('4s', 'win_narration_collection_tag'),
    ('4s', 'loss_narration_collection_tag'),
    ('4s', 'win_narration_storyline_tag_tag'),
    ('4s', 'loss_narration_storyline_tag'),
    ('4s', 'win_narration_caption_string_list_tag'),
    ('4s', 'loss_narration_caption_string_list_tag'),
    ('4s', 'win_narration_sound_tag'),
    ('4s', 'loss_narration_sound_tag'),
    ('f', 'minimum_zoom_factor'),
    ('406x', None), # unused

    # runtime data - not valid on disk
    ('2x', None), # connector_type;
    ('2x', None), # map_description_string_index;
    ('2x', None), # overhead_map_collection_index;
    ('2x', None), # landscape_collection_index;
    ('2x', None), # global_ambient_sound_index;
    ('2x', None), # media_type;
    ('2x', None), # hints_string_list_index;

    ('4s', 'editor_data_cookie'),
    ('L', 'editor_data_size'),
    ('L', 'editor_data_offset'),
    ('4x', None), # editor_data_unused
])

MeshHeaderFmtTFL = ('MeshHeader', [
    ('4s', 'landscape_collection_tag'),
    ('4s', 'media_tag'),
    ('H', 'submesh_width'),
    ('H', 'submesh_height'),
    ('L', 'mesh_offset'),
    ('L', 'mesh_size'),
    ('4x', None), # runtime: mesh_ptr
    ('L', 'data_offset'),
    ('L', 'data_size'),
    ('4x', None), # runtime: data_ptr
    ('L', 'marker_palette_entries'),
    ('L', 'marker_palette_offset'),
    ('L', 'marker_palette_size'),
    ('4x', None), # runtime: marker_palette_ptr
    ('L', 'marker_count'),
    ('L', 'markers_offset'),
    ('L', 'markers_size'),
    ('4x', None), # runtime: markers_ptr
    ('4s', 'mesh_lighting_tag'),
    ('4s', 'render_variables_tag'),
    ('L', 'flags', MeshFlagsTFL),
    ('4s', 'particle_system_tag'),
    ('L', 'team_count'),
    ('L', 'teams_offset'),
    ('L', 'teams_size'),
    ('4x', None), # runtime: teams_ptr
    ('L', 'annotation_count'),
    ('L', 'annotation_offset'),
    ('L', 'annotation_size'),
    ('4x', None), # runtime: annotations_ptr
    # edge_of_mesh_buffer_zones
    ('h', 'mesh_edge_top'),
    ('h', 'mesh_edge_left'),
    ('h', 'mesh_edge_bottom'),
    ('h', 'mesh_edge_right'),
    ('4s', 'global_ambient_sound_tag'),
    ('L', 'map_action_count'),
    ('L', 'map_actions_offset'),
    ('L', 'map_action_buffer_size'),
    ('4s', 'map_description_string_list_tag'),
    ('4s', 'postgame_collection_tag'),
    ('4s', 'pregame_collection_tag'),
    ('4s', 'overhead_map_collection_tag'),
    ('4s', 'next_mesh'),
    ('4s', 'next_mesh_alternate'),
    ('4s', 'cutscene_tag_pregame', codec.String),
    ('4s', 'cutscene_tag_success', codec.String),
    ('4s', 'cutscene_tag_failure', codec.String),
    ('4s', 'pregame_storyline_tag'),
    ('4s', 'storyline_string_tags_2'),
    ('4s', 'storyline_string_tags_3'),
    ('4s', 'storyline_string_tags_4'),
    ('L', 'media_coverage_region_offset'),
    ('L', 'media_coverage_region_size'),
    ('4x', None), # runtime: media_coverage_region_ptr
    ('L', 'mesh_LOD_data_offset'),
    ('L', 'mesh_LOD_data_size'),
    ('4x', None), # runtime: mesh_LOD_data_ptr
    ('8s', 'global_tint_color', codec.Color),
    ('h', 'global_tint_fraction'),
    ('H', 'pad'),
    ('4s', 'wind_tag'),
    ('4s', 'screen_collection_tags_1'),
    ('4s', 'screen_collection_tags_2'),
    ('4s', 'screen_collection_tags_3'),
    ('8s', 'blood_color', codec.Color),
    ('4s', 'picture_caption_string_list_tag'),
    ('4s', 'narration_sound_tag'),
    ('4s', 'win_ambient_sound_tag'),
    ('4s', 'loss_ambient_sound_tag'),

    ('730x', None),

    ('2x', None), # map_description_string_index
    ('2x', None), # overhead_map_collection_index
    ('2x', None), # landscape_collection_index
    ('2x', None), # global_ambient_sound_index
    ('2x', None), # media_type

    ('16s', 'editor_data'), # editor_data
])

# nested tags
# connector_tag       [conn] -> .256
# media_tag           [medi] -> core -> .256
# media_tag           [medi] -> lpgr -> .256/phys
# media_tag           [medi] -> prgr -> meef/soun/lpgr/proj
# particle_system_tag [part] -> core -> .256
# particle_system_tag [part] -> lpgr

# markers with nested tags
# MarkerType.SCENERY
#     [scen] -> core -> .256
#     [scen] -> proj
#     [scen] -> obje
#     [scen] -> lpgr
# MarkerType.UNIT
#     [unit] -> core -> .256
#     [unit] -> mons ->
#         lpgr
#         obje
#         prgr
#         proj
#         soun
#         stli
# MarkerType.AMBIENT_SOUND
#     [amso] -> soun
# MarkerType.MODEL
#     [mode] -> geom -> core -> .256
# MarkerType.PROJECTILE
#     [proj] ->
#         .256
#         arti
#         geom
#         ligh
#         lpgr
#         obje
#         prgr
#         proj
#         soun
#         unit
# MarkerType.LOCAL_PROJECTILE_GROUP
#     [lpgr] -> .256
#     [lpgr] -> phys
# MarkerType.ANIMATION
#     [anim] -> mode -> geom -> core -> .256
#     [anim] -> soun

class MarkerType(enum.Enum):
    OBSERVER = 0
    SCENERY = enum.auto()
    UNKNOWN_1 = enum.auto()
    UNIT = enum.auto()
    UNKNOWN_2 = enum.auto()
    AMBIENT_SOUND = enum.auto()
    MODEL = enum.auto()
    UNKNOWN_3 = enum.auto()
    UNKNOWN_4 = enum.auto()
    PROJECTILE = enum.auto()
    LOCAL_PROJECTILE_GROUP = enum.auto()
    ANIMATION = enum.auto()
Marker2Tag = {
    MarkerType.SCENERY: 'scen',
    MarkerType.UNIT: 'unit',
    MarkerType.AMBIENT_SOUND: 'amso',
    MarkerType.MODEL: 'mode',
    MarkerType.PROJECTILE: 'proj',
    MarkerType.LOCAL_PROJECTILE_GROUP: 'lpgr',
    MarkerType.ANIMATION: 'anim',
}
def param_id_marker(param_type, param_name):
    if param_type == ParamType.MONSTER_IDENTIFIER:
        return MarkerType.UNIT
    if param_type == ParamType.SOUND_SOURCE_IDENTIFIER:
        return MarkerType.AMBIENT_SOUND
    if param_type == ParamType.OBJECT_IDENTIFIER:
        return MarkerType.PROJECTILE
    if param_type == ParamType.MODEL_IDENTIFIER:
        return MarkerType.MODEL
    if param_type == ParamType.LOCAL_PROJECTILE_GROUP_IDENTIFIER:
        return MarkerType.LOCAL_PROJECTILE_GROUP
    if param_type == ParamType.MODEL_ANIMATION_IDENTIFIER:
        return MarkerType.ANIMATION

class MarkerPaletteFlag(enum.Flag, boundary=enum.CONFORM):
    UNCONTROLLABLE = enum.auto()
    MAY_BE_TRADED = enum.auto()
    MAY_USE_VETERANS = enum.auto()
    MUST_USE_VETERANS = enum.auto()
    AMBIENT_LIFE = enum.auto()
    HUNTED_CREATURE = enum.auto()
MarkerPalleteFlagInfo = {
    MarkerPaletteFlag.UNCONTROLLABLE: 'uncontrollable',
    MarkerPaletteFlag.MAY_BE_TRADED: 'can_trade',
    MarkerPaletteFlag.MAY_USE_VETERANS: 'can_vet',
    MarkerPaletteFlag.MUST_USE_VETERANS: 'must_vet',
    MarkerPaletteFlag.AMBIENT_LIFE: 'ambient',
    MarkerPaletteFlag.HUNTED_CREATURE: 'hunted',
}
def palette_flag_info(flag):
    return [info for f, info in MarkerPalleteFlagInfo.items() if f in flag]

class NetgameFlag(enum.Flag, boundary=enum.CONFORM):
    BODY_COUNT = enum.auto()
    STEAL_THE_BACON = enum.auto()
    LAST_MAN_ON_THE_HILL = enum.auto()
    SCAVENGER_HUNT = enum.auto()
    FLAG_RALLY = enum.auto()
    CAPTURE_THE_FLAG = enum.auto()
    BALLS_ON_PARADE = enum.auto()
    TERRITORIES = enum.auto()
    CAPTURES = enum.auto()
    KING_OF_THE_HILL = enum.auto()
    STAMPEDE = enum.auto()
    ASSASSIN = enum.auto()
    HUNTING = enum.auto()
    CUSTOM = enum.auto()
    KING_OF_THE_HILL_TFL = enum.auto()
    KING_OF_THE_MAP = enum.auto()
NetgameFlagInfo = OrderedDict({
    NetgameFlag.BODY_COUNT: 'bc',
    NetgameFlag.STEAL_THE_BACON: 'stb',
    NetgameFlag.LAST_MAN_ON_THE_HILL: 'lmoth',
    NetgameFlag.SCAVENGER_HUNT: 'scav',
    NetgameFlag.FLAG_RALLY: 'fr',
    NetgameFlag.CAPTURE_THE_FLAG: 'ctf',
    NetgameFlag.BALLS_ON_PARADE: 'balls',
    NetgameFlag.TERRITORIES: 'terries',
    NetgameFlag.CAPTURES: 'caps',
    NetgameFlag.KING_OF_THE_HILL: 'koth',
    NetgameFlag.STAMPEDE: 'stamp',
    NetgameFlag.ASSASSIN: 'ass',
    NetgameFlag.HUNTING: 'hunt',
    NetgameFlag.CUSTOM: 'custom',
    NetgameFlag.KING_OF_THE_HILL_TFL: 'koth_tfl',
    NetgameFlag.KING_OF_THE_MAP: 'kotm',
})
NetgameNames = OrderedDict({
    'bc': 'Body Count',
    'stb': 'Steal the Bacon',
    'lmoth': 'Last Man on the Hill',
    'scav': 'Scavenger Hunt',
    'fr': 'Flag Rally',
    'ctf': 'Capture the Flag',
    'balls': 'Balls on Parade',
    'terries': 'Territories',
    'caps': 'Captures',
    'koth': 'King of the Hill',
    'stamp': 'Stampede',
    'ass': 'Assassin',
    'hunt': 'Hunting',
    'custom': 'Custom',
    'koth_tfl': 'King of the Hill (TFL)',
    'kotm': 'King of the Map',
})

def netgame_scoring_key(scoring):
    return NetgameFlagInfo[utils.flag(NetgameFlag)(scoring)]

def netgame_scoring_name(scoring):
    return NetgameNames[netgame_scoring_key(scoring)]

def netgame_name(flag):
    return NetgameNames[NetgameFlagInfo[flag]]

def netgame_flag_info(flag):
    actual_flag = flag
    # These flags don't work, we just use the terries and koth_tfl values
    actual_flag &= ~(NetgameFlag.KING_OF_THE_MAP | NetgameFlag.KING_OF_THE_HILL_TFL)
    if NetgameFlag.TERRITORIES in flag:
        actual_flag |= NetgameFlag.KING_OF_THE_MAP
    if NetgameFlag.KING_OF_THE_HILL in flag:
        actual_flag |= NetgameFlag.KING_OF_THE_HILL_TFL

    if all([f in actual_flag for f in list(NetgameFlag)]):
        return ['all']
    else:
        return [info for f, info in NetgameFlagInfo.items() if f in actual_flag]

def enabled_netgames(mesh_header):
    netgames = [
        v for k, v in NetgameFlagInfo.items()
        if MeshFlags(k.value) in mesh_header.flags
    ]
    if 'koth' in netgames:
        netgames.append('koth_tfl')
    if 'terries' in netgames:
        netgames.append('kotm')
    return netgames

def normalise_position(game_version, mesh_header, position):
    norm = list(position)
    width, height = mesh_dimensions(game_version, mesh_header)
    norm[0] = width-norm[0]
    return [float(p) for p in norm]

def mesh_dimensions(game_version, mesh_header):
    submesh_size = SUBMESH_SIZE_TFL if game_version == 1 else SUBMESH_SIZE_SB
    return (
        mesh_header.submesh_width * submesh_size,
        mesh_header.submesh_height * submesh_size
    )

def mesh_cell_count(game_version, mesh_header):
    (w, h) = mesh_dimensions(game_version, mesh_header)
    return w * h

def netgame_location_type(game_type, title_case=False):
    target = 'Target'
    if game_type in ['lmoth', 'fr', 'ctf', 'terries', 'koth', 'stamp', 'koth_tfl', 'kotm']:
        target = 'Flag'
    if game_type in ['stb', 'scav', 'balls', 'caps']:
        target = 'Ball'
    if not title_case:
        target = target.lower()
    return target

INTERESTING_PROJECTILES = {
    'wipp': 'Pus',
    'arfa': 'Flaming Arrow',
    'jomr': 'Root',
}

def proj_type(tag_id, title_case=False):
    proj = INTERESTING_PROJECTILES.get(tag_id)
    if proj:
        if not title_case:
            proj = proj.lower()
        return proj

def netgame_locations(game_version, mesh_header, game_type, palette, tags, data_map):
    items = []
    if MarkerType.OBSERVER in palette:
        for observer in palette[MarkerType.OBSERVER]:
            for marker_id, marker in observer['markers'].items():
                items.append({
                    'observer': True,
                    'team': observer['team_index'],
                    'position': normalise_position(game_version, mesh_header, marker['pos']),
                })
    if MarkerType.PROJECTILE in palette:
        for proj in palette[MarkerType.PROJECTILE]:
            projectile = proj_type(proj['tag'])
            if projectile:
                for marker_id, marker in proj['markers'].items():
                    items.append({
                        'projectile': True,
                        'type': projectile,
                        'team': None,
                        'min_difficulty': marker['min_difficulty'],
                        'position': normalise_position(game_version, mesh_header, marker['pos']),
                    })
    if MarkerType.SCENERY in palette:
        for scenery in palette[MarkerType.SCENERY]:
            tag_id = scenery['tag']
            (location, tag_header, tag_data) = loadtags.get_tag_info(tags, data_map, 'scen', tag_id)
            scen_tag = myth_tags.parse_scenery(game_version, tag_data) if tag_data else None
            if scen_tag:
                scen_game_types = netgame_flag_info(scenery['netgame_flags'])
                gt = game_type
                if gt == 'kotm':
                    gt = 'terries'
                if gt == 'koth_tfl':
                    gt = 'koth'
                if 'all' in scen_game_types or gt in scen_game_types:
                    for marker_id, marker in scenery['markers'].items():
                        scen_tag_info = myth_tags.scen_netgame_info(scen_tag)
                        if scen_tag_info:
                            scoring_type, flag_number = scen_tag_info
                            scoring_key = netgame_scoring_key(scoring_type)
                            if scoring_key == gt:
                                items.append({
                                    'target': True,
                                    'type': netgame_location_type(gt),
                                    'flag_number': flag_number if flag_number > 0 else None,
                                    'team': scenery['team_index'] if scenery['team_index'] >= 0 else None,
                                    'neutral': scenery['team_index'] < 0,
                                    'position': normalise_position(
                                        game_version, mesh_header, marker['pos']
                                    ),
                                })
    return items

class MarkerFlag(enum.Flag):
    IS_INVISIBLE = enum.auto()
    IS_STONE = enum.auto()
    DETONATES_IMMEDIATELY = enum.auto()
    IS_INVISIBLE_OBSERVER = enum.auto()
    IS_NETGAME_TARGET = enum.auto()
    RESPAWNS = enum.auto()
    MANUAL_RESPAWN = enum.auto()
    REMEMBERS_LOCATION = enum.auto()
    USES_MONSTER_ENTRANCE = enum.auto()
MarkerFlagInfo = {
    MarkerFlag.IS_INVISIBLE: 'invis',
    MarkerFlag.IS_STONE: 'stone',
    MarkerFlag.DETONATES_IMMEDIATELY: 'detonates',
    MarkerFlag.IS_INVISIBLE_OBSERVER: 'invis_obs',
    MarkerFlag.IS_NETGAME_TARGET: 'netgame_targ',
    MarkerFlag.RESPAWNS: 'respawns',
    MarkerFlag.MANUAL_RESPAWN: 'respawns_manual',
    MarkerFlag.REMEMBERS_LOCATION: 'respawns_at_death_loc',
    MarkerFlag.USES_MONSTER_ENTRANCE: 'monster_entrance',
}
def marker_flag_info(flag):
    return [info for f, info in MarkerFlagInfo.items() if f in flag]

# 00000000 0003 0002 28DD(10461) 0000 0000BC4A(48202) 00008CB9(36025) 000005B7(1463)
#                    m_id           posx            posy            posz
# [8x00] 0000(00000) 0000 0000 [20x00] 0000        06EA(i=1770) 7916(30998)
#        yaw angle (/182.05)           player_idx  data_idx       data_id
MarkerHeadFmt = ('MarkerHead', [
    ('L', 'flags', MarkerFlag),
    ('H', 'type', MarkerType),
    ('H', 'palette_index'),
    ('H', 'id'),
    ('H', 'min_difficulty'),
    ('L', 'pos_x', codec.World),
    ('L', 'pos_y', codec.World),
    ('l', 'pos_z', codec.World),
    ('H', 'velocity_i', codec.World),
    ('H', 'velocity_j', codec.World),
    ('H', 'velocity_k', codec.World),
    ('H', 'height', codec.World),
    ('H', 'yaw', codec.Angle),
    ('H', 'pitch', codec.Angle),
    ('16s', 'user_data'),
    ('6x', None),
    ('6x', None),
])

# type flag tag             team pad  netgame_flags unused_flags  unused                   runtime
# 0003 0004 64776172 [dwar] 0000 0000 0000          FFFF          0000 0000 0000 0000 0000 0000 0002  0000
MarkerPaletteEntryFmt = ('MarkerPaletteEntry', [
    ('H', 'type', MarkerType),
    ('H', 'flags', MarkerPaletteFlag),
    ('4s', 'marker_tag'),
    ('h', 'team_index'),
    ('2x', None),
    ('L', 'netgame_flags', NetgameFlag),
    ('10x', None),
    ('6x', None),
])

class ParamType(enum.Enum):
    FLAG = 0
    STRING = enum.auto()
    MONSTER_IDENTIFIER = enum.auto()
    ACTION_IDENTIFIER = enum.auto()
    ANGLE = enum.auto()
    INTEGER = enum.auto()
    WORLD_DISTANCE = enum.auto()
    FIELD_NAME = enum.auto()
    FIXED = enum.auto()
    PROJECTILE_GROUP = enum.auto()
    STRING_LIST = enum.auto()
    SOUND = enum.auto()
    # The following need to be converted for TFL
    PROJECTILE = enum.auto() # SB only
    WORLD_POINT_2D = enum.auto()
    WORLD_RECTANGLE_2D = enum.auto()
    OBJECT_IDENTIFIER = enum.auto()
    MODEL_IDENTIFIER = enum.auto()
    SOUND_SOURCE_IDENTIFIER = enum.auto()
    WORLD_POINT_3D = enum.auto()
    LOCAL_PROJECTILE_GROUP_IDENTIFIER = enum.auto()
    MODEL_ANIMATION_IDENTIFIER = enum.auto() # SB only

def parse_param_type(game_version, value):
    if game_version == 1 and value >= ParamType.PROJECTILE.value:
        value += 1
    return ParamType(value)

def encode_param_type(game_version, type):
    value = type.value
    if game_version == 1 and value >= ParamType.PROJECTILE.value:
        value -= 1
    return value

Difficulty = [
    'Timid',
    'Simple',
    'Normal',
    'Heroic',
    'Legendary',
]

def difficulty(diff):
    if diff > -1 and diff < len(Difficulty):
        return Difficulty[diff]
    print('Invalid difficulty', diff)
    return Difficulty[0]

def align(align_bytes, value):
    return (value + (align_bytes-1)) & (align_bytes * -1)

def parse_header(data):
    return myth_headers.parse_tag(MeshHeaderFmt, data)

def parse_header_version(game_version, data):
    return myth_headers.parse_tag(MeshHeaderFmtTFL if game_version == 1 else MeshHeaderFmt, data)

def required_plugin(mesh_header):
    if MeshFlags.REQUIRES_PLUGIN in mesh_header.flags and mesh_header.plugin_name:
        return mesh_header.plugin_name

def has_single_player_story(game_version, data):
    if not data:
        return False
    mesh_header = parse_header(data)
    # Long awaited party in TFL isn't marked as single player (secret)
    if game_version == 1 and mesh_header.pregame_storyline_tag == b'18al':
        return True
    if not is_single_player(mesh_header):
        return False
    if codec.all_on(mesh_header.pregame_storyline_tag):
        return False
    return True

def is_single_player(header):
    return MeshFlags.SINGLE_PLAYER_MAP in header.flags

def is_complete(header):
    return MeshFlags.IS_COMPLETE in header.flags

def is_vtfl(header):
    return MeshFlags.USES_VTFL in header.flags

def cutscenes(game_version, header):
    return (
        codec.decode_string(header.cutscene_file_pregame),
        codec.decode_string(header.cutscene_file_success)
    )

def get_offset(offset):
    return myth_headers.TAG_HEADER_SIZE + MESH_HEADER_SIZE + offset

def get_section_data(mesh_header, section, data):
    offset = f'{section}_offset'
    size = 'map_action_buffer_size' if section == 'map_actions' else f'{section}_size'
    start = get_offset(getattr(mesh_header, offset))
    end = start + getattr(mesh_header, size)
    return data[start:end]


def is_reinforcements(unit_palette):
    if MarkerPaletteFlag.MUST_USE_VETERANS in unit_palette['flags']:
        reinforcements = True
        for marker in unit_palette['markers'].values():
            if MarkerFlag.IS_INVISIBLE not in marker['flags']:
                reinforcements = False
        return reinforcements
    return False

# Not scientific, could be tweaked
def mesh_size(mesh_header):
    if mesh_header.mesh_size < 440000:
        return 'small'
    elif mesh_header.mesh_size < 500000:
        return 'medium'
    else:
        return 'large'

def get_level_name(mesh_header, tags, data_map, strip_format=False):
    level_name_data = loadtags.get_tag_data(
        tags, data_map, 'stli', codec.decode_string(
            mesh_header.map_description_string_list_tag
        )
    )
    if not level_name_data:
        return ''
    (level_name_header, level_name_text) = myth_headers.parse_text_tag(level_name_data)
    level_name = myth_headers.parse_stli(level_name_text)[0]
    if strip_format:
        return utils.strip_format(level_name)
    else:
        return utils.ansi_format(level_name)

def export_overhead(tags, data_map, mesh_header):
    overhead_data = loadtags.get_tag_data(
        tags, data_map, '.256', codec.decode_string(
            mesh_header.overhead_map_collection_tag
        )
    )
    if overhead_data:
        overhead_hash = hashlib.md5(overhead_data).hexdigest()[:8]
        return (overhead_data, overhead_hash)

def export_colormap(tags, data_map, mesh_header):
    cmap_data = loadtags.get_tag_data(
        tags, data_map, '.256', codec.decode_string(
            mesh_header.landscape_collection_tag
        )
    )
    if cmap_data:
        cmap_hash = hashlib.md5(cmap_data).hexdigest()[:8]
        return (cmap_data, cmap_hash)

def assemble_colormap(mesh_header, cmap_data):
    pixel_width = mesh_header.submesh_width * SUBMESH_TEXTURE_WIDTH
    pixel_height = mesh_header.submesh_height * SUBMESH_TEXTURE_WIDTH

    (_, _, cmap_bitmaps) = tag2png.parse_256_tag(cmap_data)

    final_rows = []
    shadow_rows = []
    for submesh_y in range(mesh_header.submesh_height):
        for y in range(SUBMESH_TEXTURE_WIDTH):
            pixel_row = []
            shadow_row = []
            for submesh_x in range(mesh_header.submesh_width - 1, -1, -1):
                bitmap_index = ((submesh_y * mesh_header.submesh_width) + submesh_x) * 2
                shadow_index = bitmap_index + 1

                for (idx, row) in [
                    (bitmap_index, pixel_row), 
                    (shadow_index, shadow_row)
                ]:
                    (name, width, height, rows) = cmap_bitmaps[idx]
                    for x in range(len(rows[y]) - 1, -1, -1):
                        row.append(rows[y][x])
            final_rows.append(pixel_row)
            shadow_rows.append(shadow_row)

    return (pixel_width, pixel_height, final_rows, shadow_rows)

def get_game_info(mesh_tag_header, mesh_header, level_name, game_type_choice, difficulty_level, game_time=None):
    game_time_mins = ''
    if game_time:
        game_time_mins = f' - {game_time} mins'
    game_type = NetgameNames[game_type_choice]
    diff = difficulty(difficulty_level)
    size = mesh_size(mesh_header)
    return f"{game_type}: {level_name} ({mesh_tag_header.tag_id}) [{diff}] ({size}){game_time_mins}"

def parse_oak_editor_data(mesh_header, data):
    editor_data_start = get_offset(mesh_header.editor_data_offset)
    editor_data_end = editor_data_start + mesh_header.editor_data_size
    editor_data = data[editor_data_start:editor_data_end]
    if mesh_header.editor_data_cookie == b'oake':
        return json.loads(editor_data)
    elif mesh_header.editor_data_cookie == b'oak\0':
        return editor_data.hex()
        # PYTHON-DEPENDENCIES
        # import cbor2
        # return cbor2.loads(editor_data)
    return None

@functools.cache
def find_matching_normal(i, j, k):
    distances = [
        (i - ti) * (i - ti) + (j - tj) * (j - tj) + (k - tk) * (k - tk)
        for ti, tj, tk in mesh_normals.NORMALS
    ]
    return distances.index(min(distances))

TRIG_MAGNITUDE = 16384
def norm2int(norm):
    return int(TRIG_MAGNITUDE * norm)
def triangle_normal_map(p0, p1, p2):
    normal = triangle_normal(p0, p1, p2)
    i = norm2int(normal[0])
    j = norm2int(normal[2])
    k = norm2int(normal[1])
    return find_matching_normal(i, j, k)

def triangle_normal(p0, p1, p2):
    ux = p1[0] - p0[0]
    uy = p1[1] - p0[1]
    uz = p1[2] - p0[2]
    vx = p2[0] - p0[0]
    vy = p2[1] - p0[1]
    vz = p2[2] - p0[2]

    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx

    length = utils.magnitude(nx, ny, nz)
    if length == 0:
        return (0.0, 1.0, 0.0)
    return (nx / length, ny / length, nz / length)

def normal_to_16(n):
    (i, j, k) = n
    iw = codec.World(i)
    jw = codec.World(j)
    kw = codec.World(k)
    d = utils.magnitude(iw, jw, kw)

    ni = int(iw / d * 128) + 127
    nj = int(jw / d * 128) + 127
    nk = int(kw / d * 128) + 127

    return (ni, nj, nk)

def normal_color(n):
    (i, j, k) = normal_to_16(n)
    return (i, j, k, 255)

def terrain_color(terrain_type):
    color = MeshCellTerrainColors.get(terrain_type)
    if color is None:
        val = terrain_type.value * 16
        color = (val, val, val)
    if len(color) == 3:
        color += (255,)
    return color

def bool_color(value):
    white = (255,255,255,255)
    black = (0,0,0,255)
    return white if value else black

def tfl_media_color(value):
    white = (255,255,255,255)
    black = (0,0,0,255)
    grey = (100,100,100,255)
    if value == 1:
        return white
    elif value == 0:
        return grey
    else:
        return black

def draw_cell(game_version, row, alternate, values, color_map):
    # Draw an 8x8 pixel cell with 2 triangles
    left = color_map(values[0])
    right = color_map(values[1])
    if not left:
        left = (0,0,0,255)
    if not right:
        right = (0,0,0,255)
    if alternate:
        # left = (255,0,0,255)
        # right = (0,0,255,255)
        return ([left] * (8 - row)) + ([right] * row)
    else:
        # left = (0,0,0,255)
        # right = (255,255,255,255)
        return ([left] * row) + ([right] * (8 - row))

# these shapes are flipped horizontally on render
# SB
# alternate - 1 top
# -------    -------
# | \ 1 |    | 1 / |
# |  \  | => |  /  |
# | 0 \ |    | / 0 |
# -------    -------
# reg    - 0 top
# -------    -------
# | 0 / |    | \ 0 |
# |  /  | => |  \  |
# | / 1 |    | 1 \ |
# -------    -------
# TFL
# alternate - 0 top
# -------    -------
# | 0 / |    | \ 0 |
# |  /  | => |  \  |
# | / 1 |    | 1 \ |
# -------    -------
# reg    - 1 top
# -------    -------
# | \ 1 |    | 1 / |
# |  \  | => |  /  |
# | 0 \ |    | / 0 |
# -------    -------
def mesh_alt(game_version, x, y):
    # This creates the alternating triangle mesh pattern in both axes
    # 1 = [\] 0 = [/] (as drawn)
    # top right is always 0 [/]
    #  0  1  0  1  0
    #  1  0  1  0  1
    #  0  1  0  1  0
    # [/][\][/][\][/]
    # [\][/][\][/][\]
    # [/][\][/][\][/]
    a = (x ^ y) & 1
    if game_version == 1:
        a = not a
    return a

def cell_height(mesh_cells, x, y, include_media=False):
    if int(y) >= len(mesh_cells) or int(x) >= len(mesh_cells[0]):
        if DEBUG:
            print(f'OUT OF RANGE! {x},{y} => cells: {len(mesh_cells)} x {len(mesh_cells[0])}')
        return codec.World(0)
    (_, cell) = mesh_cells[int(y)][int(x)]
    if include_media and MeshCellFlag.VERTEX_IS_MEDIA in cell.flags:
        return cell.media_height
    else:
        return cell.height


# this logic is similar to that in world_point_terrain (unused)
def triangle_from_frac_position(alt, fx, fy):
    if alt:
        # h0--h1
        # | 0/ |
        # | /  |
        # |/ 1 |
        # h3--h2
        if fx + fy >= 1.0:
            return 1
        else:
            return 0
    else:
        # h0--h1
        # | \ 1|
        # |  \ |
        # | 0 \|
        # h3--h2
        if fx > fy:
            return 1
        else:
            return 0

def mesh_height(game_version, mesh_cells, x, y, include_media=False):
    ix = int(x)
    iy = int(y)
    fx = float(x) - ix
    fy = float(y) - iy

    h0 = cell_height(mesh_cells, ix + 0, iy + 0, include_media)
    h1 = cell_height(mesh_cells, ix + 1, iy + 0, include_media)
    h2 = cell_height(mesh_cells, ix + 1, iy + 1, include_media)
    h3 = cell_height(mesh_cells, ix + 0, iy + 1, include_media)

    alt = mesh_alt(game_version, ix, iy)

    tri = triangle_from_frac_position(alt, fx, fy)
    if alt and tri == 1:
        return h2 + ((1 - fx) * (h3 - h2)) + ((1 - fy) * (h1 - h2))
    elif alt:
        return h0 + (fx * (h1 - h0)) + (fy * (h3 - h0))
    elif tri == 1:
        return h1 + ((1 - fx) * (h0 - h1)) + fy * (h2 - h1)
    else:
        return h3 + (fx * (h2 - h3)) + ((1 - fy) * (h0 - h3))

# Fractional terrain within a cell
def world_point_terrain(game_version, mesh_header, wx, wy):
    world_one = codec.WORLD_POINT_SF_TFL if game_version == 1 else codec.WORLD_POINT_SF
    x = floor(wx/world_one)
    y = floor(wy/world_one)
    u = wx % (world_one - 1)
    v = wy % (world_one - 1)
    # We only really care if triangle_index is odd or even
    # to take either the first or second cell terrain value
    if mesh_alt(game_version, x, y):
        # within a [0\1] cell, is y greater than x
        if v > u:
            triangle_index = 0
        else:
            triangle_index = 1
    else:
        # within a [1/0] cell, is y less than width - x
        if v < (world_one - u):
            triangle_index = 2
        else:
            triangle_index = 3

    (col_count, row_count) = mesh_dimensions(game_version, mesh_header)
    cell = mesh_cells[(col_count * x) + y]
    return cell.terrain_type[triangle_index & 1]

def parse_mesh_cells(game_version, mesh_header, data):
    fmt = MeshCellFmtTFL if game_version == 1 else MeshCellFmt
    mesh_cells = codec.list_codec(mesh_cell_count(game_version, mesh_header), fmt)(
        data, offset=get_offset(mesh_header.mesh_offset)
    )
    (col_count, row_count) = mesh_dimensions(game_version, mesh_header)
    if DEBUG:
        print(
            f'- cells={len(mesh_cells)} '
            f'{col_count} x {row_count}'
        )
    rows = []
    for y in range(row_count):
        row = []
        for x in range(col_count):
            row_idx = y * col_count + x
            cell = mesh_cells[row_idx]
            row.append((mesh_alt(game_version, x, y), cell))
        rows.append(row)

    cells_hash = hashlib.md5(mesh_cells.original_data).hexdigest()[:8]
    return rows, cells_hash

def count_cell_media_pixels(game_version, media_rows, alt, x, y):
    end_x = len(media_rows[0]) - 1
    texture_width = SUBMESH_CELL_TEXTURE_WIDTH_TFL if game_version == 1 else SUBMESH_CELL_TEXTURE_WIDTH_SB
    tri_counts = [0,0]
    for dy in range(texture_width):
        for dx in range(texture_width):
            tx = (x * texture_width) + dx
            ty = (y * texture_width) + dy
            fx = dx / texture_width
            fy = dy / texture_width
            tri = triangle_from_frac_position(alt, fx, fy)
            val = media_rows[ty][end_x-tx][0]
            if val == 255:
                tri_counts[tri] += 1
    return tri_counts

def tfl2sb_cells(tfl_mesh_header, tfl_mesh_rows, tfl_tag_data):
    (cells_x, cells_y) = mesh_dimensions(1, tfl_mesh_header)
    sb_rows = []
    MeshCell = codec.input_codec(MeshCellFmt)
    for y, row in enumerate(tfl_mesh_rows):
        sb_row0 = []
        sb_row1 = []
        for x, (alt, tfl_cell) in enumerate(row):
            # Interpolate heights
            x1 = min(x + 1, len(row) - 1)
            y1 = min(y + 1, len(tfl_mesh_rows) - 1)
            (_, c10) = row[x1]
            (_, c01) = tfl_mesh_rows[y1][x]
            (_, c11) = tfl_mesh_rows[y1][x1]
            height_a = tfl_cell.height.value
            height_b = (height_a + c10.height.value) / 2
            height_c = (height_a + c01.height.value) / 2
            height_d = (height_a + c11.height.value) / 2
            # The middle vertex height depends on which way we're tesselating
            if alt:
                height_d = (c01.height.value + c10.height.value) / 2
            else:
                height_d = (height_a + c11.height.value) / 2

            flags = MeshCellFlag(0)
            if MeshCellFlagTFL.CELL_HAS_REFLECTION in tfl_cell.flags:
                flags |= MeshCellFlag.CELL_HAS_REFLECTION
            if MeshCellFlagTFL.CELL_IS_NOT_RENDERED in tfl_cell.flags:
                flags |= MeshCellFlag.CELL_IS_NOT_RENDERED

            (t0, t1) = tfl_cell.terrain_type
            sb_cell = MeshCell(
                height=height_a,
                normal0=tfl_cell.normal0,
                normal1=tfl_cell.normal1,
                flags=flags.value,
                terrain_type=encode_cell_terrain((t0, t1)),
                first_object_index=tfl_cell.first_object_index,
                media_height=0,
                model_index=-1,
            )
            cell00 = sb_cell._replace_raw(terrain_type=(t0,t0))
            cell11 = sb_cell._replace_raw(terrain_type=(t1,t1))

            # mapping tfl tesselation to sb 2x2
            # alt
            # -------------          -------------
            # | \ 0 | 0 / |          | \ 0 | 0 / |
            # |  B  |  A  |  c00 ca  |  \  |  /  |
            # | 0 \ | / 1 |          | 1 \ | / 0 |
            # -------------          -------------
            # | 0 / | \ 1 |          | 1 / | \ 0 |
            # |  D  |  C  |  ca c11  |  /  |  \  |
            # | / 1 | 1 \ |          | / 1 | 1 \ |
            # -------------          -------------

            # reg
            # -------------          -------------
            # | \ 1 | 1 / |          | \ 1 | 1 / |
            # |  \  |  /  |  c ca11  |  \  |  /  |
            # | 0 \ | / 1 |          | 1 \ | / 0 |
            # -------------          -------------
            # | 0 / | \ 1 |          | 1 / | \ 0 |
            # |  /  |  \  |  ca00 c  |  /  |  \  |
            # | / 0 | 0 \ |          | / 0 | 0 \ |
            # -------------          -------------
            if alt:
                # alt row 0
                cell_a = cell00
                cell_b = sb_cell
                # alt row 1
                cell_c = sb_cell
                cell_d = cell11
            else:
                # reg row 0
                cell_a = sb_cell
                cell_b = cell11
                # reg row 1
                cell_c = cell00
                cell_d = sb_cell
            sb_row0.append((False, cell_a))
            sb_row0.append((True, cell_b._replace(
                height=int(height_b),
            )))
            sb_row1.append((True, cell_c._replace(
                height=int(height_c),
            )))
            sb_row1.append((False, cell_d._replace(
                height=int(height_d),
            )))

        if DEBUG:
            print('.', end='', flush=True)
        sb_rows.append(sb_row0)
        sb_rows.append(sb_row1)

    if DEBUG:
        print()
    # TODO postprocess the mesh properly for:
    # CELL_IS_NOT_RENDERED?

    # Postprocess vertex media flags
    if DEBUG:
        print('- postproces mesh cells')
    media_0 = MeshCellFlag.CELL_TRIANGLE0_IS_MEDIA
    media_1 = MeshCellFlag.CELL_TRIANGLE1_IS_MEDIA
    cell_any_media = (media_0 | media_1)
    not_rendered = MeshCellFlag.CELL_IS_NOT_RENDERED

    (media_width, media_height, media_rows) = export_media_coverage(
        tfl_mesh_header, tfl_tag_data
    )
    # Splitting the cell into even sized diagonal halfs will result in lopsided
    # pixels, so we can't use a 0.5 threshold an "even" 8x8 split will be = 28 to 36
    # so test each triangle with a different threshold :/
    # media_threshold_1 = 28
    # media_threshold_0 = 36
    media_threshold_1 = 26
    media_threshold_0 = 34
    sb_cells_x = cells_x * 2
    sb_cells_y = cells_y * 2
    for y in range(sb_cells_y):
        for x in range(sb_cells_x):
            (alt, cell) = sb_rows[y][x]

            flags = cell.flags & ~MeshCellFlag.CELL_WAS_OR_IS_ON_FIRE

            (t0, t1) = cell.terrain_type
            # TFL didn't have media height, and no elevated media,
            # so we shouldn't set media if the terrain is above 0
            above_zero = cell.height > 0
            media_counts = count_cell_media_pixels(
                2, media_rows, alt, x, y
            )

            # Set media triangle flags if fully media covered and
            # unset the media terrain type if fully media un-covered
            if is_media_terrain(t0):
                if not above_zero and media_counts[0] >= media_threshold_0:
                    flags |= media_0
                elif not media_counts[0]:
                    t0 = MeshCellTerrain.GRASS
            if is_media_terrain(t1):
                if not above_zero and media_counts[1] >= media_threshold_1:
                    flags |= media_1
                elif not media_counts[1]:
                    t1 = MeshCellTerrain.GRASS

            if is_media_terrain(t0) or is_media_terrain(t1):
                flags |= MeshCellFlag.CELL_HAS_REFLECTION

            if x > 0 and y > 0:
                (_, prev_x) = sb_rows[y][x - 1]
                (_, prev_y) = sb_rows[y - 1][x]
                (_, prev_xy) = sb_rows[y - 1][x - 1]

                or_flags = cell.flags | prev_x.flags | prev_y.flags | prev_xy.flags
                and_flags = cell.flags & prev_x.flags & prev_y.flags & prev_xy.flags

                # any of the surrounding previous cells is media and rendered
                if (or_flags & cell_any_media) and not (or_flags & not_rendered):
                    flags |= MeshCellFlag.VERTEX_IS_MEDIA

                # all of the surrounding previous cells are media
                if (and_flags & media_0) and (and_flags & media_1):
                    flags |= MeshCellFlag.VERTEX_IS_ANIMATED_MEDIA
            
            # Calculate normals
            scale = codec.WORLD_POINT_SF
            pos_0 = [
                x * scale,
                cell.height.value,
                y * scale,
            ]
            pos_x1 = [
                (x + 1) * scale,
                cell.height.value,
                y * scale,
            ]
            pos_y1 = [
                x * scale,
                cell.height.value,
                (y + 1) * scale,
            ]
            pos_xy1 = [
                (x + 1) * scale,
                cell.height.value,
                (y + 1) * scale,
            ]
            limit_x = x == sb_cells_x - 1
            limit_y = y == sb_cells_y - 1
            if not limit_x:
                temph, _ = cell_height_flags(sb_rows, x+1, y)
                pos_x1[1] = temph
            if not limit_y:
                temph, _ = cell_height_flags(sb_rows, x, y+1)
                pos_y1[1] = temph
            if not limit_x and not limit_y:
                temph, _ = cell_height_flags(sb_rows, x+1, y+1)
                pos_xy1[1] = temph

            norm0 = 0
            norm1 = 0
            if alt:
                if not is_media_terrain(t0):
                    norm0 = triangle_normal_map(pos_0, pos_y1, pos_x1)
                if not is_media_terrain(t1):
                    norm1 = triangle_normal_map(pos_x1, pos_y1, pos_xy1)
            else:
                if not is_media_terrain(t0):
                    norm0 = triangle_normal_map(pos_0, pos_y1, pos_xy1)
                if not is_media_terrain(t1):
                    norm1 = triangle_normal_map(pos_0, pos_xy1, pos_x1)

            # this happens in m2 but not oak
            flags &= ~not_rendered
            sb_rows[y][x] = (alt, cell._replace_raw(
                flags=flags,
                terrain_type=(t0,t1),
                normal0=norm0,
                normal1=norm1,
            ))
        if DEBUG:
            print('.', end='', flush=True)
    if DEBUG:
        print()
    return sb_rows

def lod_detail_flag(i):
    return 1 << (0 + i)
def lod_vis_flag(i):
    return 1 << (4 + i)
def lod_reflect_flag(i):
    return 1 << (8 + i)

def recalculate_LOD(tfl_mesh_header, sb_rows, model_cell_bounds):
    (cells_x, cells_y) = mesh_dimensions(2, tfl_mesh_header)
    LOD_data_width = int(cells_x / 2)
    LOD_data_height = int(cells_y / 2)
    
    mesh_LOD_size = LOD_data_width * LOD_data_height
    lod_values = [0] * mesh_LOD_size

    for y in range(LOD_data_height):
        for x in range(LOD_data_width):
            coarse_lod = calculate_LOD_for_coarse_cell(model_cell_bounds, cells_x, cells_y, sb_rows, x, y)
            lod_values[(y * LOD_data_width) + x] = coarse_lod

    # Make the edges match along regions of different LOD
    for y in range(LOD_data_height):
        for x in range(LOD_data_width):
            current_i = (y * LOD_data_width) + x
            current = lod_values[current_i]
            up = lod_values[current_i - LOD_data_width] if y > 0 else 0
            down = lod_values[current_i + LOD_data_width] if y + 1 < LOD_data_height else 0
            left = lod_values[current_i - 1] if x > 0 else 0
            right = lod_values[current_i + 1] if x + 1 < LOD_data_width else 0

            # If you're low detail and you're neighbors are high detail,
            # become high detail to match the edge.
            if not (current & lod_detail_flag(0)) and (up & lod_detail_flag(2)):
                current |= lod_detail_flag(0)
            if not (current & lod_detail_flag(1)) and (right & lod_detail_flag(3)):
                current |= lod_detail_flag(1)
            if not (current & lod_detail_flag(2)) and (down & lod_detail_flag(0)):
                current |= lod_detail_flag(2)
            if not (current & lod_detail_flag(3)) and (left & lod_detail_flag(1)):
                current |= lod_detail_flag(3)
            lod_values[current_i] = current

    lod_data = bytearray(2 * mesh_LOD_size)
    for i in range(mesh_LOD_size):
        struct.pack_into(">H", lod_data, 2 * i, lod_values[i])
    return bytes(lod_data)

def cell_height_flags(sb_rows, x, y):
    (_, cell) = sb_rows[y][x]
    return cell.height.value, cell.flags

def cell_has_model(model_cell_bounds, x, y):
    for (x0, y0, x1, y1, _, _) in model_cell_bounds:
        if x >= x0 and x < x1 and y >= y0 and y < y1:
            return True
    return False

def calculate_LOD_for_coarse_cell(model_cell_bounds, cells_x, cells_y, sb_rows, x, y):
    PARALLEL_CUTOFF = 128

    true_x = x * 2
    true_y = y * 2
    flags = 0

    # 0 1 4      4 1 0
    # 3 2 5  =>  5 2 3
    # 8 7 6      6 7 8
    cell0h, cell0f = cell_height_flags(sb_rows, true_x, true_y)
    cell1h, cell1f = cell_height_flags(sb_rows, true_x + 1, true_y)
    cell2h, cell2f = cell_height_flags(sb_rows, true_x + 1, true_y + 1)
    cell3h, cell3f = cell_height_flags(sb_rows, true_x, true_y + 1)
    edge_x = min(true_x + 2, cells_x - 1)
    edge_y = min(true_y + 2, cells_y - 1)
    cell4h, cell4f = cell_height_flags(sb_rows, edge_x, true_y)
    cell5h, cell5f = cell_height_flags(sb_rows, edge_x, true_y + 1)
    cell6h, cell6f = cell_height_flags(sb_rows, edge_x, edge_y)
    cell7h, cell7f = cell_height_flags(sb_rows, true_x + 1, edge_y)
    cell8h, cell8f = cell_height_flags(sb_rows, true_x, edge_y)

    cell0m = cell_has_model(model_cell_bounds, true_x, true_y)
    cell1m = cell_has_model(model_cell_bounds, true_x + 1, true_y)
    cell2m = cell_has_model(model_cell_bounds, true_x + 1, true_y + 1)
    cell3m = cell_has_model(model_cell_bounds, true_x, true_y + 1)

    # Add the detail flags
    if abs(cell4h + cell0h - 2 * cell1h) > PARALLEL_CUTOFF:
        flags |= lod_detail_flag(0)
    if abs(cell4h + cell6h - 2 * cell5h) > PARALLEL_CUTOFF:
        flags |= lod_detail_flag(1)
    if abs(cell6h + cell8h - 2 * cell7h) > PARALLEL_CUTOFF:
        flags |= lod_detail_flag(2)
    if abs(cell0h + cell8h - 2 * cell3h) > PARALLEL_CUTOFF:
        flags |= lod_detail_flag(3)
    # If the middle cell height is really distorted, make them all high LOD.
    if abs(cell1h + cell7h - 2 * cell2h) > PARALLEL_CUTOFF:
        flags |= 0xf
    if abs(cell3h + cell5h - 2 * cell2h) > PARALLEL_CUTOFF:
        flags |= 0xf

    # Add the model flags
    if cell0m:
        flags |= lod_detail_flag(0)
        flags |= lod_detail_flag(3)
    if cell1m:
        flags |= lod_detail_flag(0)
        flags |= lod_detail_flag(1)
    if cell2m:
        flags |= lod_detail_flag(1)
        flags |= lod_detail_flag(2)
    if cell3m:
        flags |= lod_detail_flag(2)
        flags |= lod_detail_flag(3)

    # Add the visible flags
    not_rendered = MeshCellFlag.CELL_IS_NOT_RENDERED
    if not_rendered in cell0f:
        flags |= lod_detail_flag(0)
        flags |= lod_detail_flag(3)
    else:
        flags |= lod_vis_flag(0)
    if not_rendered in cell1f:
        flags |= lod_detail_flag(0)
        flags |= lod_detail_flag(1)
    else:
        flags |= lod_vis_flag(1)
    if not_rendered in cell2f:
        flags |= lod_detail_flag(1)
        flags |= lod_detail_flag(2)
    else:
        flags |= lod_vis_flag(2)
    if not_rendered in cell3f:
        flags |= lod_detail_flag(2)
        flags |= lod_detail_flag(3)
    else:
        flags |= lod_vis_flag(3)

    # Add the media (reflectivity) flags
    media_0 = MeshCellFlag.CELL_TRIANGLE0_IS_MEDIA
    media_1 = MeshCellFlag.CELL_TRIANGLE1_IS_MEDIA
    if media_0 in cell0f:
        flags |= lod_reflect_flag(7)
    if media_1 in cell0f:
        flags |= lod_reflect_flag(0)
    if media_0 in cell1f:
        flags |= lod_reflect_flag(1)
    if media_1 in cell1f:
        flags |= lod_reflect_flag(2)
    if media_1 in cell2f:
        flags |= lod_reflect_flag(3)
    if media_0 in cell2f:
        flags |= lod_reflect_flag(4)
    if media_1 in cell3f:
        flags |= lod_reflect_flag(5)
    if media_0 in cell3f:
        flags |= lod_reflect_flag(6)

    # If 2 triangles which make up an edge have different reflectivity
    # types, force the edge into high LOD.
    if (flags & lod_reflect_flag(0)) != (flags & lod_reflect_flag(1)):
        flags |= lod_detail_flag(0)
    if (flags & lod_reflect_flag(2)) != (flags & lod_reflect_flag(3)):
        flags |= lod_detail_flag(1)
    if (flags & lod_reflect_flag(4)) != (flags & lod_reflect_flag(5)):
        flags |= lod_detail_flag(2)
    if (flags & lod_reflect_flag(6)) != (flags & lod_reflect_flag(7)):
        flags |= lod_detail_flag(3)
    
    # If all media and visible bits are set, force it into low LOD
    if (flags & 0xfff0) == 0xfff0:
        flags &= 0xfff0

    return flags

# Pass in a bytearray, don't use a default value or it will be shared
def encode_mesh_cells(cells, output):
    for y, row in enumerate(cells):
        for x, (alt, cell) in enumerate(row):
            output += cell.value

def cell_value(cell, value_map):
    if not value_map:
        value = cell
    if callable(value_map):
        value = value_map(cell)
    elif isinstance(value_map, str):
        value = getattr(cell, value_map)
    return value

def cell_values(cell, value_map):
    values = cell_value(cell, value_map)
    if not isinstance(values, list) and not isinstance(values, tuple):
        values = (values, values)
    return values

# SB only
def export_mesh_lod(mesh_header, lod_data):
    (cells_x, cells_y) = mesh_dimensions(2, mesh_header)
    width = int(cells_x / 2)
    height = int(cells_y / 2)
    
    pixel_rows = []
    for y in range(height):
        pixel_row = []
        for x in range(width):
            offset = 2 * ((y * width) + x)
            (hi, lo) = struct.unpack_from('>2B', lod_data, offset=offset)
            pixel_row.append((0, lo, hi, 255))
        # Reverse each row, origin is top right
        pixel_row.reverse()
        pixel_rows.append(pixel_row)

    return (width, height, pixel_rows)

def export_cell_pixels_single(game_version, mesh_cells, value_map, color_map):
    width = len(mesh_cells[0])
    height = len(mesh_cells)

    pixel_rows = []
    for row in mesh_cells:
        pixel_row = []
        for alternate, cell in row:
            pixel_row.append(color_map(cell_value(cell, value_map)))
        # Reverse each row, origin is top right
        pixel_row.reverse()
        pixel_rows.append(pixel_row)

    return (width, height, pixel_rows)

def export_cell_pixels(game_version, mesh_cells, value_map, color_map):
    width = len(mesh_cells[0]) * 8
    height = len(mesh_cells) * 8

    pixel_rows = []
    for row in mesh_cells:
        for cell_row in range(8):
            pixel_row = []
            for alternate, cell in row:
                pixel_row += draw_cell(
                    game_version, cell_row, alternate,
                    cell_values(cell, value_map), color_map
                )
            # Reverse each row, origin is top right
            pixel_row.reverse()
            pixel_rows.append(pixel_row)

    return (width, height, pixel_rows)

def cell_to_media_values(cell):
    return [
        MeshCellFlag.CELL_TRIANGLE0_IS_MEDIA in cell.flags,
        MeshCellFlag.CELL_TRIANGLE1_IS_MEDIA in cell.flags,
    ]

def cell_to_media_values_tfl(cell):
    if MeshCellFlagTFL.CELL_IS_WHOLLY_MEDIA in cell.flags:
        return 1
    if MeshCellFlagTFL.CELL_IS_PARTIALLY_MEDIA in cell.flags:
        return 0
    return -1

def export_media(game_version, mesh_cells):
    if game_version == 1:
        return export_cell_pixels(game_version, mesh_cells, cell_to_media_values_tfl, tfl_media_color)
    else:
        return export_cell_pixels(game_version, mesh_cells, cell_to_media_values, bool_color)

def export_media_coverage(mesh_header, data):
    width = mesh_header.submesh_width * SUBMESH_TEXTURE_WIDTH
    height = mesh_header.submesh_height * SUBMESH_TEXTURE_WIDTH

    media_coverage_region_start = get_offset(mesh_header.media_coverage_region_offset)
    media_coverage_region_end = media_coverage_region_start + mesh_header.media_coverage_region_size
    media_coverage_region_data = data[media_coverage_region_start:media_coverage_region_end]

    land = True
    land_color = (0,0,0,255)
    media_color = (255,255,255,255)
    pixel_rows = []
    pixel_row = []
    for (x,) in struct.iter_unpack(">H", media_coverage_region_data):
        val = land_color if land else media_color
        pixel_row += [val] * (x - len(pixel_row))
        if x == width:
            # End of line marker: the current span runs to the end of the row
            pixel_row.reverse()
            pixel_rows.append(pixel_row)
            pixel_row = []
            land = True
        else:
            # Span ends at x, then the type switches
            land = not land
        if len(pixel_rows) == height:
            break

    return (width, height, pixel_rows)

def height_color_map(max_height, min_height, height_range):
    def color(height):
        if height_range == 0:
            value = 0
        else:
            value = round((height - min_height) / height_range * 255)
            value = max(0, min(255, value))
        return (value, value, value, 255)
    return color

def cell_height_range(mesh_cells, height_attr='height'):
    max_height = None
    min_height = None
    for row in mesh_cells:
        for alternate, cell in row:
            height = getattr(cell, height_attr)
            if max_height is None or height > max_height:
                max_height = height
            if min_height is None or height < min_height:
                min_height = height
    height_range = max_height - min_height
    return max_height, min_height, height_range

def export_terrain_height(game_version, mesh_cells, height_attr='height'):
    max_height, min_height, height_range = cell_height_range(mesh_cells, height_attr)
    color_map = height_color_map(max_height, min_height, height_range)
    if DEBUG:
        print(f'max={max_height} {color_map(max_height)} min={min_height} {color_map(min_height)} range={height_range}')
    return export_cell_pixels(game_version, mesh_cells, height_attr, color_map)

def export_media_height(game_version, mesh_cells):
    return export_terrain_height(game_version, mesh_cells, height_attr='media_height')

def export_terrain_below_media(game_version, mesh_cells):
    max_terrain, min_terrain, terrain_range = cell_height_range(mesh_cells, 'height')
    max_media, min_media, media_range = cell_height_range(mesh_cells, 'media_height')

    def color_map(cell):
        if MeshCellFlag.CELL_TRIANGLE0_IS_MEDIA in cell.flags:
            return (0, 0, 255, 255)
        elif cell.height < min_media:
            return (0, 255, 255,255)
        else:
            return (0,0,0,255)

    return export_cell_pixels(game_version, mesh_cells, None, color_map)

def export_vertex_media(game_version, mesh_cells):
    flag = MeshCellFlagTFL.VERTEX_IS_MEDIA if game_version == 1 else MeshCellFlag.VERTEX_IS_MEDIA
    return export_cell_pixels(
        game_version, mesh_cells,
        lambda cell: flag in cell.flags,
        bool_color
    )

def export_vertex_media_anim(game_version, mesh_cells):
    flag = MeshCellFlagTFL.VERTEX_IS_ANIMATED_MEDIA if game_version == 1 else MeshCellFlag.VERTEX_IS_ANIMATED_MEDIA
    return export_cell_pixels(
        game_version, mesh_cells,
        lambda cell: flag in cell.flags,
        bool_color
    )

def export_cell_not_rendered(game_version, mesh_cells):
    flag = MeshCellFlagTFL.CELL_IS_NOT_RENDERED if game_version == 1 else MeshCellFlag.CELL_IS_NOT_RENDERED
    return export_cell_pixels(
        game_version, mesh_cells,
        lambda cell: flag in cell.flags,
        bool_color
    )

def export_cell_reflection(game_version, mesh_cells):
    flag = MeshCellFlagTFL.CELL_HAS_REFLECTION if game_version == 1 else MeshCellFlag.CELL_HAS_REFLECTION
    return export_cell_pixels(
        game_version, mesh_cells,
        lambda cell: flag in cell.flags,
        bool_color
    )

def export_cell_on_fire(game_version, mesh_cells):
    flag = MeshCellFlagTFL.CELL_IS_ON_FIRE if game_version == 1 else MeshCellFlag.CELL_WAS_OR_IS_ON_FIRE
    return export_cell_pixels(
        game_version, mesh_cells,
        lambda cell: flag in cell.flags,
        bool_color
    )

def export_normals(game_version, mesh_cells):
    return export_cell_pixels(
        game_version, mesh_cells,
        lambda cell: (mesh_normals.NORMALS[cell.normal0], mesh_normals.NORMALS[cell.normal1]),
        normal_color
    )

def export_terrain(game_version, mesh_cells):
    return export_cell_pixels(game_version, mesh_cells, 'terrain_type', terrain_color)

def impassable_scenery(game_version, mesh_header, palette, tags, data_map):
    results = {}
    width, height = mesh_dimensions(game_version, mesh_header)
    if MarkerType.SCENERY in palette:
        for scenery in palette[MarkerType.SCENERY]:
            (location, tag_header, tag_data) = loadtags.get_tag_info(
                tags, data_map, 'scen', scenery['tag']
            )
            scen_tag = myth_tags.parse_scenery(game_version, tag_data)
            if myth_tags.scen_terrain_impassable(scen_tag):
                obje_data = loadtags.get_tag_data(
                    tags, data_map, 'obje', codec.decode_string(scen_tag.object_tag)
                )
                if game_version == 1:
                    max_scale = scen_tag.object_scale_delta.upper_bound(scen_tag)
                else:
                    obje_tag = myth_object.parse_obje(game_version, obje_data)
                    max_scale = obje_tag.scale_delta.upper_bound(obje_tag)

                (core_location, core_header, core_data) = loadtags.get_tag_info(
                    tags, data_map, 'core', codec.decode_string(scen_tag.collection_reference_tag)
                )
                core_tag = myth_collection.parse_collection_ref(core_data)
                seq = myth_collection.sequence(tags, data_map, core_tag.collection_tag, scen_tag.sequence_indexes[0])
                world_radius = seq['metadata'].radius * 10 * seq['metadata'].pixels_to_world
                radius = max_scale * (world_radius / codec.WORLD_POINT_SF)

                for marker_id, marker in scenery['markers'].items():
                    pos_x = marker['pos'][0]
                    pos_y = marker['pos'][1]

                    # Mark the cell we're in
                    results[(int(pos_x), int(pos_y))] = True

                    # Work out the bounding radius
                    x_min = utils.clamp(pos_x - radius, 0, width - 1)
                    x_max = utils.clamp(pos_x + radius, 0, width - 1)
                    y_min = utils.clamp(pos_y - radius, 0, height - 1)
                    y_max = utils.clamp(pos_y + radius, 0, height - 1)

                    # For each cell in a square grid that contains the radius in x and y (o), check if
                    # any corner of the cell (abcd) is less than radius away from the point (p)
                    # note, this can be 3x3, 4x4 or larger
                    # a---b---•---•
                    # |  o|  o|  o|
                    # d---c--|•---•
                    # |  o---p---o|
                    # •---•--|•---•
                    # |  o|  o|  o|
                    # •---•---•---•

                    for x in range(int(x_min), int(x_max) + 1):
                        for y in range(int(y_min), int(y_max) + 1):
                            for (x_add, y_add) in [
                                (0, 0), # a
                                (1, 0), # b
                                (1, 1), # c
                                (0, 1), # d
                            ]:
                                if math.dist((pos_x, pos_y), (x + x_add, y + y_add)) < radius:
                                    results[(x, y)] = True

    results_bin = b''.join([
        struct.pack('>II', width, height)
    ] + [struct.pack('>II', x, y) for (x, y) in sorted(results.keys())])
    results_hash = hashlib.md5(results_bin).hexdigest()[:8]
    return (results, results_hash)


def export_impassable_scenery(mesh_cells, impassables):
    width = len(mesh_cells[0])
    height = len(mesh_cells)

    pixel_rows = []
    for y, row in enumerate(mesh_cells):
        pixel_row = []
        for x, col in enumerate(row):
            if impassables.get((x, y)):
                pixel_row.append((0,255,0,255))
            else:
                pixel_row.append((255,255,255,0))
        # Reverse each row, origin is top right
        pixel_row.reverse()
        pixel_rows.append(pixel_row)

    return (width, height, pixel_rows)

def parse_markers_raw(mesh_header, data):
    palette = {}
    entries = codec.list_codec(mesh_header.marker_palette_entries, MarkerPaletteEntryFmt)(
        data, offset=get_offset(mesh_header.marker_palette_offset)
    )
    for idx, entry in enumerate(entries):
        palette_list = palette.get(entry.type, [])
        palette_list.append(idx)
        palette[entry.type] = palette_list

    markers = codec.list_codec(mesh_header.marker_count, MarkerHeadFmt)(
        data, offset=get_offset(mesh_header.markers_offset)
    )
    return (entries, markers, palette)

def parse_markers(mesh_header, data):
    (entries, markers, _) = parse_markers_raw(mesh_header, data)

    palette = {}
    orphans = {
        'markers': OrderedDict(),
        'count': 0,
    }
    for entry in entries:
        entry_dict = parse_palette_entry(entry)
        palette_list = palette.get(entry_dict['type'], [])
        palette_list.append(entry_dict)
        palette[entry_dict['type']] = palette_list

    if DEBUG_MARKERS:
        print('Palette')
        for m_type, type_palette in palette.items():
            print('DEBUG_MARKERS', m_type, len(type_palette))
            # for palette_entry in type_palette:
            #     print(palette_entry['tag'])

    for idx, mhead in enumerate(markers):
        (marker, palette_item) = parse_marker_head(mhead, palette, idx)
        if DEBUG_MARKERS:
            print('DEBUG_MARKERS', palette_item['type'], idx, palette_item['team_index'], palette_item['tag'], marker['marker_id'])
        if palette_item:
            palette_item['markers'][marker['marker_id']] = marker
        else:
            if marker['type'] not in orphans['markers']:
                orphans['markers'][marker['type']] = {}
            orphans['markers'][marker['type']][marker['marker_id']] = marker
            orphans['count'] = orphans['count'] + 1

    return (palette, orphans)

def encode_markers(palette):
    marker_palette_entries = 0
    marker_count = 0
    marker_palette_data = bytearray()
    marker_data = bytearray()
    for marker_type, palette_list in palette.items():
        for entry_dict in palette_list:
            marker_palette_data += encode_pallete_entry(entry_dict).value
            marker_palette_entries += 1
            for marker in entry_dict['markers'].values():
                marker_data += encode_marker_head(marker).value
                marker_count += 1
    return (
        marker_palette_entries, bytes(marker_palette_data),
        marker_count, bytes(marker_data)
    )

def parse_palette_entry(entry):
    return {
        'flags': entry.flags,
        'type': entry.type,
        'tag': codec.String(entry.marker_tag),
        'team_index': entry.team_index,
        'netgame_flags': entry.netgame_flags,
        'markers': OrderedDict(),
    }

def encode_pallete_entry(entry_dict):
    return codec.input_codec(MarkerPaletteEntryFmt)(
        type=entry_dict['type'].value,
        flags=entry_dict['flags'].value,
        marker_tag=entry_dict['tag'].value,
        team_index=entry_dict['team_index'],
        netgame_flags=entry_dict['netgame_flags'].value
    )

def parse_marker_head(mhead, palette, idx):
    palette_item = None
    if (mhead.type in palette) and (mhead.palette_index < len(palette[mhead.type])):
        palette_item = palette[mhead.type][mhead.palette_index]

    marker = {
        'marker_id': mhead.id,
        'type': mhead.type,
        'palette_index': mhead.palette_index,
        'idx': idx,
        'tag': palette_item['tag'] if palette_item else None,
        'flags': mhead.flags,
        'min_difficulty': mhead.min_difficulty,
        'velocity_i': mhead.velocity_i,
        'velocity_j': mhead.velocity_j,
        'velocity_k': mhead.velocity_k,
        'height': mhead.height,
        'pitch': mhead.pitch,
        'yaw': mhead.yaw,
        'pos': (mhead.pos_x, mhead.pos_y, mhead.pos_z),
    }
    return (marker, palette_item)

def encode_marker_head(marker):
    (pos_x, pos_y, pos_z) = marker['pos']
    return codec.input_codec(MarkerHeadFmt)(
        flags=marker['flags'].value,
        type=marker['type'].value,
        palette_index=marker['palette_index'],
        id=marker['marker_id'],
        min_difficulty=marker['min_difficulty'],
        pos_x=pos_x.value,
        pos_y=pos_y.value,
        pos_z=pos_z.value,

        velocity_i=marker['velocity_i'].value,
        velocity_j=marker['velocity_j'].value,
        velocity_k=marker['velocity_k'].value,
        height=marker['height'].value,
        yaw=marker['yaw'].value,
        pitch=marker['pitch'].value
    )

def tfl2sb_model_marker(
    tfl_header, mesh_cells,
    entries, marker, markers, marker_idx, index_palette,
    tag_map, model_bounds, model_cell_bounds,
    model_map
):
    models = tag_map.get('mode', {})
    geoms = tag_map.get('geom', {})
    entry_idx = index_palette[marker.type][marker.palette_index]
    entry = entries[entry_idx]
    model_tag = codec.String(entry.marker_tag)
    if model_tag not in models:
        return marker

    (model_header, model_tag_data) = models[model_tag]
    model = myth_model.parse_model(model_tag_data)
    geom_tag = codec.String(model.geometry_tag)
    if geom_tag not in geoms:
        return marker

    (geom_header, geom_tag_data) = geoms[geom_tag]
    geom = myth_model.parse_geom(myth_headers.game_version(geom_header), geom_tag_data)
    vertices = myth_model.geom_vertices(geom, myth_headers.content(geom_tag_data))

    # Update position for M2 center origin
    new_marker = marker._replace_raw(
        pos_x=codec.World(marker.pos_x.value + geom.center_x.value),
        pos_y=codec.World(marker.pos_y.value + geom.center_y.value)
    )

    rotator = utils.pos_rotator(marker.yaw.value, marker.pitch.value)
    
    # Store bounds
    min_x, min_y, _ = rotator(
        geom.bounds_min_x.value - geom.center_x.value,
        geom.bounds_min_y.value - geom.center_y.value,
        geom.bounds_min_z.value - geom.center_z.value
    )
    max_x, max_y, _ = rotator(
        geom.bounds_max_x.value - geom.center_x.value,
        geom.bounds_max_y.value - geom.center_y.value,
        geom.bounds_max_z.value - geom.center_z.value
    )

    bounds = [
        codec.World(int(new_marker.pos_x.value + min(min_x, max_x))),
        codec.World(int(new_marker.pos_y.value + min(min_y, max_y))),
        codec.World(int(new_marker.pos_x.value + max(min_x, max_x) - 1)),
        codec.World(int(new_marker.pos_y.value + max(min_y, max_y) - 1)),
        new_marker, marker_idx
    ]
    cell_bounds = bounds.copy()

    # Process mesh cell flag
    model_cells = myth_model.model_mesh_cells(model, myth_headers.content(model_tag_data))
    for c in model_cells:
        rot_x, rot_y, _ = rotator(
            (c.x + 0.5) - geom.center_x.value,
            (c.y + 0.5) - geom.center_y.value,
            0,
        )
        cell_x = new_marker.pos_x + rot_x
        cell_y = new_marker.pos_y + rot_y
        cy = utils.clamp(int(cell_y), 0, len(mesh_cells) - 1)
        cx = utils.clamp(int(cell_x), 0, len(mesh_cells[0]) - 1)
        if myth_model.ModelMeshCellFlags.REPLACES_MESH in c.flags:
            (alt, cell) = mesh_cells[cy][cx]
            new_flags = flags=cell.flags | MeshCellFlag.CELL_IS_NOT_RENDERED
            # TODO Trying to unset these here, maybe unset it at the triangle media level earlier?
            new_flags &= ~MeshCellFlag.VERTEX_IS_MEDIA
            new_flags &= ~MeshCellFlag.VERTEX_IS_ANIMATED_MEDIA

            new_cell = cell._replace_raw(flags=new_flags)
            mesh_cells[cy][cx] = (alt, new_cell)

        cell_bounds[0] = min(cell_bounds[0], cx)
        cell_bounds[1] = min(cell_bounds[1], cy)
        cell_bounds[2] = max(cell_bounds[2], cx)
        cell_bounds[3] = max(cell_bounds[3], cy)

    for b in model_bounds:
        same_x = b[0] == bounds[0] and b[2] == bounds[2]
        same_y = b[1] == bounds[1] and b[3] == bounds[3]
        same_bounds = same_x and same_y
        x_min_overlap = bounds[0] >= b[0] and bounds[0] <= b[2]
        x_max_overlap = bounds[2] >= b[0] and bounds[2] <= b[2]
        y_min_overlap = bounds[1] >= b[1] and bounds[1] <= b[3]
        y_max_overlap = bounds[3] >= b[1] and bounds[3] <= b[3]
        has_x_overlap = x_min_overlap or x_max_overlap
        has_y_overlap = y_min_overlap or y_max_overlap

        x_overlap = 0
        y_overlap = 0
        if x_min_overlap and not same_x:
            x_overlap = bounds[0] - b[2]
        elif x_max_overlap and not same_x:
            x_overlap = bounds[2] - b[0]
        if y_min_overlap and not same_y:
            y_overlap = bounds[1] - b[3]
        elif y_max_overlap and not same_y:
            y_overlap = bounds[3] - b[1]

        if has_x_overlap and has_y_overlap:
            msg = ('MODEL_OVERLAP_DUPE_FIXED' if same_bounds else 'MODEL_OVERLAP')
            orientation = (
                utils.accurate_sinf(new_marker.yaw.value),
                utils.accurate_cosf(new_marker.yaw.value)
            )
            x_sign = (x_overlap > 0) - (x_overlap < 0)
            y_sign = (y_overlap > 0) - (y_overlap < 0)
            l_r = (x_sign, y_sign) == orientation
            other_marker = b[4]
            other_idx = b[5]
            # Model replacement map
            if model_map and model_header.tag_id in model_map:
                map_models = [m[0] for m in model_map[model_header.tag_id]]
                if not l_r:
                    map_models.reverse()
                this_model, other_model = map_models

                other_entry_idx = index_palette[other_marker.type][other_marker.palette_index]
                markers[other_idx] = set_marker_tag(
                    index_palette, entries, other_entry_idx, other_marker, other_model
                )

                new_marker = set_marker_tag(
                    index_palette, entries, entry_idx, new_marker, this_model
                )
                bounds[4] = new_marker
                cell_bounds[4] = new_marker
                msg = f'MODEL_OVERLAP_SWAPPED {codec.decode_string(this_model)} / {codec.decode_string(other_model)}'

            print(
                f'{msg} {tfl_header.tag_id} [{tfl_header.name}] '
                f'{model_header.tag_id} [{model_header.name}] '
                f'{new_marker.id} / {other_marker.id} '
                f'orientation: {x_sign} {y_sign} {orientation} {l_r} '
                f'amount: ({x_overlap}, {y_overlap}) '
                f'pos: ({new_marker.pos_x}, {new_marker.pos_y}, {new_marker.pos_z}) '
                f'yaw: {new_marker.yaw} pitch: {new_marker.pitch} '
            )
            if same_bounds:
                return None

    model_bounds.append(tuple(bounds))
    model_cell_bounds.append(tuple(cell_bounds))

    return new_marker

def set_marker_tag(index_palette, entries, entry_idx, marker, marker_tag):
    palette_index = None
    for p_idx, search_entry_idx in enumerate(index_palette[marker.type]):
        if entries[search_entry_idx].marker_tag == marker_tag:
            palette_index = p_idx
            break
    if palette_index is None:
        new_entry_idx = len(entries)
        entries.append(entries[entry_idx]._replace(marker_tag=marker_tag))
        palette_index = len(index_palette[marker.type])
        index_palette[marker.type].append(new_entry_idx)
    return marker._replace(palette_index=palette_index)

def tfl2sb_markers(
    tfl_header, mesh_cells,
    entries, markers, index_palette,
    tag_map, is_solo, model_map
):
    if not is_solo:
        for idx in range(len(entries)):
            # Just set everything to appear on all
            # The mesh determines what game types are available
            # objectives (flags, balls, etc) are always scoped to their gametype
            new_entry = entries[idx]._replace_raw(
                netgame_flags=~NetgameFlag(0)
            )
            entries[idx] = new_entry

    model_bounds = []
    model_cell_bounds = []
    to_remove = []
    for idx in range(len(markers)):
        marker = markers[idx]
        if marker.type == MarkerType.MODEL:
            new_marker = tfl2sb_model_marker(
                tfl_header, mesh_cells,
                entries, marker, markers, idx, index_palette,
                tag_map, model_bounds, model_cell_bounds,
                model_map
            )
            if new_marker is None:
                to_remove.append(idx)
            else:
                markers[idx] = new_marker
        else:
            height_mesh = mesh_height(2, mesh_cells, marker.pos_x, marker.pos_y)
            if marker.pos_z < height_mesh or marker.type in [
                MarkerType.UNIT, MarkerType.SCENERY
            ]:
                # Selectively set z to mesh height + marker height for
                # some marker types or if z is below mesh
                z = marker.height + height_mesh
                h = 0
            else:
                z = marker.height + marker.pos_z
                h = 0
            new_marker = marker._replace(
                pos_z=int(z * codec.WORLD_POINT_SF),
                height=int(h * codec.WORLD_POINT_SF)
            )
            markers[idx] = new_marker
    for idx in to_remove:
        del markers[idx]

    return model_cell_bounds

def follow_action_link(action, actions, param_name):
    the_param = None
    links = None
    for param in action['parameters']:
        if param['name'] == param_name:
            the_param = param['elements'][0]
        if param['name'] == 'link':
            links = param['elements']

    while not the_param and links:
        this_links = links
        links = []
        for link in this_links:
            if link in actions:
                for link_param in actions[link]['parameters']:
                    if link_param['name'] == param_name:
                        the_param = link_param['elements'][0]
                    if param['name'] == 'link':
                        links += param['elements']

    return the_param

def cell_is_impassable(cell):
    t0, t1 = cell.terrain_type
    impass = [MeshCellTerrain.WALKING_IMPASSABLE, MeshCellTerrain.FLYING_IMPASSABLE]
    if t0 in impass and t0 in impass:
        return True
    return False

def tfl2sb_default_action_params(action):
    for (action_type, param_name, param_type, param_values) in [
        # Set TFL default values
        ('mele', 'dith', ParamType.WORLD_DISTANCE, [6]),
        ('assa', 'radi', ParamType.WORLD_DISTANCE, [50]),
        ('foll', 'radi', ParamType.WORLD_DISTANCE, [30]),
        ('foll', 'fora', ParamType.WORLD_DISTANCE, [1]),
        ('obmo', 'line', ParamType.WORLD_DISTANCE, [0.125]),
        ('plmo', 'spac', ParamType.WORLD_DISTANCE, [2]),
        ('lead', 'mrbf', ParamType.WORLD_DISTANCE, [12]),
        ('lead', 'flra', ParamType.WORLD_DISTANCE, [4]),
        ('lead', 'rata', ParamType.WORLD_DISTANCE, [4]),
        ('girl', 'prra', ParamType.WORLD_DISTANCE, [20]),
        ('girl', 'radi', ParamType.WORLD_DISTANCE, [20]),
        # Add the timd parameter to use TFL style harass
        # Note: The docs claim a guard waypoint (wayp) is needed but the code
        # doesn't seem to back that up
        ('girl', 'timd', ParamType.FLAG, [1]),
        # Add the previously hardcoded lightning tower projectile tag
        ('ligh', 'proj', ParamType.PROJECTILE, ['toli']),
        # Add the upcoming ulod param to actually update the mesh lod
        ('mece', 'ulod', ParamType.FLAG, [1]),
    ]:
        if action['type'] == action_type:
            has_param = False
            for param in action['parameters']:
                if param['name'] == param_name:
                    has_param = True
            if not has_param:
                if DEBUG:
                    print(f"{action_type.upper()}_{param_name.upper()}_DEFAULT {tfl_header.tag_id} {tfl_header.name} [{action['action_id']}] {action['name']}")
                action['parameters'].append({
                    'type': param_type,
                    'name': param_name,
                    'elements': param_values
                })

def tfl2sb_actions(
    tfl_header, dimensions, actions,
    marker_entries, markers, index_palette,
    mesh_cells, tag_map
):
    width, height = dimensions
    edge_radius = 3.875
    m2_edge_radius = edge_radius/2
    for action in actions.values():
        tfl2sb_default_action_params(action)

        # Adjust world points within the TFL mesh edge radius to be within the M2 radius
        mesh_edge_points = []
        for param in action['parameters']:
            if param['type'] == ParamType.WORLD_POINT_2D:
                for i in range(len(param['elements'])):
                    (x, y) = param['elements'][i]
                    if x < 0 or y < 0 or x > (width - 1) or y > (height - 1):
                        continue
                    new_x = x
                    new_y = y
                    x_diff = 0
                    y_diff = 0
                    x_threshold = width - edge_radius
                    x_threshold_m2 = width - m2_edge_radius
                    y_threshold = height - edge_radius
                    y_threshold_m2 = height - m2_edge_radius
                    if x < edge_radius:
                        if x >= m2_edge_radius:
                            diff = edge_radius - x
                            new_x = m2_edge_radius - (diff / 2)
                        x_diff = -1
                    if x >= x_threshold:
                        if x < x_threshold_m2:
                            diff = x - x_threshold
                            new_x = x_threshold_m2 + (diff / 2)
                        x_diff = 1
                    if y < edge_radius:
                        if y >= m2_edge_radius:
                            diff = edge_radius - y
                            new_y = m2_edge_radius - (diff / 2)
                        y_diff = -1
                    if y >= y_threshold:
                        if y < y_threshold_m2:
                            diff = y - y_threshold
                            new_y = y_threshold_m2 + (diff / 2)
                        y_diff = 1
                    if x != new_x or y != new_y:
                        param['elements'][i] = (new_x, new_y)
                        mesh_edge_points.append(param['name'])

                    # For points that aren't a polygon, assume movement/rout related
                    # We need to make sure the edge cell is passable, but only if the next cell also is
                    # These would have been a single cell in TFL but need to be modified to allow
                    # the mesh edge radius is reachable.
                    if param['name'] != 'poly' and (x_diff != 0 or y_diff != 0):
                        cell_x = utils.clamp(int(new_x), 1, width - 2)
                        cell_y = utils.clamp(int(new_y), 1, height - 2)
                        (alt, cell) = mesh_cells[cell_y][cell_x]
                        next_x = cell_x + x_diff
                        next_y = cell_y + y_diff
                        if next_x != cell_x or next_y != cell_y:
                            (_, next_cell) = mesh_cells[next_y][next_x]
                            if cell_is_impassable(cell) and cell_is_impassable(next_cell):
                                if DEBUG:
                                    print(f"PASSABLE_ROUTS {tfl_header.tag_id} [{tfl_header.name}] {action['type'].upper()}.{param['name']} {action['name']}", new_x, new_y)
                                mesh_cells[cell_y][cell_x] = (alt, cell._replace_raw(
                                    terrain_type=(MeshCellTerrain.GRASS, MeshCellTerrain.GRASS)
                                ))
        if DEBUG and mesh_edge_points:
            for param in list(set(mesh_edge_points)):
                print(f"MESH_EDGE_POSITION_FIXED {tfl_header.tag_id} [{tfl_header.name}] {action['type'].upper()}.{param} {action['name']}")

        if FIX_INVIS_OBS and action['type'] == 'ctrl':
            # Detect deleted invisible observers and add the ignor
            if 'invisible observer' in action['name']:
                is_deletion = False
                for param in action['parameters']:
                    if param['name'] == 'dele':
                        is_deletion = True
                if is_deletion:
                    print(f"FIX_INVIS_OBS {tfl_header.tag_id} {tfl_header.name} [{action['action_id']}] {action['name']}")
                    action['parameters'].append({
                        'type': ParamType.FLAG,
                        'name': 'igno',
                        'elements': [1],
                    })

        if action['type'] == 'mece':
            # Add extra points for M2's increased cells and center them
            for param in action['parameters']:
                if param['name'] == 'pnts':
                    new_points = []
                    for (x, y) in param['elements']:
                        ptx0 = math.floor(x / 2) * 2
                        pty0 = math.floor(y / 2) * 2
                        c = 0.5
                        new_points.append((ptx0+c,   pty0+c))
                        new_points.append((ptx0+1+c, pty0+c))
                        new_points.append((ptx0+c,   pty0+1+c))
                        new_points.append((ptx0+1+c, pty0+1+c))
                    param['elements'] = new_points

        if action['type'] == 'girl':
            for param in action['parameters']:
                if param['name'] == 'prra' and param['type'] == ParamType.INTEGER:
                    # prra was erroneously set to an integer in the original templates
                    # and every instance in TFL and M2 encodes it as such. The result
                    # is that the value is ignored, and a default value is used. So we
                    # set the TFL default value here as it differs from the M2 one
                    # Note: this is in addition to adding this default when it's missing
                    # handled in tfl2sb_default_action_params
                    if DEBUG:
                        print(f"GIRL_PRRA_INTEGER {tfl_header.tag_id} {tfl_header.name} [{action['action_id']}] {action['name']}")
                    param['type'] = ParamType.WORLD_DISTANCE
                    param['elements'] = [20]

        if action['type'] == 'knot':
            # Add a centerpoint to KNOT actions if they don't already have one
            m_count = 0
            pos_x = 0
            pos_y = 0
            has_cent = False
            for param in action['parameters']:
                if param['name'] == 'cent':
                    has_cent = True
                if param['name'] == 'mode':
                    for m in markers:
                        if m.type == MarkerType.MODEL and m.id in param['elements']:
                            m_count += 1
                            pos_x += m.pos_x
                            pos_y += m.pos_y
            if not has_cent and m_count:
                avg_pos_x = pos_x / m_count
                avg_pos_y = pos_y / m_count
                action['parameters'].append({
                    'type': ParamType.WORLD_POINT_2D,
                    'name': 'cent',
                    'elements': [[avg_pos_x, avg_pos_y]]
                })

def tfl2sb_cutscene(cutscene_tag, tag_map, mesh_cutscenes):
    if tag_map and cutscene_tag and cutscene_tag in tag_map.get('moov', {}):
        (cutscene_header, cutscene_tag_data) = tag_map['moov'][cutscene_tag]
        name = cutscene_header.tag_id
        mesh_cutscenes.append((str(name), myth_headers.content(cutscene_tag_data)))
        return name.encode()
    else:
        return b''

def tfl2sb_mesh(
    tfl_header, tag_content, tag_map,
    coll_map=None, vtfl=False, model_map=None
):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_mesh_header = parse_header_version(1, tfl_tag_data)
    if DEBUG:
        print('- parse mesh cells');
    (tfl_mesh_cells, cells_hash) = parse_mesh_cells(1, tfl_mesh_header, tfl_tag_data)
    if DEBUG:
        print('- parse map actions');
    (actions, _) = parse_map_actions(tfl_mesh_header, tfl_tag_data)
    if DEBUG:
        print('- parse markers');
    (marker_entries, markers, index_palette) = parse_markers_raw(tfl_mesh_header, tfl_tag_data)

    # 2. Convert to SB and set offsets
    # Convert mesh cells
    if DEBUG:
        print('- convert mesh cells');
    sb_mesh_cells = tfl2sb_cells(tfl_mesh_header, tfl_mesh_cells, tfl_tag_data)

    # submesh dimensions don't change, they get scaled differently
    submesh_width = tfl_mesh_header.submesh_width
    submesh_height = tfl_mesh_header.submesh_height
    # edge_of_mesh_buffer_zones these are in cells, so double them
    mesh_edge_top = tfl_mesh_header.mesh_edge_top * 2
    mesh_edge_left = tfl_mesh_header.mesh_edge_left * 2
    mesh_edge_bottom = tfl_mesh_header.mesh_edge_bottom * 2
    mesh_edge_right = tfl_mesh_header.mesh_edge_right * 2

    extra_flags = ExtraFlags(0)
    flags = MeshFlags(tfl_mesh_header.flags.value & SHARED_MESH_FLAG_MASK)
    if vtfl:
        flags |= MeshFlags.USES_VTFL
    if MeshFlagsTFL.CUSTOM in tfl_mesh_header.flags:
        flags |= MeshFlags.CUSTOM
    if MeshFlagsTFL.SINGLE_PLAYER_MAP in tfl_mesh_header.flags:
        flags |= MeshFlags.SINGLE_PLAYER_MAP
    if MeshFlagsTFL.SUPPORTS_UNIT_TRADING in tfl_mesh_header.flags:
        flags |= MeshFlags.SUPPORTS_UNIT_TRADING
    if MeshFlagsTFL.SUPPORTS_VETERANS in tfl_mesh_header.flags:
        flags |= MeshFlags.SUPPORTS_VETERANS
    if MeshFlagsTFL.HAS_LIMITED_TERRAIN_VISIBILITY in tfl_mesh_header.flags:
        flags |= MeshFlags.HAS_LIMITED_TERRAIN_VISIBILITY
    if MeshFlagsTFL.IS_COMPLETE in tfl_mesh_header.flags:
        flags |= MeshFlags.IS_COMPLETE
    if MeshFlagsTFL.CAN_CATCH_FIRE in tfl_mesh_header.flags:
        flags |= MeshFlags.CAN_CATCH_FIRE

    # Long awaited party doesn't have the SINGLE_PLAYER_MAP flag
    # this was how TFL prevented it from showing up in the new game dialog
    if tfl_header.tag_id == '18al':
        flags |= MeshFlags.SINGLE_PLAYER_MAP
        extra_flags |= ExtraFlags.SECRET_LEVEL

    is_solo = MeshFlags.SINGLE_PLAYER_MAP in flags

    # Convert marker positions
    if DEBUG:
        print('- converting markers')
    model_cell_bounds = tfl2sb_markers(
        tfl_header, sb_mesh_cells,
        marker_entries, markers, index_palette,
        tag_map, is_solo, model_map
    )

    # Convert map actions
    if DEBUG:
        print('- converting map actions')
    tfl2sb_actions(
        tfl_header, mesh_dimensions(2, tfl_mesh_header), actions,
        marker_entries, markers, index_palette,
        sb_mesh_cells, tag_map
    )

    # Encode mesh cells
    if DEBUG:
        print('- encoding mesh cells');
    sb_tag_content = bytearray()
    encode_mesh_cells(sb_mesh_cells, sb_tag_content)
    mesh_size = len(sb_tag_content)
    if DEBUG:
        print('- mesh_size', mesh_size, len(sb_tag_content))

    # Converted markers
    marker_palette_entries = len(marker_entries)
    marker_count = len(markers)
    marker_palette_data = marker_entries.value
    marker_data = markers.value
    marker_palette_size = len(marker_palette_data)
    marker_palette_offset = len(sb_tag_content)
    sb_tag_content += marker_palette_data
    if DEBUG:
        print('- marker_palette_size', marker_palette_size, len(marker_palette_data), len(sb_tag_content))

    markers_size = len(marker_data)
    markers_offset = len(sb_tag_content)
    sb_tag_content += marker_data
    if DEBUG:
        print('- markers_size', markers_size, len(marker_data), len(sb_tag_content))

    # Converted: Actions
    (map_action_count, map_action_data) = encode_map_action_data(2, actions)
    map_action_buffer_size = len(map_action_data)
    map_actions_offset = len(sb_tag_content)
    sb_tag_content += map_action_data
    if DEBUG:
        print('- map_action_buffer_size', map_action_buffer_size, len(map_action_data), len(sb_tag_content))

    # Unchanged: Media coverage
    media_coverage_region_size = tfl_mesh_header.media_coverage_region_size
    media_coverage_region_start = get_offset(tfl_mesh_header.media_coverage_region_offset)
    media_coverage_region_end = media_coverage_region_start + media_coverage_region_size
    media_coverage_region_offset = len(sb_tag_content)
    media_coverage_region_data = tfl_tag_data[media_coverage_region_start:media_coverage_region_end]
    sb_tag_content += media_coverage_region_data
    if DEBUG:
        print('- media_coverage_region_size', media_coverage_region_size, len(media_coverage_region_data), len(sb_tag_content))

    # Convert Mesh LOD
    mesh_LOD_data = recalculate_LOD(tfl_mesh_header, sb_mesh_cells, model_cell_bounds)
    mesh_LOD_data_size = len(mesh_LOD_data)
    mesh_LOD_data_offset = len(sb_tag_content)
    sb_tag_content += mesh_LOD_data
    if DEBUG:
        print('- mesh_LOD_data_size', mesh_LOD_data_size, len(mesh_LOD_data), len(sb_tag_content))

    connectors_offset = len(sb_tag_content)
    editor_data_offset = len(sb_tag_content)

    data_size = len(sb_tag_content)

    if DEBUG:
        print('- data_size', data_size)

    tfl_tint = tfl_mesh_header.global_tint_color
    (sb_tint, sb_tint_fraction) = utils.tfl2sb_tint(
        (tfl_tint.r.value, tfl_tint.g.value, tfl_tint.b.value),
        tfl_mesh_header.global_tint_fraction
    )
    sb_tint_color = codec.input_codec(codec.ColorFmt)(
        r=sb_tint[0],
        g=sb_tint[1],
        b=sb_tint[2],
        flags=tfl_tint.flags.value
    )

    # if DEBUG:
    #     if utils.maybe_map(tfl_mesh_header.landscape_collection_tag, coll_map) != tfl_mesh_header.landscape_collection_tag:
    #         print('SWAPMAP MESH landscape', tfl_mesh_header.landscape_collection_tag, utils.maybe_map(tfl_mesh_header.landscape_collection_tag, coll_map))
    #     if utils.maybe_map(tfl_mesh_header.overhead_map_collection_tag, coll_map) != tfl_mesh_header.overhead_map_collection_tag:
    #         print('SWAPMAP MESH overhead', tfl_mesh_header.overhead_map_collection_tag, utils.maybe_map(tfl_mesh_header.overhead_map_collection_tag, coll_map))
    #     if utils.maybe_map(tfl_mesh_header.postgame_collection_tag, coll_map) != tfl_mesh_header.postgame_collection_tag:
    #         print('SWAPMAP MESH postgame', tfl_mesh_header.postgame_collection_tag, utils.maybe_map(tfl_mesh_header.postgame_collection_tag, coll_map))
    #     if utils.maybe_map(tfl_mesh_header.pregame_collection_tag, coll_map) != tfl_mesh_header.pregame_collection_tag:
    #         print('SWAPMAP MESH pregame', tfl_mesh_header.pregame_collection_tag, utils.maybe_map(tfl_mesh_header.pregame_collection_tag, coll_map))

    # Convert cutscenes
    mesh_cutscenes = []


    if STOCK and tfl_header.tag_id == '00tm':
        # Add the prologue cutscene to the training map
        cutscene_pregame = tfl2sb_cutscene('00pr', tag_map, mesh_cutscenes)
    else:
        cutscene_pregame = tfl2sb_cutscene(
            tfl_mesh_header.cutscene_tag_pregame, tag_map, mesh_cutscenes
        )
    cutscene_success = tfl2sb_cutscene(
        tfl_mesh_header.cutscene_tag_success, tag_map, mesh_cutscenes
    )
    cutscene_failure = tfl2sb_cutscene(
        tfl_mesh_header.cutscene_tag_failure, tag_map, mesh_cutscenes
    )

    all_on = b'\xff' * 4
    sb_mesh_header = codec.input_codec(MeshHeaderFmt)(

        # SB values that didn't exist in TFL
        # Default values from loathing for color grading aren't appropriate for TFL
        # dark_fraction=int(0.9 * codec.SHORT_FIXED_SF), # loathing default for m2
        # light_fraction=int(0.1 * codec.SHORT_FIXED_SF),
        # dark_color=b'\x00\x00\x00\x00\x0f\x5c\x00\x00',
        # light_color=b'\xff\xff\xa1\x47\x00\x00\x00\x00',
        # transition_point=int(0.95 * codec.FIXED_SF),
        dark_fraction=codec.SHORT_FIXED_SF,
        light_fraction=0,
        dark_color=b'\x00' * 8,
        light_color=b'\xff' * 8,
        transition_point=codec.FIXED_SF,
        ceiling_height=2048,

        # Map to existing port tag id, for detail matching
        landscape_collection_tag=utils.maybe_map(tfl_mesh_header.landscape_collection_tag, coll_map),
        overhead_map_collection_tag=utils.maybe_map(tfl_mesh_header.overhead_map_collection_tag, coll_map),
        postgame_collection_tag=utils.maybe_map(tfl_mesh_header.postgame_collection_tag, coll_map),
        pregame_collection_tag=utils.maybe_map(tfl_mesh_header.pregame_collection_tag, coll_map),

        # Rest of these linked tags copied as-is for now
        # Might need to be rewritten if any clashes, or to match Patch Unity
        mesh_lighting_tag=tfl_mesh_header.mesh_lighting_tag,
        media_tag=tfl_mesh_header.media_tag,
        particle_system_tag=tfl_mesh_header.particle_system_tag,
        global_ambient_sound_tag=tfl_mesh_header.global_ambient_sound_tag,
        map_description_string_list_tag=tfl_mesh_header.map_description_string_list_tag,
        pregame_storyline_tag=tfl_mesh_header.pregame_storyline_tag,
        storyline_string_tags_2=tfl_mesh_header.storyline_string_tags_2,
        storyline_string_tags_3=tfl_mesh_header.storyline_string_tags_3,
        storyline_string_tags_4=tfl_mesh_header.storyline_string_tags_4,
        wind_tag=tfl_mesh_header.wind_tag,
        screen_collection_tags_1=tfl_mesh_header.screen_collection_tags_1,
        screen_collection_tags_2=tfl_mesh_header.screen_collection_tags_2,
        screen_collection_tags_3=tfl_mesh_header.screen_collection_tags_3,
        picture_caption_string_list_tag=tfl_mesh_header.picture_caption_string_list_tag,
        narration_sound_tag=tfl_mesh_header.narration_sound_tag,
        win_ambient_sound_tag=tfl_mesh_header.win_ambient_sound_tag,
        loss_ambient_sound_tag=tfl_mesh_header.loss_ambient_sound_tag,
        next_mesh=tfl_mesh_header.next_mesh,
        next_mesh_alternate=tfl_mesh_header.next_mesh_alternate,

        # Mesh values converted as-is
        team_count=tfl_mesh_header.team_count,
        blood_color=tfl_mesh_header.blood_color.value,

        # Converted
        flags=flags,
        global_tint_color=sb_tint_color.value,
        global_tint_fraction=sb_tint_fraction,

        submesh_width=submesh_width,
        submesh_height=submesh_height,
        mesh_size=mesh_size,
        # edge_of_mesh_buffer_zones
        mesh_edge_top=mesh_edge_top,
        mesh_edge_left=mesh_edge_left,
        mesh_edge_bottom=mesh_edge_bottom,
        mesh_edge_right=mesh_edge_right,
        
        # Offsets
        mesh_offset=0,
        
        data_offset=MESH_HEADER_SIZE,
        data_size=data_size,
        
        # Unchanged
        marker_palette_entries=marker_palette_entries,
        marker_palette_offset=marker_palette_offset,
        marker_palette_size=marker_palette_size,
        marker_count=marker_count,
        markers_offset=markers_offset,
        markers_size=markers_size,

        # Converted
        map_action_count=map_action_count,
        map_actions_offset=map_actions_offset,
        map_action_buffer_size=map_action_buffer_size,

        # Unchanged
        media_coverage_region_offset=media_coverage_region_offset,
        media_coverage_region_size=media_coverage_region_size,

        # Converted
        mesh_LOD_data_offset=mesh_LOD_data_offset,
        mesh_LOD_data_size=mesh_LOD_data_size,

        # Didn't exist
        connector_count=0,
        connectors_offset=connectors_offset,
        connectors_size=0,

        min_vtfl_version=0,
        # Support 1.8.5
        max_vtfl_version=1,

        # Cutscenes converted from tag to file
        cutscene_tag_pregame=b'',
        cutscene_tag_success=b'',
        cutscene_tag_failure=b'',
        cutscene_file_pregame=cutscene_pregame,
        cutscene_file_success=cutscene_success,
        cutscene_file_failure=cutscene_failure,

        # Default empty values, not present in TFL
        connector_tag=all_on,
        pad=0,
        reverb_environment=-1,
        reverb_volume=0,
        reverb_decay_time=0,
        reverb_damping=0,
        hints_string_list_tag=all_on,
        fog_color=b'\xff' * 6 + b'\0\0',
        fog_density=0,
        difficulty_level_override_string_list_tag=all_on,
        team_names_override_string_list_tag=all_on,
        plugin_name=b'',
        extra_flags=extra_flags.value,
        win_narration_collection_tag=all_on,
        loss_narration_collection_tag=all_on,
        win_narration_storyline_tag_tag=all_on,
        loss_narration_storyline_tag=all_on,
        win_narration_caption_string_list_tag=all_on,
        loss_narration_caption_string_list_tag=all_on,
        win_narration_sound_tag=all_on,
        loss_narration_sound_tag=all_on,
        minimum_zoom_factor=0,
        editor_data_cookie=all_on,
        editor_data_size=0,
        editor_data_offset=editor_data_offset,

        # Unused
        # teams_offset
        # teams_size
        # annotation_count
        # annotation_offset
        # annotation_size
    )
    sb_full_content = sb_mesh_header.value + bytes(sb_tag_content)

    # Strip extra color map bitmaps
    cmap_tag = codec.String(sb_mesh_header.landscape_collection_tag)
    if cmap_tag in tag_map.get('.256', {}):
        (cmap_header, cmap_tag_data) = tag_map['.256'][cmap_tag]
        new_cmap_data = myth_collection.trim_landscape_tiles(
            tfl_header,
            cmap_tag_data,
            sb_mesh_header.submesh_width,
            sb_mesh_header.submesh_height
        )
        tag_map['.256'][cmap_tag] = cmap_header, new_cmap_data

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)._replace(
        version=11
    )
    return (sb_header, sb_full_content, mesh_cutscenes)

def build_action_backrefs(actions):
    backrefs = {}
    for (action_id, action) in actions.items():
        for param_i, param in enumerate(action['parameters']):
            for elem_i, element in enumerate(param['elements']):
                if param['type'] == ParamType.ACTION_IDENTIFIER:
                    if element in actions:
                        if element not in backrefs:
                            backrefs[element] = []
                        backrefs[element].append((action_id, param['name'], param_i, elem_i))
    return backrefs

def action_param_is_activator(param):
    return param in [
        'acoa', 'acoe', 'acof', 'acos', 'acot', 'acod', 'acer', 'acin', 'acmp', 'trsi'
    ]

def encode_map_action_param(game_version, param):
    param_type =  param['type']
    param_elems = param['elements']
    num_elems = len(param_elems)

    if param_type == ParamType.STRING:
        string_enc = codec.encode_string(param_elems[0])
        elem_count = len(string_enc) + 1
        align_string_len = align(4, elem_count)
        elem_struct = f'{align_string_len}s'
        elem_values = [codec.encode_string(param_elems[0])]
    elif param_type in [ParamType.SOUND, ParamType.FIELD_NAME, ParamType.PROJECTILE]:
        elem_count = num_elems
        elem_struct = num_elems * '4s'
        elem_values = [codec.encode_string(elem) for elem in param_elems]
    elif param_type == ParamType.WORLD_POINT_2D:
        elem_count = num_elems
        elem_struct = f'{num_elems * 2}L'
        elem_values = [round(val * codec.WORLD_POINT_SF) for pair in param_elems for val in pair]
    elif param_type == ParamType.WORLD_POINT_3D:
        elem_count = num_elems
        elem_struct = f'{num_elems * 3}L'
        elem_values = [round(val * codec.WORLD_POINT_SF) for pair in param_elems for val in pair]
    elif param_type == ParamType.FIXED:
        elem_count = num_elems
        elem_struct = f'{num_elems}L'
        elem_values = [round(val * codec.FIXED_SF) for val in param_elems]
    elif param_type == ParamType.INTEGER:
        elem_count = num_elems
        elem_struct = f'{num_elems}l'
        elem_values = param_elems
    elif param_type == ParamType.WORLD_DISTANCE:
        elem_count = num_elems
        elem_struct = f'{num_elems}L'
        elem_values = [round(val * codec.WORLD_POINT_SF) for val in param_elems]
    elif param_type == ParamType.FLAG:
        elem_count = num_elems
        align_struct_len = align(4, num_elems)
        num_pad = align_struct_len - num_elems
        elem_struct = f'{num_elems}?{num_pad}x'
        elem_values = param_elems
    else:
        if param_type == ParamType.ANGLE:
            elem_values = [round(val * codec.ANGLE_SF) for val in param_elems]
        else:
            elem_values = param_elems
        elem_count = num_elems
        align_struct_len = align(2, num_elems)
        num_pad = align_struct_len - num_elems
        elem_struct = f'{num_elems}H{2 * num_pad}x'

    return struct.pack(
        f'>H H 4s {elem_struct}',
        encode_param_type(game_version, param_type), elem_count, codec.encode_string(param['name']),
        *elem_values
    )

def encode_map_action_data(game_version, actions):
    action_data = b''
    all_param_data = b''
    param_offset = 0
    for action_id, action in actions.items():
        param_data = b''
        num_params = len(action['parameters'])
        if action['name']:
            param_data += encode_map_action_param(game_version, {
                'type': ParamType.STRING,
                'name': 'name',
                'elements': [action['name']]
            })
            num_params += 1
        for param in action['parameters']:
            param_data += encode_map_action_param(game_version, param)

        this_action_data = (
            action_id,
            action['expiration_mode'],
            action['type'],
            action['flags'],
            action['trigger_time_lower_bound'],
            action['trigger_time_delta'],
            num_params,
            len(param_data),
            param_offset,
            action['indent']
        )
        action_data += codec.encode_data(ActionHeadFmt, this_action_data)
        all_param_data += param_data

        param_offset = param_offset + len(param_data)
    return (len(actions), action_data + all_param_data)

def rewrite_action_data(map_action_count, map_action_data, current_mesh_tag_data):
    mesh_header = parse_header(current_mesh_tag_data)
    tag_header = myth_headers.parse_header(current_mesh_tag_data)

    # Insert new action data into current data
    current_action_start = get_offset(mesh_header.map_actions_offset)
    current_action_end = current_action_start + mesh_header.map_action_buffer_size
    new_mesh_data = (
        current_mesh_tag_data[get_offset(0):current_action_start]
        + map_action_data
        + current_mesh_tag_data[current_action_end:]
    )
    mesh_data_size = len(new_mesh_data)

    # Adjust following sizes and offsets

    # Actions
    map_action_buffer_size = len(map_action_data)

    # Media coverage
    media_coverage_region_offset = mesh_header.map_actions_offset + map_action_buffer_size

    # Mesh LOD
    mesh_LOD_data_offset = media_coverage_region_offset + mesh_header.media_coverage_region_size

    # Connectors
    connectors_offset = mesh_LOD_data_offset + mesh_header.mesh_LOD_data_size

    # Editor data
    editor_data_offset = connectors_offset + mesh_header.connectors_size

    new_mesh_header = mesh_header._replace(
        data_size=mesh_data_size,
        map_action_count=map_action_count,
        map_action_buffer_size=map_action_buffer_size,
        media_coverage_region_offset=media_coverage_region_offset,
        mesh_LOD_data_offset=mesh_LOD_data_offset,
        connectors_offset=connectors_offset,
        editor_data_offset=editor_data_offset
    )
    new_mesh_header_data = new_mesh_header.value
    new_mesh_header_size = len(new_mesh_header_data)
    new_tag_data_size = new_mesh_header_size + mesh_data_size

    # Adjust tag header size
    new_tag_header = myth_headers.normalise_tag_header(
        tag_header,
        tag_data_size=new_tag_data_size
    )

    if DEBUG:
        print(
            f"""Updated tag values
                tag_header.tag_data_size = {tag_header.tag_data_size} -> {new_tag_header.tag_data_size}
                   mesh_header.data_size = {mesh_header.data_size} -> {new_mesh_header.data_size}
      mesh_header.map_action_buffer_size = {mesh_header.map_action_buffer_size} -> {new_mesh_header.map_action_buffer_size}
mesh_header.media_coverage_region_offset = {mesh_header.media_coverage_region_offset} -> {new_mesh_header.media_coverage_region_offset}
        mesh_header.mesh_LOD_data_offset = {mesh_header.mesh_LOD_data_offset} -> {new_mesh_header.mesh_LOD_data_offset}
           mesh_header.connectors_offset = {mesh_header.connectors_offset} -> {new_mesh_header.connectors_offset}"""
        )

    return (
        new_tag_header.value
        + new_mesh_header_data
        + new_mesh_data
    )

def encode_map_actions(mesh_tag_data, actions):
    tag_header = myth_headers.parse_header(mesh_tag_data)
    (map_action_count, map_action_data) = encode_map_action_data(myth_headers.game_version(tag_header), actions)
    return rewrite_action_data(map_action_count, map_action_data, mesh_tag_data)

def parse_map_actions(mesh_header, data):
    tag_header = myth_headers.parse_header(data)
    game_version = myth_headers.game_version(tag_header)
    map_action_start = get_offset(mesh_header.map_actions_offset)
    map_action_end = map_action_start + mesh_header.map_action_buffer_size
    map_action_data = data[map_action_start:map_action_end]

    num_actions = mesh_header.map_action_count

    action_head_end = num_actions * ACTION_HEAD_SIZE
    action_data_end = 0
    ends = [0]
    actions = OrderedDict()
    for action_head in codec.iter_decode(
        0, num_actions,
        ActionHeadFmt, map_action_data
    ):
        action_data_start = action_head_end + action_head.offset
        action_data_end = action_data_start + action_head.size
        action_data = map_action_data[action_data_start:action_data_end]

        param_remain = action_head.num_params
        param_start = 0
        name = ''
        parameters = []
        while param_remain:
            param_head_end = param_start + 8
            param_head_data = action_data[param_start:param_head_end]
            
            (param_type, num_elems, param_name) = struct.unpack(">H H 4s", param_head_data)

            param_name = codec.decode_string(param_name)

            if DEBUG_ACTIONS:
                print(action_head.id, action_head.type, param_head_data.hex(), param_name, param_type, end=' ')

            param_type = parse_param_type(game_version, param_type)
            scale_factor = None

            if param_type == ParamType.STRING:
                align_num_elems = align(4, num_elems)
                param_bytes = align_num_elems
                param_struct = f'{align_num_elems}s'
            elif param_type in [ParamType.SOUND, ParamType.FIELD_NAME, ParamType.PROJECTILE]:
                param_bytes = num_elems * 4
                param_struct = num_elems * '4s'
            elif param_type == ParamType.WORLD_POINT_2D:
                num_elems = (num_elems * 2)
                param_bytes = num_elems * 4
                scale_factor = codec.WORLD_POINT_SF
                param_struct = f'{num_elems}L'
            elif param_type == ParamType.WORLD_POINT_3D:
                num_elems = (num_elems * 3)
                param_bytes = num_elems * 4
                scale_factor = codec.WORLD_POINT_SF
                param_struct = f'{num_elems}L'
            elif param_type == ParamType.FIXED:
                param_bytes = num_elems * 4
                scale_factor = codec.FIXED_SF
                param_struct = f'{num_elems}L'
            elif param_type == ParamType.INTEGER:
                param_bytes = num_elems * 4
                param_struct = f'{num_elems}l'
            elif param_type == ParamType.WORLD_DISTANCE:
                param_bytes = num_elems * 4
                scale_factor = codec.WORLD_POINT_SF
                param_struct = f'{num_elems}L'
            elif param_type == ParamType.FLAG:
                align_num_elems = align(4, num_elems)
                param_bytes = align_num_elems
                param_struct = f'{align_num_elems}?'
            else:
                if param_type == ParamType.ANGLE:
                    scale_factor = codec.ANGLE_SF
                align_num_elems = align(2, num_elems)
                param_bytes = align_num_elems * 2
                param_struct = f'{align_num_elems}H'

            param_end = param_head_end + param_bytes
            param_data = action_data[param_head_end:param_end]
            param_fmt = f">{param_struct}"
            if DEBUG_ACTIONS:
                print(param_type, param_fmt, param_data.hex(), param_bytes, len(param_data))
            param_elems = struct.unpack(param_fmt, param_data)

            # Post process
            remainder = None
            if param_type == ParamType.STRING:
                remainder = param_elems[0][num_elems:]
                param_elems = codec.decode_string(param_elems[0][:num_elems])
            elif param_type in [ParamType.SOUND, ParamType.FIELD_NAME, ParamType.PROJECTILE]:
                remainder = param_elems[num_elems:]
                param_elems = [codec.decode_string(elem) for elem in param_elems[:num_elems]]
            elif param_type == ParamType.FLAG:
                # Only look at the first byte
                remainder = param_elems[1:]
                if len(param_elems):
                    param_elems = param_elems[0]
                else:
                    param_elems = True
            else:
                remainder = param_elems[num_elems:]
                param_elems = param_elems[:num_elems]

            if scale_factor:
                param_elems = [round(p / scale_factor, 4) for p in param_elems]

            if param_type == ParamType.WORLD_POINT_2D:
                world_points = []
                for i in range(0, len(param_elems), 2):
                    world_points.append((param_elems[i], param_elems[i+1]))
                param_elems = world_points

            if param_type == ParamType.WORLD_POINT_3D:
                world_points = []
                for i in range(0, len(param_elems), 3):
                    world_points.append((param_elems[i], param_elems[i+1], param_elems[i+2]))
                param_elems = world_points

            if DEBUG_ACTIONS:
                print(f'{param_remain:<3} {param_type} [{num_elems}] {param_elems} {remainder}', param_fmt, param_data.hex())

            if param_name == 'name':
                name = param_elems
            else:
                if hasattr(param_elems, '__iter__'):
                    param_elems = list(param_elems)
                else:
                    param_elems = [param_elems]

                parameters.append({
                    'type': param_type,
                    'name': param_name,
                    'elements': param_elems
                })

            param_start = param_end
            param_remain = param_remain - 1

        ends.append(action_data_end)

        actions[action_head.id] = {
            'type': action_head.type,
            'action_id': action_head.id,
            'expiration_mode': action_head.expiration_mode,
            'name': name,
            'flags': action_head.flags,
            'trigger_time_lower_bound': action_head.trigger_time_lower_bound,
            'trigger_time_delta': action_head.trigger_time_delta,
            'parameters': parameters,
            'indent': action_head.indent,
        }
    action_remainder = map_action_data[max(ends):]
    return (actions, action_remainder)
