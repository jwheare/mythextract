#!/usr/bin/env python3
import enum
import os

import loadtags
import codec
import myth_headers
import myth_object
import utils
import tag2info

DEBUG_PROJ = (os.environ.get('DEBUG_PROJ') == '1')

class LPGRTransferMode(enum.Enum):
    NORMAL = 0
    FADE_IN_OVER_TIME = enum.auto()
    FADE_IN_OVER_ANIMATION = enum.auto()
    FADE_OUT_OVER_TIME = enum.auto()
    FADE_OUT_OVER_ANIMATION = enum.auto()

class LPGRFlags(enum.Flag):
    PROJECTILES_NEVER_GET_RECREATED = enum.auto()
    PROJECTILES_AFFECTED_BY_WIND = enum.auto()
    PROJECTILES_DELETED_WHEN_IT_HITS_THE_GROUND = enum.auto()
    PROJECTILES_DELETED_AFTER_TIME_EXPIRES = enum.auto()
    PROJECTILES_DELETED_AFTER_ANIMATION_COMPLETES = enum.auto()
    PROJECTILES_DOES_NOT_ANIMATE = enum.auto()
    HAS_STARTUP_TRANSITION = enum.auto()
    HAS_FINITE_DURATION = enum.auto()
    HAS_ENDING_TRANSITION = enum.auto()
    STARTUP_TRANSITION_AFFECTS_TRANSPARENCY = enum.auto()
    STARTUP_TRANSITION_AFFECTS_TARGET_NUMBER = enum.auto()
    ALWAYS_UPDATE_PHYSICS = enum.auto()
    PARTICLES_STAY_RELATIVE_TO_THE_CENTER = enum.auto()
    ENDING_TRANSITION_AFFECTS_TRANSPARENCY = enum.auto()
    ENDING_TRANSITION_AFFECTS_TARGET_NUMBER = enum.auto()
    ENDING_TRANSITION_STOP_CREATING_PARTICLES = enum.auto()
    DELETE_AFTER_PARTICLES_ARE_GONE = enum.auto()
    STARTUP_TRANSITION_AFFECTS_HORIZONTAL_SCALE = enum.auto()
    STARTUP_TRANSITION_AFFECTS_VERTICAL_SCALE = enum.auto()
    ENDING_TRANSITION_AFFECTS_HORIZONTAL_SCALE = enum.auto()
    ENDING_TRANSITION_AFFECTS_VERTICAL_SCALE = enum.auto()
    PROJECTILES_ARE_CREATED_SYMMETRICALLY = enum.auto()
    PROJECTILES_DONT_RESPECT_HEIGHT_ABOVE_GROUND = enum.auto()
    PROJECTILES_ALWAYS_START_AT_FIRST_ANIMATION_FRAME = enum.auto()
    CASTS_REFLECTIONS = enum.auto()
    IS_MEDIA_SURFACE_EFFECT = enum.auto()
    UPDATE_PER_TICK = enum.auto()
    USES_OWNER_COLOR_TABLE_INDEX = enum.auto()

class LPGRVisibility(enum.Enum):
    EVERYONE = 0
    OWNER_ONLY = enum.auto()
    OWNER_TEAM_ONLY = enum.auto()
    OWNER_ALLIES_ONLY = enum.auto()
    OWNER_ENEMIES_ONLY = enum.auto()

