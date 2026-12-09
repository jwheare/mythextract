#!/usr/bin/env python3
import enum
import struct
import os

import loadtags
import utils
import codec
import myth_headers
import myth_object

DEBUG = (os.environ.get('DEBUG') == '1')

ConnectorFmt = ('Connector', [
    ('L', 'flags'),
    ('4s', 'collection_reference_tag'),
    ('h', 'normal_sequence_index'),
    ('h', 'origin_object_height_fraction'),
    ('h', 'distance_between_interpolants'),
    ('h', 'damaged_sequence_index'),
    ('16x', None),
])

ParticleSysFmt = ('ParticleSys', [
    ('L', 'flags'),
    ('4s', 'collection_reference_tag'),
    ('L', 'minimum_view_distance', codec.World),
    ('L', 'transparency_rolloff_point', codec.World),
    ('L', 'transparency_cutoff_point', codec.World),
    ('h', 'sequence_index'),
    ('H', 'number_of_particles'),
    ('H', 'maximum_particle_number_delta'), # unused
    ('H', 'scale', codec.ShortFixed),
    ('l', 'velocity_lower_bound_i', codec.Fixed),
    ('l', 'velocity_lower_bound_j', codec.Fixed),
    ('l', 'velocity_lower_bound_k', codec.Fixed),
    ('l', 'velocity_delta_i', codec.fixed_delta('velocity_lower_bound_i')),
    ('l', 'velocity_delta_j', codec.fixed_delta('velocity_lower_bound_j')),
    ('l', 'velocity_delta_k', codec.fixed_delta('velocity_lower_bound_k')),
    ('H', 'x0_particle_number', codec.ShortFixed),
    ('H', 'x1_particle_number', codec.ShortFixed),
    ('H', 'y0_particle_number', codec.ShortFixed),
    ('H', 'y1_particle_number', codec.ShortFixed),
    ('H', 'not_snowing_duration_lower_bound', codec.Time),
    ('H', 'not_snowing_duration_delta', codec.time_delta('not_snowing_duration_lower_bound')),
    ('H', 'not_snowing_value_lower_bound', codec.ShortPercent),
    ('H', 'not_snowing_value_delta', codec.short_percent_delta('not_snowing_value_lower_bound')),
    ('H', 'not_snowing_transition_lower_bound', codec.Time),
    ('H', 'not_snowing_transition_delta', codec.time_delta('not_snowing_transition_lower_bound')),
    ('H', 'snowing_duration_lower_bound', codec.Time),
    ('H', 'snowing_duration_delta', codec.time_delta('snowing_duration_lower_bound')),
    ('H', 'snowing_value_lower_bound', codec.ShortPercent),
    ('H', 'snowing_value_delta', codec.short_percent_delta('snowing_value_lower_bound')),
    ('H', 'snowing_transition_lower_bound', codec.Time),
    ('H', 'snowing_transition_transition_delta', codec.time_delta('snowing_transition_lower_bound')),
    ('4s', 'ambient_sound_tag'),
    ('4s', 'splash_local_projectile_group_tag'),
    ('H', 'box_width'),
    ('h', 'box_top_height', codec.World),
    ('h', 'box_bottom_height', codec.World),
    ('H', 'max_splashes_per_cell'), # TFL default: 4
    ('H', 'time_between_building_effects'), # TFL default: 3
    ('26x', None),
])

MAX_MEDIA_PRGR = 16
MediaFmt = ('Media', [
    ('l', 'flags'),
    ('4s', 'collection_reference_tag'),
    ('16x', None), # TFL sequence indexes - unused
    ('64s', 'projectile_group_tags', codec.list_pack('MediaPgrTags', MAX_MEDIA_PRGR, '>4s')),
    ('h', 'reflection_tint_fraction'),
    ('8s', 'reflection_tint_color'),
    ('h', 'surface_effect_density'),
    ('4s', 'surface_effect_local_projectile_group_tag'),
    ('h', 'wobble_magnitude_i'),
    ('h', 'wobble_magnitude_j'),
    ('h', 'wobble_magnitude_k'),
    ('h', 'wobble_phase_multiplier_i'),
    ('h', 'wobble_phase_multiplier_j'),
    ('h', 'wobble_phase_multiplier_k'),
    # SB only
    ('h', 'effects_per_cell'), # TFL default: 4
    ('h', 'time_between_building_effects'), # TFL default: 3
    ('h', 'reflection_transparency'),
    ('134x', None),
])