LpgrFmt = ('Lpgr', [
    ('L', 'flags', LPGRFlags),
    ('4s', 'collection_reference_tag'),
    ('4s', 'physics_tag'),
    ('h', 'sequence_index_flight'),
    ('h', 'sequence_index_stain'),
    ('h', 'scale_lower_bound', codec.ShortFixed),
    ('h', 'scale_delta', codec.short_fixed_delta('scale_lower_bound')),
    ('h', 'animation_rate_lower_bound', codec.ShortFixed),
    ('h', 'animation_rate_delta', codec.short_fixed_delta('animation_rate_lower_bound')),
    ('h', 'target_number_lower_bound', codec.Short),
    ('h', 'target_number_delta', codec.short_delta('target_number_lower_bound')),
    ('l', 'radius_lower_bound', codec.World),
    ('l', 'radius_delta', codec.world_delta('radius_lower_bound')),
    ('l', 'expiration_time_lower_bound', codec.Time),
    ('l', 'expiration_time_delta', codec.time_delta('expiration_time_lower_bound')),
    ('h', 'transfer_mode', LPGRTransferMode),
    ('h', 'height_offset', codec.World),
    ('h', 'startup_transition_time_lower_bound', codec.Time),
    ('h', 'startup_transition_time_delta', codec.time_delta('startup_transition_time_lower_bound')),
    ('h', 'ending_transition_time_lower_bound', codec.Time),
    ('h', 'ending_transition_time_delta', codec.time_delta('ending_transition_time_lower_bound')),
    ('l', 'duration_lower_bound', codec.Time),
    ('l', 'duration_delta', codec.time_delta('duration_lower_bound')),
    ('h', 'starting_hscale0'),
    ('h', 'starting_hscale1'),
    ('h', 'starting_vscale0'),
    ('h', 'starting_vscale1'),
    ('h', 'ending_hscale0'),
    ('h', 'ending_hscale1'),
    ('h', 'ending_vscale0'),
    ('h', 'ending_vscale1'),
    # M2 only
    ('B', 'visibility_type', LPGRVisibility),
    ('39x', None),
    ('8x', None),
])

PrgrHeadFmt = ('PrgrHead', [
    ('L', 'flags'),
    ('h', 'number_of_parts'),
    ('2x', None),
    ('4s', 'mesh_effect'),
    ('4s', 'sound'),
    ('4s', 'local_projectile_group'),
    ('6x', None),
    ('2x', None), # runtime: local_projectile_group_type
    ('2x', None), # runtime: mesh_effect_type
    ('2x', None), # runtime: sound_index
])

class PrgrProjFlags(enum.Flag):
    IS_CENTRAL = enum.auto()
    IS_ON_GROUND = enum.auto()

PrgrProjFmt = ('PrgrProj', [
    ('4s', 'projectile_tag'),
    ('L', 'flags', PrgrProjFlags),
    ('h', 'count_lower_bound'),
    ('h', 'count_delta'),
    ('h', 'position_lower_bound'),
    ('h', 'position_delta'),
    ('4x', None),
    ('h', 'appearing_faction'),
    ('2x', None),
    ('4s', 'fail_projectile_tag'), # sb only
    ('2x', None), # runtime: fail_projectile_type
    ('2x', None), # runtime: projectile_type
])

PROJ_DMG_SIZE = 16
MAX_PROJ_SOUNDS = 4

class DamageType(enum.Enum):
    NONE = -1
    EXPLOSION = enum.auto()
    MAGICAL = enum.auto()
    HOLDING = enum.auto()
    HEALING = enum.auto()
    KINETIC = enum.auto()
    SLASHING_METAL = enum.auto()
    STONING = enum.auto()
    SLASHING_CLAWS = enum.auto()
    EXPLOSIVE_ELECTRICITY = enum.auto()
    FIRE = enum.auto()
    GAS = enum.auto()
    CHARM = enum.auto()

class DamageFlags(enum.Flag):
    PROPORTIONAL_TO_VELOCITY = enum.auto()
    AREA_OF_EFFECT = enum.auto()
    DOES_NOT_INTERRUPT_EVENTS = enum.auto()
    DAMAGE_IS_LONG_RANGE = enum.auto() # set at runtime, if ProjFlags.MELEE_ATTACK is not set
    CAN_CAUSE_PARALYSIS = enum.auto()
    CAN_STUN = enum.auto()
    CANNOT_BE_BLOCKED = enum.auto()
    CANNOT_BE_HEALED = enum.auto()
    DOES_NOT_AFFECT_MONSTERS = enum.auto()
    DETONATES_EXPLOSIVE_IMMEDIATELY = enum.auto()
    PROPORTIONAL_TO_MANA = enum.auto() # TFL: causes_mahir_death
    CAN_DESTROY_LARGE_OBJECTS = enum.auto()
    # M2 only
    INSTANTANEOUS = enum.auto()
    CANNOT_HURT_OWNER = enum.auto()
    DOES_NOT_MAKE_MONSTERS_FLINCH = enum.auto()
    CAN_CAUSE_CONFUSION = enum.auto()