WindFmt = ('Wind', [
    ('L', 'flags'),
    ('l', 'time_between_adjustments_lower_bound', codec.Time),
    ('l', 'time_between_adjustments_delta', codec.time_delta('time_between_adjustments_lower_bound')),
    ('l', 'maximum_adjustment_per_tick', codec.Fixed),
    ('l', 'velocity_lower_bound_i', codec.Fixed),
    ('l', 'velocity_lower_bound_j', codec.Fixed),
    ('l', 'velocity_lower_bound_k', codec.Fixed),
    ('l', 'velocity_delta_i', codec.fixed_delta('velocity_lower_bound_i')),
    ('l', 'velocity_delta_j', codec.fixed_delta('velocity_lower_bound_j')),
    ('l', 'velocity_delta_k', codec.fixed_delta('velocity_lower_bound_k')),
    ('4x', None),
    ('24x', None),
    ('60x', None),
])

MeshLightingFmt = ('MeshLighting', [
    # direction of incident light (.k<0)
    ('l', 'incident_light_i', codec.Fixed),
    ('l', 'incident_light_j', codec.Fixed),
    ('l', 'incident_light_k', codec.Fixed),

    # The diffuse light intensity ranges from 0.0 to maximum_diffuse_light_intensity.
    # (ambient_light_intensity +  diffuse_light_intensity) is pinned
    # between 0.0 and maximum_total_light_intensity.
    ('l', 'ambient_light_intensity', codec.Fixed),
    ('l', 'maximum_diffuse_light_intensity', codec.Fixed),

    # when a pixel is shaded by the model, it 
    # gets this value for the diffuse light intensity. 
    ('l', 'model_shading_diffuse_light_intensity', codec.Fixed), 
    ('l', 'maximum_total_light_intensity', codec.Fixed), # [0.0,1.0]

    ('h', 'maximum_shadow_distance'), # in mesh texture pixels
    
    ('h', 'filter_width'),
    ('f', 'gaussian_width'),
    
    ('28x', None),
])

MeshLightingFmtTFL = ('MeshLightingFmtTFL', [
    ('f', 'light_distance_to_radius_ratio'), # distance to sun divided by radius of sun

    # direction of incident light (.k<0)
    ('f', 'incident_light_i'),
    ('f', 'incident_light_j'),
    ('f', 'incident_light_k'),

    ('h', 'maximum_shadow_distance'), # in mesh texture pixels
    ('h', 'fully_shadowed_depth', codec.WorldTFL), # depth under a hill at which we are fully shadowed
    ('f', 'minimum_shadow_intensity'), # [0.0,1.0]

    ('f', 'minimum_ambient_dot_product'),
    ('f', 'maximum_ambient_dot_product'), # [-1.0,1.0]
    ('f', 'minimum_ambient_intensity'),
    ('f', 'maximum_ambient_intensity'), # [0.0,1.0]

    ('h', 'coastline_radius'), # in mesh texture pixels
    ('2x', None),
    ('f', 'minimum_coastline_intensity'),
    ('f', 'maximum_coastline_intensity'), # [0.0,1.0]
    
    ('h', 'maximum_depth', codec.WorldTFL), # positive world units
    ('2x', None),
    ('f', 'minimum_depth_intensity'),
    ('f', 'maximum_depth_intensity'), # [0.0,1.0]
    
    ('f', 'incident_model_light_i'),
    ('f', 'incident_model_light_j'),
    ('f', 'incident_model_light_k'),
    
    ('52x', None),
])

class MeshEffectFlags(enum.Flag, boundary=enum.CONFORM):
    IS_INVERTED = enum.auto()
    HAS_SHOCKWAVE = enum.auto() # only used for warlock (TFL: IS_VOLCANO - not used in TFL tags)

MeshEffectFmt = ('MeshEffect', [
    ('l', 'flags', MeshEffectFlags),
    ('h', 'amplitude', codec.World),
    
    ('h', 'cutoff_radius', codec.World),
    ('h', 'dissipation', codec.ShortFixed),

    ('h', 'velocity', codec.World),
    ('h', 'epicenter_offset', codec.World),

    ('h', 'camera_shaking_type'),

    ('4s', 'collection_reference_tag'),
    ('h', 'sequence_index'),
    ('h', 'number_of_radial_points'),

    ('h', 'shockwave_thickness', codec.World),
    ('h', 'shockwave_height_offset', codec.World),

    ('8x', None),
])

MeshEffectFmtTFL = ('MeshEffectTFL', [
    ('l', 'flags', MeshEffectFlags),
    ('h', 'amplitude', codec.WorldTFL),
    
    ('2x', None),
    ('l', 'velocity', codec.Fixed),
    
    ('f', 'dissipation'),
    ('h', 'cutoff_radius'),
    
    ('2x', None),
    ('l', 'epicenter_offset', codec.Fixed),

    ('8x', None),
])

MAX_SCENERY_PRGR = 4
MAX_SCENERY_SEQ = 6