ProjDmgFmt = ('ProjDmg', [
    ('h', 'type', DamageType),
    ('H', 'flags', DamageFlags),
    ('h', 'damage_lower_bound', codec.ShortFixed),
    ('h', 'damage_delta', codec.short_fixed_delta('damage_lower_bound')),
    ('h', 'radius_lower_bound', codec.World),
    ('h', 'radius_delta', codec.world_delta('radius_lower_bound')),
    ('h', 'rate_of_expansion', codec.World),
    ('h', 'damage_to_velocity', codec.ShortFixed),
])

class ProjFlags(enum.Flag):
    USES_OWNER_COLOR_TABLE_INDEX = enum.auto()
    IS_GUIDED = enum.auto() # TFL: USES_OWNER_SOUND_PITCH
    IS_BLOODY_DO_NOT_DRAW = enum.auto()
    DETONATES_WHEN_ANIMATION_LOOPS = enum.auto()
    DETONATES_WHEN_TRANSFER_LOOPS = enum.auto()
    DETONATES_AT_REST = enum.auto()
    AFFECTED_BY_WIND = enum.auto()
    ANIMATES_AT_REST = enum.auto()
    BECOMES_DORMANT_AT_REST = enum.auto()
    CAN_ANIMATE_BACKWARDS = enum.auto()
    CONTRAIL_FREQUENCY_RESETS_AFTER_BOUNCING = enum.auto()
    CAN_BE_MIRRORED = enum.auto()
    PROMOTED_AT_END_OF_LIFESPAN = enum.auto()
    MELEE_ATTACK = enum.auto()
    CANNOT_BE_ACCELERATED = enum.auto()
    BLOODIES_LANDSCAPE = enum.auto()
    IS_ON_FIRE = enum.auto()
    REMAINS_AFTER_DETONATION = enum.auto()
    PASSES_THROUGH_TARGET = enum.auto()
    CANNOT_BE_MIRRORED_VERTICALLY = enum.auto()
    FLOATS = enum.auto()
    IS_MEDIA_SURFACE_EFFECT = enum.auto()
    DAMAGE_PROPORTIONAL_TO_MANA = enum.auto() # TFL: COULD_REMAIN_AFTER_DETONATION
    IS_ONLY_DESTROYED_BY_LIFESPAN = enum.auto() # TFL: CANNOT_COLLIDE_WITH_MESH
    IS_LIGHTNING = enum.auto()
    CHOOSES_NEARBY_TARGET = enum.auto()
    CONTINUALLY_DETONATES = enum.auto() # TFL: CAUSES_SECONDARY_DETONATIONS
    MAKES_OWNER_MONSTER_VISIBLE = enum.auto()
    CAN_SET_LANDSCAPE_ON_FIRE = enum.auto()
    CENTERED_ON_TARGET = enum.auto()
    MARKS_TARGET_AS_HAVING_BEEN_CHOSEN = enum.auto()
    DETONATES_IMMEDIATELY = enum.auto()

class ProjClass(enum.Enum):
    NONE = -1
    UNKNOWN = 0
    HEAD = enum.auto()
    ARM = enum.auto()
    LEG = enum.auto()
    TORSO = enum.auto()
    BLOODY_CHUNK = enum.auto()
    LETHAL_OBJECT = enum.auto()
    NONLETHAL_OBJECT = enum.auto()
    EXPLOSIVE_OBJECT = enum.auto()
    POTENTIALLY_EXPLOSIVE_OBJECT = enum.auto()
    ITEM = enum.auto()

ProjFmt = ('Proj', [
    ('L', 'flags', ProjFlags),
    ('4s', 'collection_tag'),
    ('h', 'flight_sequence'),
    ('h', 'debris_sequence'),
    ('h', 'bounce_sequence'),
    ('h', 'splash_or_rebound_effect_type'),
    ('4s', 'detonation_projectile_group_tag'),
    ('4s', 'contrail_projectile_tag'),
    ('h', 'ticks_between_contrails'),
    ('h', 'maximum_contrail_count'),
    ('4s', 'object_tag'),
    ('h', 'inertia_lower_bound', codec.ShortFixed),
    ('h', 'inertia_delta', codec.short_fixed_delta('inertia_lower_bound')),
    ('h', 'random_initial_velocity', codec.World),
    ('h', 'volume'),
    ('H', 'tracking_priority'),
    ('H', 'promotion_on_detonation_fraction', codec.Fixed),
    ('H', 'detonation_frequency', codec.ShortPercent),
    ('H', 'media_detonation_frequency', codec.ShortPercent),
    ('H', 'detonation_velocity', codec.World),
    ('h', 'projectile_class', ProjClass),
    ('4s', 'lightning_tag'),
    ('4x', None),
    ('4s', 'flight_sound_tag'),
    ('4s', 'rebound_sound_tag'),
    ('4s', 'sound_tag_3'),
    ('4s', 'sound_tag_4'),
    ('h', 'animation_rate_lower_bound', codec.ShortFixed),
    ('h', 'animation_rate_delta', codec.short_fixed_delta('animation_rate_lower_bound')),
    ('h', 'lifespan_lower_bound', codec.Time),
    ('h', 'lifespan_delta', codec.time_delta('lifespan_lower_bound')),
    ('H', 'initial_contrail_frequency', codec.ShortPercent),
    ('H', 'final_contrail_frequency', codec.ShortPercent),
    ('H', 'contrail_frequency_delta', codec.ShortPercent),
    ('H', 'guided_turning_speed', codec.AngularVelocity),
    ('4s', 'promoted_projectile_tag'),
    ('4s', 'promotion_projectile_group_tag'),
    ('H', 'maximum_safe_acceleration', codec.World),
    ('H', 'acceleration_detonation_fraction', codec.ShortPercent),
    ('16s', 'damage', codec.codec(ProjDmgFmt)),
    ('4s', 'artifact_tag'),
    ('4s', 'target_detonation_projectile_group_tag'),
    ('4s', 'geometry_tag'),
    ('h', 'delay_lower_bound', codec.Time),
    ('h', 'delay_delta', codec.time_delta('delay_lower_bound')),
    ('4s', 'local_projectile_group_tag'),
    ('h', 'nearby_target_radius'),
    ('h', 'exclude_nearby_target_radius'),
    ('4s', 'promotion_unit_tag'),
    ('75x', None),
    ('?', 'use_accel'),
    ('32x', None),
])