class SceneryFlag(enum.Flag, boundary=enum.CONFORM):
    IS_SOLID = enum.auto()
    HAS_RANDOM_FACING = enum.auto()
    IS_LARGE_OBJECT = enum.auto()
    IS_NETGAME_FLAG = enum.auto()
    RESPECTS_MONSTER_VISIBILITY = enum.auto()
    ADJUSTS_MODEL_PERMUTATION = enum.auto()
    # SB only
    ANIMATES = enum.auto()
    MARKS_TERRAIN_IMPASSABLE = enum.auto()
    VITALITY_AFFECTS_MODEL_ANIMATION = enum.auto()
    DESTRUCTION_STARTS_MODEL_ANIMATION = enum.auto()

def scen_netgame_info(scenery):
    if SceneryFlag.IS_NETGAME_FLAG in scenery.flags:
        fn = scenery.netgame_flag_number
        return (
            scenery.valid_netgame_scoring_type,
            fn + 1 if fn >= 0 else fn
        )
    return None

def scen_terrain_impassable(scenery):
    return SceneryFlag.MARKS_TERRAIN_IMPASSABLE in scenery.flags

SceneryFmt = ('Scenery', [
    ('l', 'flags', SceneryFlag),
    ('4s', 'collection_reference_tag'),
    ('4s', 'object_tag'),
    ('4s', 'projectile_tag'),
    ('h', 'valid_netgame_scoring_type'),
    ('h', 'netgame_flag_number'),
    ('4x', None),
    ('16s', 'projectile_group_tags', codec.list_pack(
        'SceneryPgrTags', MAX_SCENERY_PRGR, '>4s',
        filter_fun=lambda _self, t: not codec.all_on(t),
        empty_value=struct.pack('>l', -1)
    )),
    ('12s', 'sequence_indexes', codec.list_pack(
        'ScenerySeqIndexes', MAX_SCENERY_SEQ, '>h'
    )),
    ('h', 'model_permutation_delta'),
    ('58x', None),
    ('8s', 'projectile_group_types', codec.list_pack(
        'SceneryPgrTypes', MAX_SCENERY_PRGR, '>h'
    )),
    # runtime
    ('8x', None),
])

SceneryFmtTFL = ('Scenery', [
    ('l', 'flags', SceneryFlag),
    ('4x', None),
    ('4s', 'collection_reference_tag'),
    ('12x', None),
    ('4s', 'object_tag'),
    ('4s', 'projectile_tag'),

    ('H', 'maximum_safe_acceleration', codec.World),
    ('h', 'object_scale_lower_bound', codec.ShortFixed),
    ('h', 'object_scale_delta', codec.short_fixed_delta('object_scale_lower_bound')),

    ('h', 'valid_netgame_scoring_type'),
    ('h', 'netgame_flag_number'),

    ('H', 'acceleration_detonation_fraction', codec.ShortPercent),

    ('16s', 'projectile_group_tags', codec.list_pack(
        'SceneryPgrTags', MAX_SCENERY_PRGR, '>4s',
        filter_fun=lambda _self, t: not codec.all_on(t),
        empty_value=struct.pack('>l', -1)
    )),
    ('12s', 'sequence_indexes', codec.list_pack(
        'ScenerySeqIndexes', MAX_SCENERY_SEQ, '>h'
    )),
    ('h', 'model_permutation_delta'),

    ('38x', None),

    ('8s', 'projectile_group_types', codec.list_pack(
        'SceneryPgrTypes', MAX_SCENERY_PRGR, '>h'
    )),
    # runtime
    ('8x', None),
])

def parse_connector(data):
    return myth_headers.parse_tag(ConnectorFmt, data)

def tfl2sb_particle_sys(tfl_header, tag_content):
    sb_header = myth_headers.tfl2sb(tfl_header, tag_content)
    tfl_part = myth_headers.parse_tag_content(ParticleSysFmt, tag_content)
    sb_part = tfl_part._replace(
        # World scaling
        minimum_view_distance=tfl_part.minimum_view_distance.value * 2,
        transparency_rolloff_point=tfl_part.transparency_rolloff_point.value * 2,
        transparency_cutoff_point=tfl_part.transparency_cutoff_point.value * 2,

        # Hard coded in TFL, scale x 2 for M2
        box_width=8,
        box_top_height=6 * codec.WORLD_POINT_SF,
        box_bottom_height=0,

        # Hard coded in TFL divided by 4 for M2
        max_splashes_per_cell=1,

        # Hard coded in TFL
        time_between_building_effects=3,
    )
    sb_full_content = sb_part.value
    return (sb_header, sb_full_content)

def parse_particle_sys(data):
    return myth_headers.parse_tag(ParticleSysFmt, data)