ProjFmtTFL = ('ProjTFL', [
    ('L', 'flags', ProjFlags),
    ('4s', 'collection_tag'),
    ('h', 'flight_sequence'),
    ('h', 'debris_sequence'),
    ('h', 'bounce_sequence'),
    ('h', 'splash_or_rebound_effect_type'),
    ('4s', 'detonation_projectile_group_tag'),
    ('4s', 'contrail_projectile_tag'),
    ('h', 'ticks_between_contrails'),
    ('h', 'maximum_contrail_count'),
    ('4s', 'object_tag'),
    ('h', 'inertia_lower_bound', codec.ShortFixed),
    ('h', 'inertia_delta', codec.short_fixed_delta('inertia_lower_bound')),
    ('h', 'random_initial_velocity', codec.World),
    ('h', 'volume'),
    ('H', 'tracking_priority'),
    ('H', 'promotion_on_detonation_fraction', codec.Fixed),
    ('H', 'detonation_frequency', codec.ShortPercent),
    ('H', 'media_detonation_frequency', codec.ShortPercent),
    ('H', 'detonation_velocity', codec.World),
    ('h', 'projectile_class', ProjClass),
    ('4s', 'lightning_tag'),
    ('h', 'sound_pitch_lower_bound', codec.ShortPercent),
    ('h', 'sound_pitch_delta', codec.short_percent_delta('sound_pitch_lower_bound')),
    ('4s', 'flight_sound_tag'),
    ('4s', 'rebound_sound_tag'),
    ('4s', 'sound_tag_3'),
    ('4s', 'sound_tag_4'),
    ('h', 'object_scale_lower_bound', codec.ShortFixed),
    ('h', 'object_scale_delta', codec.short_fixed_delta('object_scale_lower_bound')),
    ('h', 'animation_rate_lower_bound', codec.ShortFixed),
    ('h', 'animation_rate_delta', codec.short_fixed_delta('animation_rate_lower_bound')),
    ('h', 'lifespan_lower_bound', codec.Time),
    ('h', 'lifespan_delta', codec.time_delta('lifespan_lower_bound')),
    ('H', 'initial_contrail_frequency', codec.ShortPercent),
    ('H', 'final_contrail_frequency', codec.ShortPercent),
    ('H', 'contrail_frequency_delta', codec.ShortPercent),
    ('2x', None),
    ('4s', 'promoted_projectile_tag'),
    ('4s', 'promotion_projectile_group_tag'),
    ('H', 'maximum_safe_acceleration', codec.World),
    ('H', 'acceleration_detonation_fraction', codec.ShortPercent),
    ('16s', 'damage', codec.codec(ProjDmgFmt)),
    ('4s', 'artifact_tag'),
    ('4s', 'target_detonation_projectile_group_tag'),
    ('4s', 'geometry_tag'),
    ('h', 'delay_lower_bound', codec.Time),
    ('h', 'delay_delta', codec.time_delta('delay_lower_bound')),
    ('4s', 'local_projectile_group_tag'),
    ('h', 'nearby_target_radius'),
    ('78x', None),
    ('32x', None),
])

class LightningFlags(enum.Flag):
    DURATION_BASED_ON_LENGTH = enum.auto()
    SCARS_GROUND = enum.auto()
    MOVES_OBJECTS = enum.auto()
    IGNORES_COLLISIONS_WITH_MODELS = enum.auto()
    # M2 only
    HAS_TFL_COLLISION_RADIUS = enum.auto()

LightningFmt = ('Lightning', [
    ('L', 'flags', LightningFlags),
    ('4s', 'collection_reference_tag'),
    ('l', 'shock_duration', codec.Time),
    ('l', 'fade_duration', codec.Time),
    ('L', 'bolt_length', codec.World),
    ('h', 'sequence_fork'),
    ('h', 'sequence_bolt'),
    ('h', 'sequence_stain'),
    ('H', 'velocity', codec.World),
    ('H', 'scale', codec.ShortFixed),
    ('H', 'fork_segment_minimum', codec.Simple),
    ('H', 'fork_segment_delta', codec.delta('fork_segment_minimum')),
    ('H', 'fork_overlap_amount'),
    ('H', 'main_bolt_overlap_amount'),
    ('H', 'angular_limit', codec.Angle),
    ('16s', 'damage', codec.codec(ProjDmgFmt)),
    ('H', 'apparent_number_of_bolts'),
    ('6x', None),
])

def tfl2sb_lpgr(tfl_header, tag_content):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_lpgr = parse_lpgr(tfl_tag_data)


    # 2. Same definition structure, just need to zero a new flag
    sb_lpgr = tfl_lpgr._replace_raw(
        visibility_type=0,
    )
    sb_full_content = sb_lpgr.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_lpgr(data):
    return myth_headers.parse_tag(LpgrFmt, data)

def parse_prgr(data):
    prgr_head = myth_headers.parse_tag(PrgrHeadFmt, data)

    proj_list_start = myth_headers.TAG_HEADER_SIZE + prgr_head._data_size()
    proj_list_codec = codec.list_codec(prgr_head.number_of_parts, PrgrProjFmt)
    proj_list = proj_list_codec(data, offset=proj_list_start)

    return (prgr_head, proj_list)

def tfl2sb_proj(tfl_header, tag_content, tag_map, coll_map):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_proj = parse_proj(1, tfl_tag_data)

    # 2a. Create OBJE, combine PROJ tag with object tag values
    obje_tag_id = myth_object.tfl2sb_proj_obje(tfl_header, tfl_proj, tag_map)

    # 2b. Unset changed flags
    flags = tfl_proj.flags & ~(
        ProjFlags.IS_GUIDED | # TFL: USES_OWNER_SOUND_PITCH - not relevant, important to unset, breaks dorf bottles
        ProjFlags.DAMAGE_PROPORTIONAL_TO_MANA | # TFL: COULD_REMAIN_AFTER_DETONATION - this was used in TFL by arrows and javelins
        ProjFlags.IS_ONLY_DESTROYED_BY_LIFESPAN | # TFL: CANNOT_COLLIDE_WITH_MESH - unused
        ProjFlags.CONTINUALLY_DETONATES # TFL: CAUSES_SECONDARY_DETONATIONS - unused
    )

    # 2c. Set Holding damage
    tfl_damage = tfl_proj.damage
    if tfl_damage.type == DamageType.HOLDING:
        # Hold time was hard-coded in TFL, in M2 it's set from the damage value
        sb_damage = tfl_damage._replace(
            damage_lower_bound=int((48+5) * codec.SHORT_FIXED_SF),
            damage_delta=0,
        )
    else:
        sb_damage = tfl_damage

    # 2d. Adjust nearby radius (in cells). Double, but engine will set to TFL=4 (M2 equiv=8) if <= 0
    nearby_target_radius = tfl_proj.nearby_target_radius * 2
    if nearby_target_radius <= 0:
        nearby_target_radius = 8

    inertia_lower_bound = tfl_proj.inertia_lower_bound.value
    inertia_delta = tfl_proj.inertia_delta.value
    # TODO use the heuristic in proj2info instead
    # Set dwarf's airstrike bottle (done) inertia to 0 to prevent velocity bug
    if tfl_header.tag_id == 'dw02':
        inertia_lower_bound = 0
        inertia_delta = 0

    all_on = b'\xff' * 4
    sb_proj = codec.input_codec(ProjFmt)(
        # Map to existing port tag id, for detail matching
        collection_tag=utils.maybe_map(tfl_proj.collection_tag, coll_map),

        flags=flags.value,
        flight_sequence=tfl_proj.flight_sequence,
        debris_sequence=tfl_proj.debris_sequence,
        bounce_sequence=tfl_proj.bounce_sequence,
        splash_or_rebound_effect_type=tfl_proj.splash_or_rebound_effect_type,
        detonation_projectile_group_tag=tfl_proj.detonation_projectile_group_tag,
        contrail_projectile_tag=tfl_proj.contrail_projectile_tag,
        ticks_between_contrails=tfl_proj.ticks_between_contrails,
        maximum_contrail_count=tfl_proj.maximum_contrail_count,
        object_tag=obje_tag_id,
        inertia_lower_bound=inertia_lower_bound,
        inertia_delta=inertia_delta,
        random_initial_velocity=tfl_proj.random_initial_velocity.value,
        volume=tfl_proj.volume,
        tracking_priority=tfl_proj.tracking_priority,
        promotion_on_detonation_fraction=tfl_proj.promotion_on_detonation_fraction.value,
        detonation_frequency=tfl_proj.detonation_frequency.value,
        media_detonation_frequency=tfl_proj.media_detonation_frequency.value,
        detonation_velocity=tfl_proj.detonation_velocity.value,
        projectile_class=tfl_proj.projectile_class.value,
        lightning_tag=tfl_proj.lightning_tag,

        flight_sound_tag=tfl_proj.flight_sound_tag,
        rebound_sound_tag=tfl_proj.rebound_sound_tag,
        sound_tag_3=tfl_proj.sound_tag_3,
        sound_tag_4=tfl_proj.sound_tag_4,
        
        animation_rate_lower_bound=tfl_proj.animation_rate_lower_bound.value,
        animation_rate_delta=tfl_proj.animation_rate_delta.value,
        lifespan_lower_bound=tfl_proj.lifespan_lower_bound.value,
        lifespan_delta=tfl_proj.lifespan_delta.value,
        initial_contrail_frequency=tfl_proj.initial_contrail_frequency.value,
        final_contrail_frequency=tfl_proj.final_contrail_frequency.value,
        contrail_frequency_delta=tfl_proj.contrail_frequency_delta.value,
        promoted_projectile_tag=tfl_proj.promoted_projectile_tag,
        promotion_projectile_group_tag=tfl_proj.promotion_projectile_group_tag,
        maximum_safe_acceleration=tfl_proj.maximum_safe_acceleration.value,
        acceleration_detonation_fraction=tfl_proj.acceleration_detonation_fraction.value,
        use_accel=True,
        damage=sb_damage.value,
        artifact_tag=tfl_proj.artifact_tag,
        target_detonation_projectile_group_tag=tfl_proj.target_detonation_projectile_group_tag,
        geometry_tag=tfl_proj.geometry_tag,
        delay_lower_bound=tfl_proj.delay_lower_bound.value,
        delay_delta=tfl_proj.delay_delta.value,
        local_projectile_group_tag=tfl_proj.local_projectile_group_tag,

        nearby_target_radius=nearby_target_radius,

        guided_turning_speed=0,
        exclude_nearby_target_radius=0,
        promotion_unit_tag=all_on,

        # Unused:
        # sound_pitch_lower_bound
        # sound_pitch_delta
    )
    sb_full_content = sb_proj.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_proj(game_version, data):
    return myth_headers.parse_tag(ProjFmtTFL if game_version == 1 else ProjFmt, data)