def tfl2sb_mesh_lighting(tfl_header, tag_content):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_meli = parse_mesh_lighting(1, tfl_tag_data)

    # 2. Convert to SB format
    sb_meli = codec.input_codec(MeshLightingFmt)(
        # Convert float to Fixed
        incident_light_i=int(tfl_meli.incident_light_i * codec.FIXED_SF),
        incident_light_j=int(tfl_meli.incident_light_j * codec.FIXED_SF),
        incident_light_k=int(tfl_meli.incident_light_k * codec.FIXED_SF),
        # As-is
        maximum_shadow_distance=tfl_meli.maximum_shadow_distance,

        # Standard m2 values
        ambient_light_intensity=int(0.1 * codec.FIXED_SF),
        maximum_diffuse_light_intensity=int(1.0 * codec.FIXED_SF),
        model_shading_diffuse_light_intensity=int(0.3 * codec.FIXED_SF),
        maximum_total_light_intensity=int(0.95 * codec.FIXED_SF),
        filter_width=3,
        gaussian_width=2.0
    )

    sb_full_content = sb_meli.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_mesh_lighting(game_version, data):
    return myth_headers.parse_tag(MeshLightingFmtTFL if game_version == 1 else MeshLightingFmt, data)

def tfl2sb_media(tfl_header, tag_content):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_media = parse_media(tfl_tag_data)

    # 2. Same definition structure, just need to replace some default values that didn't exist
    sb_media = tfl_media._replace_raw(
        # Hard coded in TFL, per cell divided by 4 for M2
        effects_per_cell=1,
        time_between_building_effects=3,
        # Didn't exist in TFL
        reflection_transparency=0
    )
    sb_full_content = sb_media.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_media(data):
    return myth_headers.parse_tag(MediaFmt, data)

def parse_wind(data):
    return myth_headers.parse_tag(WindFmt, data)

def tfl2sb_mesh_effect(tfl_header, tag_content):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_meef = parse_mesh_effect(1, tfl_tag_data)

    # 2. Convert to SB format
    all_on = b'\xff' * 4
    # Don't convert volcano flag to shockwave
    flags = MeshEffectFlags(0)
    if (MeshEffectFlags.IS_INVERTED in tfl_meef.flags):
        flags |= MeshEffectFlags.IS_INVERTED
    sb_meef = codec.input_codec(MeshEffectFmt)(
        # Lots of encoding changes here
        flags=flags.value,
        amplitude=tfl_meef.amplitude.value,
        cutoff_radius=tfl_meef.cutoff_radius * codec.WORLD_POINT_SF_TFL,

        dissipation=int(tfl_meef.dissipation / codec.WORLD_POINT_SF_TFL / 2 * codec.SHORT_FIXED_SF),
        velocity=int(tfl_meef.velocity * codec.WORLD_POINT_SF_TFL),
        epicenter_offset=int(tfl_meef.epicenter_offset * codec.WORLD_POINT_SF_TFL),

        # Didn't exist in TFL, loathing defaults
        camera_shaking_type=-1,
        # Shockwave, only relevant if the flag is on, which it won't be, use loathing defaults
        collection_reference_tag=b'inme', # not in loathing defaults but needed, standard shockwave in m2 but... see below
        sequence_index=-1, # could set to 16 shockwave sequence from m2 inme but our tfl inme overrides it atm
        number_of_radial_points=32,
        shockwave_thickness=codec.WORLD_POINT_SF,
        shockwave_height_offset=codec.WORLD_POINT_SF
    )

    sb_full_content = sb_meef.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_mesh_effect(game_version, data):
    return myth_headers.parse_tag(MeshEffectFmtTFL if game_version == 1 else MeshEffectFmt, data)

def tfl2sb_scenery(tfl_header, tag_content, tag_map, coll_map=None):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_scen = parse_scenery(1, tfl_tag_data)

    # 2a. Create OBJE, combine SCEN tag with object tag values
    if utils.all_on(tfl_scen.object_tag) or utils.all_off(tfl_scen.object_tag):
        obje_tag_id = tfl_scen.object_tag
    else:
        obje_tag_id = myth_object.tfl2sb_scen_obje(tfl_header, tfl_scen, tag_map)

    # 2. Convert to SB format
    sb_scen = codec.input_codec(SceneryFmt)(
        flags=tfl_scen.flags.value,
        collection_reference_tag=tfl_scen.collection_reference_tag,
        object_tag=obje_tag_id,
        projectile_tag=tfl_scen.projectile_tag,
        valid_netgame_scoring_type=tfl_scen.valid_netgame_scoring_type,
        netgame_flag_number=tfl_scen.netgame_flag_number,
        projectile_group_tags=tfl_scen.projectile_group_tags.value,
        sequence_indexes=tfl_scen.sequence_indexes.value,
        model_permutation_delta=tfl_scen.model_permutation_delta,
        projectile_group_types=tfl_scen.projectile_group_types.value,
    )

    sb_full_content = sb_scen.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_scenery(game_version, data):
    return myth_headers.parse_tag(SceneryFmtTFL if game_version == 1 else SceneryFmt, data)