def print_proj(tag_header, proj, prefix=''):
    print(f'{" "*len(prefix)}{"field":<42} value')
    print(f'{"-"*len(prefix)}{"-"*42     }-{"-"*16}')
    # print(f'{" "*len(prefix)}tag  {"name":<32} {"field":<42} value')
    # print(f'{"-"*len(prefix)}-----{"-"*32    }-{"-"*42     }-{"-"*16}')
    for (f, val) in proj._asdict().items():
        if f == 'damage':
            for (df, dval) in val._asdict().items():
                print(f'{prefix}damage: {df:<34} {utils.val_repr(dval, val)}')
        else:
            print(f'{prefix}{f:<42} {utils.val_repr(val, proj)}')
            # print(f'{prefix}{tag_header.tag_id} {tag_header.name:<32} {f:<42} {utils.val_repr(val, tag_obj)}')

def tfl2sb_lightning(tfl_header, tag_content):
    sb_header = myth_headers.tfl2sb(tfl_header, tag_content)
    tfl_lightning = myth_headers.parse_tag_content(LightningFmt, tag_content)

    # Add TFL radius flag
    flags = tfl_lightning.flags | LightningFlags.HAS_TFL_COLLISION_RADIUS

    # Divide non monster affecting damage values by two, they get
    # applied twice as often on the landscape in M2.
    # This damage will only apply to scenery/projectiles (and thus their velocity)
    tfl_damage = tfl_lightning.damage
    damage_lower_bound = tfl_damage.damage_lower_bound.value
    damage_delta = tfl_damage.damage_delta.value - 1
    if DamageFlags.DOES_NOT_AFFECT_MONSTERS in tfl_damage.flags:
        damage_lower_bound /= 2
        damage_delta /= 2
    # 16 ticks ensures equivalent number of points as TFL, but we don't want to set it
    # on secondary lightning because that results in it detonating when dropped on
    # hard death. We're just identifying it by damage type but could go through the
    # projectile group instead if needed
    # MONS->PRGR->PROJ->LIGH
    fade_duration = 0 if tfl_damage.type == DamageType.NONE else 16
    damage = tfl_damage._replace(
        damage_lower_bound=int(damage_lower_bound),
        damage_delta=int(damage_delta + 1)
    )
    sb_lightning = tfl_lightning._replace(
        flags=flags.value,
        damage=damage.value,
        fade_duration=fade_duration
    )
    sb_full_content = sb_lightning.value
    return (sb_header, sb_full_content)

def parse_lightning(data):
    return myth_headers.parse_tag(LightningFmt, data)
