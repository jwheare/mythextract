#!/usr/bin/env python3
import enum
import os
import struct

import myth_headers
import myth_projectile
import myth_object
import mons2stats
import loadtags
import codec
import utils

DEBUG = (os.environ.get('DEBUG') == '1')
class AttackFlag(enum.Flag):
    IS_INDIRECT = enum.auto()
    DOES_NOT_REQUIRE_A_FIRING_SOLUTION = enum.auto()
    AIMED_AT_TARGETS_FEET = enum.auto()
    LEADS_TARGET = enum.auto()
    USES_AMMUNITION = enum.auto()
    USES_CARRIED_PROJECTILE = enum.auto()
    IS_REFLEXIVE = enum.auto()
    IS_SPECIAL_ABILITY = enum.auto()
    CANNOT_BE_ABORTED = enum.auto()
    IS_PRIMARY_ATTACK = enum.auto()
    AVOIDS_FRIENDLY_UNITS = enum.auto()
    VS_GIANT_SIZED = enum.auto()
    PROHIBITED_VS_GIANT_SIZED = enum.auto()
    IS_FIXED_PITCH = enum.auto()
    DONT_SHOOT_OVER_NEARBY_UNITS = enum.auto()
    LOB_TO_HIT_LOWER_NEARBY_UNITS = enum.auto()

class AttackFlagTFL(enum.Flag, boundary=enum.CONFORM):
    IS_INDIRECT = enum.auto()
    DOES_NOT_REQUIRE_A_FIRING_SOLUTION = enum.auto()
    AIMED_AT_TARGETS_FEET = enum.auto()
    LEADS_TARGET = enum.auto()
    USES_AMMUNITION = enum.auto()
    USES_CARRIED_PROJECTILE = enum.auto()
    IS_REFLEXIVE = enum.auto()
    IS_SPECIAL_ABILITY = enum.auto()
    CANNOT_BE_ABORTED = enum.auto()
    IS_PRIMARY_ATTACK = enum.auto()
    AVOIDS_FRIENDLY_UNITS = enum.auto()
    # shared with sb up to here
    CHOOSES_SEQUENCES_RANDOMLY = enum.auto() # only tfl has this, sb does it by default
    # sb has these but shifted up one place
    VS_GIANT_SIZED = enum.auto()
    PROHIBITED_VS_GIANT_SIZED = enum.auto()

SHARED_ATTACK_FLAG_MASK = ((1 << 11) - 1)

class AttackExtraFlag(enum.Flag):
    CAN_BE_USED_AGAINST_FRIENDLIES = enum.auto()
    GIVES_PROJECTILE_TO_TARGET = enum.auto()
    PLAYER_CAN_INTERRUPT = enum.auto()
    VS_FLYING = enum.auto()
    PROHIBITED_VS_FLYING = enum.auto()
    DOES_NOT_REQUIRE_RECOVERY_TIME = enum.auto()
    VS_UNDEAD = enum.auto()
    PROHIBITED_VS_UNDEAD = enum.auto()

class AttackSequenceFlags(enum.Flag):
    NORMAL = enum.auto()
    DECLINATED = enum.auto()
    ELEVATED = enum.auto()

MAX_ATTACKS = 4
MAX_ATTACK_SEQS = 4
AttackSequenceFmt = ('AttackSequence', [
    ('H', 'flags', AttackSequenceFlags),
    ('h', 'sequence_index'),
    ('H', 'skip_fraction'),
    ('2x', None),
])

AttackDefFmt = ('AttackDef', [
    ('H', 'flags', AttackFlag),
    ('H', 'miss_fraction', codec.Fixed),
    ('4s', 'projectile_tag'),
    ('h', 'minimum_range', codec.World),
    ('h', 'maximum_range', codec.World),
    ('32s', 'sequences', codec.list_codec(
       MAX_ATTACK_SEQS, AttackSequenceFmt,
       filter_fun=lambda _self, seq: seq.sequence_index > -1,
       empty_value=codec.encode_data(AttackSequenceFmt, (1, -1, 0)),
    )),
    ('h', 'repetitions'),
    ('h', 'initial_velocity_lower_bound', codec.World),
    ('h', 'initial_velocity_delta', codec.world_delta('initial_velocity_lower_bound')),
    ('h', 'initial_velocity_error', codec.World),
    ('h', 'recovery_time', codec.Time),
    ('h', 'recovery_time_experience_delta', codec.Time),
    ('h', 'velocity_improvement_with_experience', codec.World),
    ('h', 'mana_cost', codec.ShortFixed),
    ('H', 'extra_flags', AttackExtraFlag),
    ('2x', None),
])

AttackDefFmtTFL = ('AttackDefTFL', [
    ('H', 'miss_fraction', codec.Fixed),
    ('H', 'flags', AttackFlagTFL),
    ('4s', 'projectile_tag'),
    ('h', 'minimum_range', codec.World),
    ('h', 'maximum_range', codec.World),
    ('h', 'sequence_index'),
    ('h', 'repetitions'),
    ('h', 'initial_velocity_lower_bound', codec.World),
    ('h', 'initial_velocity_delta', codec.world_delta('initial_velocity_lower_bound')),
    ('h', 'initial_velocity_error', codec.World),
    ('h', 'recovery_time', codec.Time),
    ('h', 'elevated_sequence_index'),
    ('h', 'declined_sequence_index'),
    ('h', 'recovery_time_experience_delta', codec.Time),
    ('2x', None),
])

class MonsFlag(enum.Flag):
    TRANSLATES_CONTINUOUSLY = enum.auto()
    HOLDS_WITH_CLEAR_SHOT = enum.auto()
    FLOATS = enum.auto()
    FLIES = enum.auto()
    ALLOWS_PROJECTILES_TO_PASS_THROUGH = enum.auto()
    EXPERIENCE_PROPORTIONAL_TO_DAMAGE = enum.auto()
    IS_ANTI_MISSILE_UNIT = enum.auto()
    IS_ANTI_MISSILE_TARGET = enum.auto()
    TURNS_TO_STONE_WHEN_KILLED = enum.auto()
    CONCENTRATES_ON_SINGLE_TARGET = enum.auto()
    IS_UNDEAD = enum.auto()
    CANNOT_BE_AUTOTARGETED = enum.auto()
    IS_GIANT_SIZED = enum.auto()
    DOES_NOT_RESPECT_VISIBILITY = enum.auto()
    IS_NOT_SOLID = enum.auto()
    LEAVES_CONTRAIL = enum.auto()
    INVISIBLE_ON_OVERHEAD_MAP = enum.auto()
    CANNOT_BE_HEALED_BY_DAMAGE = enum.auto()
    # SB only
    DOES_NOT_DROP_AMMO_WHEN_DYING = enum.auto()
    IS_INANIMATE_OBJECT = enum.auto()
    USE_EXTENDED = enum.auto()
    ALLOW_MULTIPLE_ARTIFACTS = enum.auto()
    HAS_BURNING_DEATH = enum.auto()
    CAN_BE_PROPELLED = enum.auto()
    RAISE_TO_FLYING_HEIGHT = enum.auto()
    IF_AMBIENT_CAN_BE_TARGETED_NORMALLY = enum.auto()
    MORALE_CAN_BE_BOOSTED = enum.auto()
    AFFECTS_MORALE = enum.auto()
    ALWAYS_USES_ENTRANCE_PROJECTILE_GROU = enum.auto()
    CAN_EXTEND_CHARGE_DURRATION = enum.auto()
    IGNORES_TERRAIN_COSTS_FOR_IMPASSABILITY = enum.auto()
    LIMITED_CHARGE_DURATION = enum.auto()

class MonsExtraFlag(enum.Flag):
    HIDE_OWNER_NAME = enum.auto()
    DONT_AUTOEQUIP_INITIAL_ARTIFACTS = enum.auto()

class MonsClass(enum.Enum):
    MELEE = 0
    MISSILE = enum.auto()
    SUICIDE = enum.auto()
    SPECIAL = enum.auto()
    HARMLESS = enum.auto()
    AMBIENT_LIFE = enum.auto()
    INVISIBLE_OBSERVER = enum.auto()

MonsMovementModsFmt = ('MonsMovementMods', [
    ('B', 'dwarf_depth_media', codec.BytePercent),
    ('B', 'human_depth_media', codec.BytePercent),
    ('B', 'giant_depth_media', codec.BytePercent),
    ('B', 'deep', codec.BytePercent),
    ('B', 'sloped', codec.BytePercent),
    ('B', 'steep', codec.BytePercent),
    ('B', 'grass', codec.BytePercent),
    ('B', 'desert', codec.BytePercent),
    ('B', 'rocky', codec.BytePercent),
    ('B', 'marsh', codec.BytePercent),
    ('B', 'snow', codec.BytePercent),
    ('B', 'unused_0', codec.BytePercent),
    ('B', 'unused_1', codec.BytePercent),
    ('B', 'unused_2', codec.BytePercent),
    ('B', 'walking_impassable', codec.BytePercent),
    ('B', 'flying_impassable', codec.BytePercent),
])

class ExtendedFlagsSloped(enum.Flag, boundary=enum.CONFORM):
    MOVES_TO_POSITION_TO_SHOOT_UPHILL = enum.auto()
    SHIFT_CLICK_TARGETS_GROUP = enum.auto()
    WALKS_AROUND_LARGE_UNIT_BLOCKAGES = enum.auto()
    CHASES_ENEMIES_INTELLIGENTLY = enum.auto()
    RESPONDS_TO_ENEMIES_WHEN_ATTACKING = enum.auto() # doesn't do anything, can only be enabled via vtfl
    CAN_TARGET_FLYING_UNITS = 7

class ExtendedFlagsGrass(enum.Flag, boundary=enum.CONFORM):
    DOESNT_CLOSE_ON_TARGET = enum.auto()
    RESIZABLE_SELECTION_BOX = enum.auto()
    UNIT_CAN_CHARGE = enum.auto()
    TURNS_IN_A_CURVE = enum.auto()
    ENEMIES_CANT_SEE_MANA = enum.auto()
    MANA_ISNT_SHOWN = enum.auto()
    MIXES_MISSILE_MELEE_BEHAVIOUR = enum.auto()
    HAS_LONG_RANGE_EYESIGHT = enum.auto()

class ExtendedFlagsDesert(enum.Flag, boundary=enum.CONFORM):
    DOUBLE_CLICK_SELECTS_MONSTER_TYPE = enum.auto()
    MISSILE_ATTACK_NOT_HEIGHT_AFFECTED = enum.auto()
    DOESNT_FLINCH_WHEN_HEALED = enum.auto()
    CHASES_ENEMY_DURING_ATTACK_RECOVERY = enum.auto()
    WALKS_ON_THE_SURFACE_OF_WATER = enum.auto()
    DOESNT_AUTOTARGET_ENEMIES = enum.auto()
    EXTRA_AGGRESSIVE_MISSILE_UNIT = enum.auto()
    ADJUST_BLOCK_RATE = enum.auto()

MonsTerrainCostsFmt = ('MonsTerrainCosts', [
    ('b', 'dwarf_depth_media'), # unused in extended flags?
    ('b', 'human_depth_media'), # unused in extended flags?
    ('b', 'giant_depth_media'), # unused in extended flags?
    ('b', 'deep'), # unused in extended flags?
    ('b', 'sloped'), # ExtendedFlagsSloped
    ('b', 'steep'), # block_timer_cost - Block delay modifier (between -29 and 127)
    ('b', 'grass'), # ExtendedFlagsGrass
    ('b', 'desert'), # ExtendedFlagsDesert
    ('b', 'rocky'), # run_speed_modifier - Speed modifier
    ('b', 'marsh'), # maximum_experience_points - Max. Experience
    ('b', 'snow'), # charge_range - Charge Range (WU)
    ('b', 'unused_0'), # unused in extended flags?
    ('b', 'unused_1'),  # unused in extended flags?
    ('b', 'unused_2'),  # unused in extended flags?
    ('b', 'walking_impassable'),  # unused in extended flags?
    ('b', 'flying_impassable'),  # unused in extended flags?
])

def use_extended(mons_tag):
    return MonsFlag.USE_EXTENDED in mons_tag.flags

def vet_max(mons_tag):
    if use_extended(mons_tag):
        ext = extended_flags(mons_tag)
        return ext['maximum_experience_points']
    return 5

def extended_flags(mons_tag):
    rocky_unsigned = codec.unsigned8(mons_tag.terrain_costs.rocky)
    marsh_unsigned = codec.unsigned8(mons_tag.terrain_costs.marsh)
    return {
        'flags_sloped': ExtendedFlagsSloped(mons_tag.terrain_costs.sloped if mons_tag.terrain_costs.sloped != -1 else 0),
        # Default block_timer_cost is 30 ticks, this lets you modify it
        # We need to reinterpret this as a signed int
        # down to 1 ticks (30-29)
        # up to 157 ticks (30+127)
        # Range of a signed byte is -128 to 127 so we clamp at -29
        # We add the default 30 ticks, then divide by 30 for a value in seconds
        # example:  60 -> ( 60+30)/30 = 3.000
        # example: -29 -> (-29+30)/30 = 0.033
        # example: 127 -> (127+30)/30 = 5.233
        'block_timer_cost': (max(-29, mons_tag.terrain_costs.steep) + 30) / 30,
        'flags_grass': ExtendedFlagsGrass(mons_tag.terrain_costs.grass if mons_tag.terrain_costs.grass != -1 else 0),
        'flags_desert': ExtendedFlagsDesert(mons_tag.terrain_costs.desert if mons_tag.terrain_costs.desert != -1 else 0),
        # For running units, by default their distance travelled per tick is doubled (100% increase)
        # This value lets you modify the distance (therefore speed)
        # The value is a percentage from 1-255         (distance += distance * (value / 100))
        # If the value is 0 the modifier is set to 20% (distance += distance / 5)
        # example:     0 -> 1.200 ( 20%)
        # example:     1 -> 1.010 (  1%)
        # example:    10 -> 1.100 ( 10%)
        # example:    20 -> 1.200 ( 20%)
        # example:    50 -> 1.500 ( 50%)
        # example:   100 -> 2.000 (100%)
        # example:   127 -> 2.270 (127%)
        # example:   255 -> 3.550 (255%)
        'run_speed_modifier': 1 + (rocky_unsigned / 100.0 if rocky_unsigned > 0 else 0.2),
        # Default max experience benefit is from 5 kills
        # This value lets you change that, unsigned up to 255, 0 = default (5)
        'maximum_experience_points': marsh_unsigned if marsh_unsigned != 0 else 5,
        # Values below 1 have no further effect
        'charge_range': min(1, mons_tag.terrain_costs.snow),
    }



def terrain_passability(mons_tag):
    # Based on Myth code
    gameplay_lte_170 = False
    gameplay_gt_130 = True
    gameplay_lte_151 = False

    # IGNORES_TERRAIN_COSTS_FOR_IMPASSABILITY is not on for stock monsters
    # but Fear post 1.4 force it to be on when saving a monster
    ignore_costs = MonsFlag.IGNORES_TERRAIN_COSTS_FOR_IMPASSABILITY in mons_tag.flags
    
    # Given the above, this will be true for stock monsters, even though we're above 1.7.0
    # but false for anything saved by a post 1.4 Fear
    use_terrain_costs = gameplay_lte_170 or not ignore_costs
    
    # This will always be true, we're above 1.3.0
    use_movement_modifiers = gameplay_gt_130

    passability = {}
    for terrain_type, terrain_cost in mons_tag.terrain_costs._asdict().items():
        movement_modifier = getattr(mons_tag.movement_modifiers, terrain_type)
        # grass, desert, sloped: these are special cased to make sure they don't become impassable
        # when they're clobbered by extended flags without the IGNORES_TERRAIN_COSTS_FOR_IMPASSABILITY
        # flag set. Clobbered is anything other than -1
        # An example is slbo from TFL multipack
        if terrain_type in ['grass', 'desert'] and terrain_cost != -1:
            terrain_cost = 0
        if terrain_type == 'sloped' and terrain_cost != -1:
            if gameplay_lte_151:
                terrain_cost = 0
            else:
                terrain_cost = min(terrain_cost, 0)

        if (
            (use_terrain_costs and terrain_cost < 0) or
            (use_movement_modifiers and movement_modifier <= 0)
        ):
            passability[terrain_type] = False
        else:
            passability[terrain_type] = True
    return passability

class Size(enum.Enum):
    SMALL = 0
    MAN = enum.auto()
    GIANT = enum.auto()

class Intelligence(enum.Enum):
    VERY_LOW = 0
    LOW = enum.auto()
    NORMAL = enum.auto()
    HIGH = enum.auto()
    VERY_HIGH = enum.auto()


class SoundTypes(enum.Enum):
    NONE = -1
    ATTACK_ORDER = enum.auto()
    MULTIPLE_ATTACK_ORDER = enum.auto()
    ATTACK_ORDER_VS_UNDEAD = enum.auto()
    MOVE_ORDER = enum.auto()
    MULTIPLE_MOVE_ORDER = enum.auto()
    SELECTION = enum.auto()
    MULTIPLE_SELECTION = enum.auto()
    HIT_FRIENDLY_UNIT = enum.auto()
    HIT_BY_FRIENDLY_UNIT = enum.auto()
    ATTACK_OBSTRUCTED_BY_FRIENDLY_UNIT = enum.auto()
    ATTACK_ENEMY_UNIT = enum.auto()
    ATTACK_ENEMY_WITH_FRIENDLY_UNITS_NEARBY = enum.auto()
    SPRAYED_BY_GORE = enum.auto()
    CAUSED_ENEMY_DEATH = enum.auto()
    CAUSED_FRIENDLY_DEATH = enum.auto()
    CAUSED_DEATH_OF_ENEMY_UNDEAD = enum.auto()
    UNUSED = enum.auto() # CAUSED_MULTIPLE_ENEMY_DEATHS = 16 # commented in oak

MonsTagFmt = ('MonsTag', [
    ('L', 'flags', MonsFlag),
    ('4s', 'collection_tag'),
    ('52s', 'sequence_indexes', codec.list_pack('MonsSeqIndexes', 26, '>h', empty_value=-1)),
    ('4s', 'burning_death_projectile_group_tag'),
    ('2x', None), # set at runtime: burning_death_projectile_group_type
    ('B', 'experience_kill_bonus'),
    ('B', 'experience_bonus_radius'),
    ('H', 'propelled_system_shock', codec.ShortPercent),
    ('H', 'damage_to_propulsion', codec.ShortPercent),
    ('16s', 'terrain_costs', codec.codec(MonsTerrainCostsFmt)),
    ('2x', None), # set at runtime: terrain_impassability_flags
    ('h', 'pathfinding_radius'),
    ('16s', 'movement_modifiers', codec.codec(MonsMovementModsFmt)),
    ('H', 'absorbed_fraction', codec.Fixed),
    ('h', 'warning_distance'),
    ('h', 'critical_distance'),
    ('h', 'healing_fraction', codec.ShortPercent),
    ('h', 'initial_ammunition_lower_bound'),
    ('h', 'initial_ammunition_delta'),
    ('h', 'activation_distance'),
    ('2x', None),

    ('H', 'turning_speed', codec.AngularVelocity),
    ('h', 'base_movement_speed'),
    ('H', 'left_handed_fraction'),
    ('h', 'size', Size),
    ('4s', 'object_tag'),
    ('h', 'number_of_attacks'),
    ('h', 'desired_projectile_volume'),
    ('256s', 'attacks', codec.list_codec(
        MAX_ATTACKS, AttackDefFmt,
        filter_fun=lambda self, attack: not codec.all_off(attack.projectile_tag)
    )),
    ('4s', 'map_action_tag'),
    ('h', 'attack_frequency_lower_bound', codec.Time),
    ('h', 'attack_frequency_delta', codec.time_delta('attack_frequency_lower_bound')),
    ('4s', 'exploding_projectile_group_tag'),
    ('h', 'hack_flags'),
    ('h', 'maximum_ammunition_count'),
    ('H', 'hard_death_system_shock'),
    ('H', 'flinch_system_shock', codec.Fixed),
    ('4s', 'melee_impact_projectile_group_tag'),
    ('4s', 'dying_projectile_group_tag'),
    ('4s', 'spelling_string_list_tag'),
    ('4s', 'names_string_list_tag'),
    ('4s', 'flavor_string_list_tag'),
    ('b', 'use_attack_frequency'),
    ('b', 'more_hack_flags'),
    ('h', 'monster_class', MonsClass),
    ('h', 'monster_allegiance'),
    ('h', 'experience_point_value'),
    ('40s', 'sound_tags', codec.list_pack(
        'MonsSoundTags', 10, '>4s',
        filter_fun=lambda self, tag: not codec.all_on(tag),
        empty_value=struct.pack('>l', -1)
    )),
    ('4s', 'blocked_impact_projectile_group_tag'),
    ('4s', 'absorbed_impact_projectile_group_tag'),
    ('4s', 'ammunition_projectile_tag'),
    ('h', 'visibility_type'),
    ('h', 'combined_power'),
    ('h', 'longest_range', codec.World),
    ('h', 'cost'),
    ('10s', 'sound_types', codec.list_pack('MonsSoundTypes', 10, '>b')),
    ('2x', None),
    ('4s', 'entrance_projectile_group_tag'),
    ('4s', 'local_projectile_group_tag'),
    ('4s', 'special_ability_string_list_tag'),
    ('4s', 'exit_projectile_group_tag'),
    ('h', 'maximum_mana', codec.ShortFixed),
    ('h', 'mana_recharge_rate', codec.ShortFixed),
    ('H', 'berserk_system_shock', codec.ShortPercent),
    ('H', 'berserk_vitality', codec.ShortPercent),
    ('h', 'maximum_artifacts_carried'),
    ('2x', None),
    ('4s', 'initial_artifacts_projectile_group_tag'),
    ('L', 'extra_flags', MonsExtraFlag),
    ('208x', None),
    ('264x', None),
])

MonsEffectFmtTFL = ('MonsEffect', [
    ('h', 'slashing_damage', codec.ShortFixed),
    ('h', 'kinetic_damage', codec.ShortFixed),
    ('h', 'explosive_damage', codec.ShortFixed),
    ('h', 'electric_damage', codec.ShortFixed),
    ('h', 'fire_damage', codec.ShortFixed),
    ('h', 'paralysis_duration', codec.ShortFixed),
    ('h', 'stone', codec.ShortFixed),
    ('10x', None),
])

MonsTagFmtTFL = ('MonsTagTFL', [
    ('L', 'flags', MonsFlag),
    ('4s', 'collection_tag'),
    ('32s', 'sequence_indexes', codec.list_pack('MonsSeqIndexes', 16, '>h', empty_value=-1)),
    ('32x', None),
    ('16s', 'terrain_costs', codec.codec(MonsTerrainCostsFmt)),
    ('14x', None),
    ('2x', None), # set at runtime: terrain_impassability_flags
    ('16s', 'movement_modifiers', codec.codec(MonsMovementModsFmt)),
    ('H', 'absorbed_fraction', codec.Fixed),
    ('h', 'warning_distance'),
    ('h', 'critical_distance'),
    ('h', 'healing_fraction', codec.ShortPercent),
    ('h', 'initial_ammunition_lower_bound'),
    ('h', 'initial_ammunition_delta'),
    ('h', 'activation_distance'),
    ('h', 'visual_distance'),

    ('H', 'turning_speed', codec.AngularVelocity),
    ('h', 'base_movement_speed'),
    ('H', 'left_handed_fraction'),
    ('h', 'intelligence', Intelligence),
    ('4s', 'object_tag'),
    ('h', 'number_of_attacks'),
    ('h', 'desired_projectile_volume'),
    ('128s', 'attacks', codec.list_codec(
        MAX_ATTACKS, AttackDefFmtTFL,
        filter_fun=lambda self, attack: not codec.all_off(attack.projectile_tag)
    )),
    ('h', 'object_scale_lower_bound', codec.ShortFixed),
    ('h', 'object_scale_delta', codec.short_fixed_delta('object_scale_lower_bound')),
    ('h', 'sound_pitch_lower_bound', codec.ShortPercent),
    ('h', 'sound_pitch_delta', codec.short_percent_delta('sound_pitch_lower_bound')),
    ('h', 'attack_frequency_lower_bound', codec.Time),
    ('h', 'attack_frequency_delta', codec.time_delta('attack_frequency_lower_bound')),
    ('4s', 'exploding_projectile_group_tag'),
    ('h', 'maximum_vitality', codec.ShortPercent),
    ('h', 'maximum_ammunition_count'),
    ('H', 'hard_death_system_shock'),
    ('H', 'flinch_system_shock', codec.Fixed),
    ('4s', 'melee_impact_projectile_group_tag'),
    ('4s', 'dying_projectile_group_tag'),
    ('4s', 'spelling_string_list_tag'),
    ('4s', 'names_string_list_tag'),
    ('4s', 'flavor_string_list_tag'),
    ('h', 'melee_power'),
    ('h', 'monster_class', MonsClass),
    ('h', 'monster_allegiance'),
    ('h', 'experience_point_value'),
    ('40s', 'sound_tags', codec.list_pack(
        'MonsSoundTags', 10, '>4s',
        filter_fun=lambda self, tag: not codec.all_on(tag),
        empty_value=struct.pack('>l', -1)
    )),
    ('4s', 'blocked_impact_projectile_group_tag'),
    ('4s', 'absorbed_impact_projectile_group_tag'),
    ('4s', 'ammunition_projectile_tag'),
    ('h', 'visibility_type'),
    ('h', 'combined_power'),
    ('h', 'longest_range', codec.WorldTFL),
    ('24s', 'effect_modifiers', codec.codec(MonsEffectFmtTFL)),
    ('h', 'cost'),
    ('10s', 'sound_types', codec.list_pack('MonsSoundTypes', 10, '>b')),
    ('h', 'enemy_experience_kill_bonus'),
    ('4s', 'entrance_projectile_group_tag'),
    ('4s', 'local_projectile_group_tag'),
    ('4s', 'special_ability_string_list_tag'),
    ('4s', 'exit_projectile_group_tag'),

    ('16x', None),
    # runtime
    ('52x', None),
])

# indexes into bonus_effect_modifiers list in arti
class EffectMods(enum.Enum):
    SLASHING_DAMAGE = enum.auto() # CLOSE_RANGE_PHYSICAL_DAMAGE
    KINETIC_DAMAGE = enum.auto() # LONG_RANGE_PHYSICAL_DAMAGE
    EXPLOSIVE_DAMAGE = enum.auto()
    ELECTRICAL_DAMAGE = enum.auto()
    FIRE_DAMAGE = enum.auto() # MAGICAL_DAMAGE
    PARALYSIS = enum.auto()
    STONE = enum.auto()
    # sb only
    GAS_DAMAGE = enum.auto()
    CONFUSION = enum.auto()

UnitTagFmt = ('UnitTag', [
    ('4s', 'mons'),
    ('4s', 'core'),
])

SequenceNames = [
    "idle_1",
    "moving",
    "placeholder",
    "pause",
    "turning",
    "blocking",
    "damage",
    "pickup",
    "head_shots",
    "celebration",
    "trans_1-2",
    "idle_2",
    "trans_2-1",
    "running",
    "ammo",
    "holding",
    "taunting",
    "gliding",
    "propelled",
]

class ArtifactFlags(enum.Flag, boundary=enum.CONFORM):
    OVERRIDES_OWNER_ATTACK = enum.auto()
    VANISHES_AFTER_LAST_CHARGE = enum.auto()
    # sb only
    OVERRIDES_OWNER_MONSTER = enum.auto()
    KEEPS_CHARGE = enum.auto()
    RESTRICT_OVERRIDES = enum.auto()
    CANNOT_BE_HOLSTERED = enum.auto()
    CANNOT_BE_DISCARDED = enum.auto()
    HAS_TIMED_EXPIRY = enum.auto()
    RESTRICTED_BY_COLLECTION = enum.auto()
    USE_ORIGINAL_DEATH = enum.auto()
    DONT_DROP_ON_DEATH = enum.auto()
    DISPLAY_CHARGES_AS_PERCENT = enum.auto()
    ALWAYS_SLOW_WHEN_HELD = enum.auto()
    OVERRIDES_MONSTER_YAW = enum.auto()
    OVERRIDE_MONSTER_DOESNT_USE_CHARGES = enum.auto()
    OVERRIDE_ATTACK_HIDES_OTHER_MONSTER_ATTACKS = enum.auto()
    DOES_NOT_OVERRIDE_MONSTER_EFFECT_MODIFIERS = enum.auto()
    PROJECTILE_PICKUP_ADDS_CHARGES = enum.auto()
    CHARGES_DROP_AS_AMMO = enum.auto()
    OVERRIDES_MONSTER_COLLECTION = enum.auto()
    OVERRIDES_MONSTER_PERMANENTLY = enum.auto()
    USES_CHARGE_EVEN_ON_ACTION_CHANGE_FLAG = enum.auto()

MAX_ARTI_PROJ = 4
USED_ARTI_EFFECT_MODS_SB = 9
MAX_ARTI_EFFECT_MODS_SB = 16
USED_ARTI_EFFECT_MODS_TFL = 7
MAX_ARTI_EFFECT_MODS_TFL = 12
ArtifactFmt = ('Artifact', [
    ('L', 'flags', ArtifactFlags),
    ('4s', 'monster_restriction_tag'),
    ('h', 'maximum_charges'),
    ('h', 'initial_charges_lower_bound'),
    ('h', 'initial_charges_delta'),
    ('h', 'monster_restriction_type'),
    ('4s', 'collection_tag'),
    ('h', 'sequence_inventory'),
    ('h', 'sequence_2'),
    ('h', 'sequence_3'),
    ('h', 'sequence_4'),
    (f'{MAX_ARTI_PROJ*4}s', 'projectile_tags', codec.list_pack('ArtifactProjTags', MAX_ARTI_PROJ, '>4s')),
    ('L', 'bonus_monster_flags'),
    ('h', 'monster_override_type'),
    ('h', 'expiry_timer'),
    (f'{MAX_ARTI_EFFECT_MODS_SB*2}s', 'bonus_effect_modifiers', codec.list_pack(
        'ArtifactEffectMods', MAX_ARTI_EFFECT_MODS_SB, '>h'
    )),
    (f'{codec.data_size(AttackDefFmt)}s', 'override_attack', codec.codec(AttackDefFmt)),
    ('4s', 'special_ability_string_list_tag'),
    ('4s', 'override_tag'),
    ('12x', None),
])

ArtifactFmtTFL = ('ArtifactTFL', [
    ('L', 'flags', ArtifactFlags),
    ('4s', 'monster_restriction_tag'),
    ('h', 'specialization_restriction'),
    ('h', 'initial_charges_lower_bound'),
    ('h', 'initial_charges_delta'),
    ('2x', None),
    ('4s', 'collection_tag'),
    ('h', 'sequence_inventory'),
    ('h', 'sequence_2'),
    ('h', 'sequence_3'),
    ('h', 'sequence_4'),
    (f'{MAX_ARTI_PROJ*4}s', 'projectile_tags', codec.list_pack('ArtifactProjTags', MAX_ARTI_PROJ, '>4s')),
    ('L', 'bonus_monster_flags'),
    ('L', 'bonus_terrain_flags'),
    (f'{MAX_ARTI_EFFECT_MODS_TFL*2}s', 'bonus_effect_modifiers', codec.list_pack(
        'ArtifactEffectMods', MAX_ARTI_EFFECT_MODS_TFL, '>h'
    )),
    (f'{codec.data_size(AttackDefFmtTFL)}s', 'override_attack', codec.codec(AttackDefFmtTFL)),
    ('4s', 'special_ability_string_list_tag'),
    ('4x', None),
    ('12x', None),
])

def sequence_name(idx):
    if idx < len(SequenceNames):
        return SequenceNames[idx]
    else:
        return ''

def sequence_by_name(name):
    if name in SequenceNames:
        return SequenceNames.index(name)
    return -1

def tfl2sb_artifact(tfl_header, tag_content, tag_map, coll_map=None):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_arti = parse_artifact(1, tfl_tag_data)

    # 2. Effect modifiers
    # TFL didn't use these, and they're usually all set to 0
    # Need to set a flag to make sure they don't affect the monster
    flags = tfl_arti.flags | ArtifactFlags.DOES_NOT_OVERRIDE_MONSTER_EFFECT_MODIFIERS
    # Zero them out anyway
    bonus_effect_modifiers = MAX_ARTI_EFFECT_MODS_SB * b'\x00\x00'
    all_on = b'\xff' * 4

    # if utils.maybe_map(tfl_arti.collection_tag, coll_map) != tfl_arti.collection_tag:
    #     print('SWAPMAP ARTI', tfl_arti.collection_tag, utils.maybe_map(tfl_arti.collection_tag, coll_map))

    tfl_mons_header = None
    mons_tag = codec.decode_string(tfl_arti.monster_restriction_tag)
    if mons_tag in tag_map['mons']:
        (mons_header, mons_content) = tag_map['mons'][mons_tag]
        tfl_mons_header = parse_tag(1, mons_content)
    if not tfl_mons_header:
        print(f'ARTI_NO_MONS {tfl_header.tag_id} [{tfl_header.name}]', mons_tag)

    sb_arti = codec.input_codec(ArtifactFmt)(
        # Map to existing port tag id, for detail matching
        collection_tag=utils.maybe_map(tfl_arti.collection_tag, coll_map),

        flags=flags.value,
        monster_restriction_tag=tfl_arti.monster_restriction_tag,
        initial_charges_lower_bound=tfl_arti.initial_charges_lower_bound,
        initial_charges_delta=tfl_arti.initial_charges_delta,
        sequence_inventory=tfl_arti.sequence_inventory,
        sequence_2=tfl_arti.sequence_2,
        sequence_3=tfl_arti.sequence_3,
        sequence_4=tfl_arti.sequence_4,
        projectile_tags=tfl_arti.projectile_tags.value,
        bonus_monster_flags=tfl_arti.bonus_monster_flags,
        bonus_effect_modifiers=bonus_effect_modifiers,
        override_attack=tfl2sb_attack(tfl_arti.override_attack, tfl_mons_header).value,
        special_ability_string_list_tag=tfl_arti.special_ability_string_list_tag,

        # Not in TFL tag
        maximum_charges=-1,
        monster_restriction_type=0,
        monster_override_type=0,
        expiry_timer=0,
        override_tag=all_on,
    )

    sb_full_content = sb_arti.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def parse_artifact(game_version, data):
    return myth_headers.parse_tag(ArtifactFmtTFL if game_version == 1 else ArtifactFmt, data)

def parse_unit(data):
    return myth_headers.parse_tag(UnitTagFmt, data)

def get_spellings(tags, data_map, mons, mons_header):
    spelling_default = ([str(mons_header.name), str(mons_header.name)], None)
    if codec.all_on(mons.spelling_string_list_tag) or codec.all_off(mons.spelling_string_list_tag):
        spellings = spelling_default
    else:
        spelling_data = loadtags.get_tag_data(
            tags, data_map, 'stli', codec.decode_string(
                mons.spelling_string_list_tag
            )
        )
        if spelling_data:
            (spelling_header, spelling_text) = myth_headers.parse_text_tag(spelling_data)
            spellings = (myth_headers.parse_stli(spelling_text), mons.spelling_string_list_tag)
        else:
            spellings = spelling_default
    return spellings

def get_names(tags, data_map, mons, mons_header):
    name_default = ([], None)
    if codec.all_on(mons.names_string_list_tag) or codec.all_off(mons.names_string_list_tag):
        return name_default
    else:
        name_data = loadtags.get_tag_data(
            tags, data_map, 'stli', codec.decode_string(
                mons.names_string_list_tag
            )
        )
        if name_data:
            (name_header, name_text) = myth_headers.parse_text_tag(name_data)
            names = (myth_headers.parse_stli(name_text), mons.names_string_list_tag)
        else:
            names = name_default
    return names


def parse_tag(game_version, data):
    return myth_headers.parse_tag(MonsTagFmtTFL if game_version == 1 else MonsTagFmt, data)

def tfl2sb_attacks(tag_map, tfl_mons_header):
    tfl_attacks = tfl_mons_header.attacks
    num_attacks = tfl_mons_header.number_of_attacks

    is_missile = False
    sb_attacks = bytearray()
    pad_attacks = MAX_ATTACKS
    for idx in range(num_attacks):
        tfl_attack = tfl_attacks[idx]

        proj_tag = codec.String(tfl_attack.projectile_tag)
        extra_flags = AttackExtraFlag(0)
        if proj_tag in tag_map['proj']:
            (proj_header, proj_content) = tag_map['proj'][proj_tag]
            proj = myth_projectile.parse_proj(2, proj_content)

            # Add TFL missile extended flag
            if not proj.flags & (
                myth_projectile.ProjFlags.IS_LIGHTNING |
                myth_projectile.ProjFlags.MELEE_ATTACK
            ):
                is_missile = True

            # TFL non reflexive special abilities need the
            # m2-only CAN_BE_USED_AGAINST_FRIENDLIES extra flag to
            # match TFL behaviour

            # TFL jmen could waste roots by healing the ground. We're keeping this behaviour
            # for accuracy, but the "fix" is to set the CENTERED_ON_TARGET flag on the proj
            if (
                AttackFlagTFL.IS_SPECIAL_ABILITY in tfl_attack.flags and
                AttackFlagTFL.IS_REFLEXIVE not in tfl_attack.flags
            ):
                extra_flags |= AttackExtraFlag.CAN_BE_USED_AGAINST_FRIENDLIES

        sb_attack = tfl2sb_attack(tfl_attack, tfl_mons_header, extra_flags.value)
        sb_attacks += sb_attack.value
        pad_attacks -= 1
    sb_attacks += pad_attacks * b'\0' * codec.data_size(AttackDefFmt)
    return bytes(sb_attacks), is_missile

def tfl2sb_attack(tfl_attack, tfl_mons_header, extra_flags=0):
    flags = AttackFlag(tfl_attack.flags.value & SHARED_ATTACK_FLAG_MASK)
    if AttackFlagTFL.VS_GIANT_SIZED in tfl_attack.flags:
        flags |= AttackFlag.VS_GIANT_SIZED
    if AttackFlagTFL.PROHIBITED_VS_GIANT_SIZED in tfl_attack.flags:
        flags |= AttackFlag.PROHIBITED_VS_GIANT_SIZED
    
    # Detect dorfs to set necessary m2-only flags
    dorf_flags = (
        AttackFlag.IS_INDIRECT |
        AttackFlag.DOES_NOT_REQUIRE_A_FIRING_SOLUTION |
        AttackFlag.AIMED_AT_TARGETS_FEET |
        AttackFlag.LEADS_TARGET
    )
    if dorf_flags in flags:
        # Unity adds this for dwarfs, so do we
        flags |= AttackFlag.LOB_TO_HIT_LOWER_NEARBY_UNITS
        # m2 dwarfs also have these but they work against lobbing
        # IS_FIXED_PITCH and DONT_SHOOT_OVER_NEARBY_UNITS

    AttackDef = codec.input_codec(AttackDefFmt)
    AttackSeq = codec.input_codec(AttackSequenceFmt)
    sequences = bytearray()
    pad_seqs = MAX_ATTACK_SEQS
    for seq_idx, seq_flags in [
        (tfl_attack.sequence_index, AttackSequenceFlags.NORMAL),
        (tfl_attack.declined_sequence_index, AttackSequenceFlags.DECLINATED),
        (tfl_attack.elevated_sequence_index, AttackSequenceFlags.ELEVATED),
    ]:
        if seq_idx > -1:
            seq = AttackSeq(
                flags=seq_flags,
                sequence_index=seq_idx,
                skip_fraction=0,
            )
            sequences += seq.value
            pad_seqs -= 1
    sequences += pad_seqs * codec.encode_data(AttackSequenceFmt, (1, -1, 0))

    # Recovery time needs conversion for Myth 2's broken implementation
    # Removes the default 15 tick attack timer and adds the frequency lower bound
    # which the delta is later added on to
    recovery_time = tfl_attack.recovery_time.value - 15
    if tfl_mons_header:
        recovery_time += tfl_mons_header.attack_frequency_lower_bound.value

    return AttackDef(
        # Converted
        flags=flags.value,
        sequences=bytes(sequences),
        # Linked tags copied as-is for now
        # Might need to be rewritten if any clashes, or to match Patch Unity
        projectile_tag=tfl_attack.projectile_tag,
        # Copied as is
        miss_fraction=tfl_attack.miss_fraction.value,
        minimum_range=tfl_attack.minimum_range.value,
        maximum_range=tfl_attack.maximum_range.value,
        repetitions=tfl_attack.repetitions,
        initial_velocity_lower_bound=tfl_attack.initial_velocity_lower_bound.value,
        # TFL had negative deltas for dwarven heroes and pathfinders, usually clamped by the engine
        # but M2 bugs mean it isn't always, resulting in over aiming dwarfs
        initial_velocity_delta=max(0, tfl_attack.initial_velocity_delta.value),
        initial_velocity_error=tfl_attack.initial_velocity_error.value,
        recovery_time=recovery_time,
        recovery_time_experience_delta=tfl_attack.recovery_time_experience_delta.value,
        # This is a multiplier, TFL didn't have it, so set to 1
        velocity_improvement_with_experience=1,
        # Not preset in TFL, set
        mana_cost=0,
        extra_flags=extra_flags,
    )

def tfl2sb_mons(tfl_header, tag_content, tag_map, coll_map=None):
    # 1. Parse TFL content
    tfl_tag_data = tfl_header.value + tag_content
    tfl_mons_header = parse_tag(1, tfl_tag_data)

    # 2a. Create OBJE, combine mons tag with object tag values
    obje_tag_id = myth_object.tfl2sb_mons_obje(tfl_header, tfl_mons_header, tag_map)
    
    # 2b. Convert attacks
    # Attack frequency and recovery time need conversion for Myth 2's broken
    # implementation. Lower bound is subtracted from delta so we need to set it
    # to 0. It gets added onto the per attack recovery time instead
    attack_frequency_lower_bound = 0
    attack_frequency_delta = tfl_mons_header.attack_frequency_delta.value

    (attacks, is_attack_missile) = tfl2sb_attacks(tag_map, tfl_mons_header)
    flags = tfl_mons_header.flags
    is_mons_missile = tfl_mons_header.monster_class == MonsClass.MISSILE
    is_mons_giant = MonsFlag.IS_GIANT_SIZED in flags

    # 2c. Set extended flags
    # Unity sets weird flags on the ghol
    # They just look like side effects of not clearing out the terrain costs
    # They appear to all have no effect, we'll skip them
    # MOVES_TO_POSITION_TO_SHOOT_UPHILL # this appears to only have an effect on zero gravity projectiles (guns, ww2)
    # SHIFT_CLICK_TARGETS_GROUP # inert, not a missile unit
    # CHASES_ENEMIES_INTELLIGENTLY # this is default m2 behaviour since 1.6

    # vTFL enables these flags automatically so we don't
    # WALKS_AROUND_LARGE_UNIT_BLOCKAGES
    # CHASES_ENEMY_DURING_ATTACK_RECOVERY
    # RESPONDS_TO_ENEMIES_WHEN_ATTACKING (vtfl is the only way to enable this, the flag is ignored)
    # SHIFT_CLICK_TARGETS_GROUP (missile class units)

    # Unity sets these, so we do
    # TURNS_IN_A_CURVE (except for balor? maybe an oversight, test)
    # MISSILE_ATTACK_NOT_HEIGHT_AFFECTED (only affects attack projectiles that aren't melee or lightning)

    # Not an extended flag, but an attack flag that Unity also sets
    # LOB_TO_HIT_LOWER_NEARBY_UNITS (on dorfs, handled in tfl2sb_attack

    # First set movement modifiers to 0 for any -1 costs
    terrain_costs = tfl_mons_header.terrain_costs
    movement_modifiers = tfl_mons_header.movement_modifiers
    # movement_modifiers = tfl_mons_header.movement_modifiers.replace_raw(
    new_movement_modifiers = codec.input_codec(MonsMovementModsFmt)(
        dwarf_depth_media=0 if terrain_costs.dwarf_depth_media < 0 else movement_modifiers.dwarf_depth_media.value,
        human_depth_media=0 if terrain_costs.human_depth_media < 0 else movement_modifiers.human_depth_media.value,
        giant_depth_media=0 if terrain_costs.giant_depth_media < 0 else movement_modifiers.giant_depth_media.value,
        deep=0 if terrain_costs.deep < 0 else movement_modifiers.deep.value,
        sloped=0 if terrain_costs.sloped < 0 else movement_modifiers.sloped.value,
        steep=0 if terrain_costs.steep < 0 else movement_modifiers.steep.value,
        grass=0 if terrain_costs.grass < 0 else movement_modifiers.grass.value,
        desert=0 if terrain_costs.desert < 0 else movement_modifiers.desert.value,
        rocky=0 if terrain_costs.rocky < 0 else movement_modifiers.rocky.value,
        marsh=0 if terrain_costs.marsh < 0 else movement_modifiers.marsh.value,
        snow=0 if terrain_costs.snow < 0 else movement_modifiers.snow.value,
        unused_0=0 if terrain_costs.unused_0 < 0 else movement_modifiers.unused_0.value,
        unused_1=0 if terrain_costs.unused_1 < 0 else movement_modifiers.unused_1.value,
        unused_2=0 if terrain_costs.unused_2 < 0 else movement_modifiers.unused_2.value,
        walking_impassable=0 if terrain_costs.walking_impassable < 0 else movement_modifiers.walking_impassable.value,
        flying_impassable=0 if terrain_costs.flying_impassable < 0 else movement_modifiers.flying_impassable.value,
    )

    ext_sloped = ExtendedFlagsSloped(0)
    ext_grass = ExtendedFlagsGrass.TURNS_IN_A_CURVE
    ext_desert = ExtendedFlagsDesert(0)
    if is_attack_missile:
        ext_desert |= ExtendedFlagsDesert.MISSILE_ATTACK_NOT_HEIGHT_AFFECTED
    flags |= MonsFlag.USE_EXTENDED | MonsFlag.IGNORES_TERRAIN_COSTS_FOR_IMPASSABILITY
    new_terrain_costs = terrain_costs._replace_raw(
        sloped=ext_sloped.value,
        grass=ext_grass.value,
        desert=ext_desert.value,
        marsh=5, # maximum_experience_points - 5 is default
        # these are enabled by a tick box, but normalise them anyway
        steep=0, # block_timer_cost
        rocky=0, # run_speed_modifier
        snow=0, # charge_range
    )

    # 2c. Choose sensible defaults
    size = 1 # man
    if is_mons_giant:
        size = 2 # giant

    # pathfinding_radius = int(0.1 * WORLD_POINT_SF) # loathing default = 51
    pathfinding_radius = 77 # fallen levels ports fallback apparent generic default
    if is_mons_giant:
        pathfinding_radius = 220 # unity default giant
    elif is_mons_missile:
        pathfinding_radius = 159 # unity default missile
    elif tfl_mons_header.monster_class == MonsClass.MELEE:
        pathfinding_radius = 169 # unity default melee
    elif tfl_mons_header.monster_class == MonsClass.SUICIDE:
        pathfinding_radius = 164 # unity default wight

    # 2d. Add missing sequences
    seq_idxs = tfl_mons_header.sequence_indexes
    seq_idxs.resize(26)
    # These didn't exist in TFL
    seq_idxs[sequence_by_name('pause')] = seq_idxs[sequence_by_name('holding')]
    seq_idxs[sequence_by_name('turning')] = seq_idxs[sequence_by_name('moving')]
    # Existed in TFL but only primary transition was used in code, and some (e.g. spiders
    # were missing the sequence id so just copy it over
    seq_idxs[sequence_by_name('trans_2-1')] = seq_idxs[sequence_by_name('trans_1-2')]
    # TFL didn't have taunt, but this allows e.g. converted duffs/jmen to taunt
    # slightly less accurate, but a small concession to modernity
    seq_idxs[sequence_by_name('taunting')] = seq_idxs[sequence_by_name('celebration')]

    # if utils.maybe_map(tfl_mons_header.collection_tag, coll_map) != tfl_mons_header.collection_tag:
    #     print('SWAPMAP MONS', tfl_mons_header.collection_tag, utils.maybe_map(tfl_mons_header.collection_tag, coll_map))

    all_on = b'\xff' * 4
    sb_mons_header = codec.input_codec(MonsTagFmt)(
        # SB values that didn't exist in TFL
        size=size,
        pathfinding_radius=pathfinding_radius,

        # Map to existing port tag id, for detail matching
        collection_tag=utils.maybe_map(tfl_mons_header.collection_tag, coll_map),

        # Rest of these linked tags copied as-is for now
        # Might need to be rewritten if any clashes, or to match Patch Unity
        exploding_projectile_group_tag=tfl_mons_header.exploding_projectile_group_tag,
        melee_impact_projectile_group_tag=tfl_mons_header.melee_impact_projectile_group_tag,
        dying_projectile_group_tag=tfl_mons_header.dying_projectile_group_tag,
        spelling_string_list_tag=tfl_mons_header.spelling_string_list_tag,
        names_string_list_tag=tfl_mons_header.names_string_list_tag,
        flavor_string_list_tag=tfl_mons_header.flavor_string_list_tag,
        sound_tags=tfl_mons_header.sound_tags.value,
        blocked_impact_projectile_group_tag=tfl_mons_header.blocked_impact_projectile_group_tag,
        absorbed_impact_projectile_group_tag=tfl_mons_header.absorbed_impact_projectile_group_tag,
        ammunition_projectile_tag=tfl_mons_header.ammunition_projectile_tag,
        entrance_projectile_group_tag=tfl_mons_header.entrance_projectile_group_tag,
        local_projectile_group_tag=tfl_mons_header.local_projectile_group_tag,
        special_ability_string_list_tag=tfl_mons_header.special_ability_string_list_tag,
        exit_projectile_group_tag=tfl_mons_header.exit_projectile_group_tag,

        # Mons values converted as-is
        flags=flags.value,
        sequence_indexes=seq_idxs.value,
        terrain_costs=new_terrain_costs.value,
        movement_modifiers=new_movement_modifiers.value,
        absorbed_fraction=tfl_mons_header.absorbed_fraction.value,
        warning_distance=tfl_mons_header.warning_distance,
        critical_distance=tfl_mons_header.critical_distance,
        healing_fraction=tfl_mons_header.healing_fraction.value,
        initial_ammunition_lower_bound=tfl_mons_header.initial_ammunition_lower_bound,
        initial_ammunition_delta=tfl_mons_header.initial_ammunition_delta,
        activation_distance=tfl_mons_header.activation_distance,
        turning_speed=tfl_mons_header.turning_speed.value,
        # vTFL apparently knocks 10% off the movement speed
        # so we don't want to reduce it ourselves
        base_movement_speed=tfl_mons_header.base_movement_speed,
        left_handed_fraction=tfl_mons_header.left_handed_fraction,
        number_of_attacks=tfl_mons_header.number_of_attacks,
        desired_projectile_volume=tfl_mons_header.desired_projectile_volume,
        maximum_ammunition_count=tfl_mons_header.maximum_ammunition_count,
        hard_death_system_shock=tfl_mons_header.hard_death_system_shock,
        flinch_system_shock=tfl_mons_header.flinch_system_shock.value,
        monster_class=tfl_mons_header.monster_class,
        monster_allegiance=tfl_mons_header.monster_allegiance,
        experience_point_value=tfl_mons_header.experience_point_value,
        visibility_type=tfl_mons_header.visibility_type,
        combined_power=tfl_mons_header.combined_power,
        longest_range=tfl_mons_header.longest_range.value,
        cost=tfl_mons_header.cost,
        sound_types=tfl_mons_header.sound_types.value,

        # Converted
        object_tag=obje_tag_id,
        attacks=attacks,
        attack_frequency_lower_bound=attack_frequency_lower_bound,
        attack_frequency_delta=attack_frequency_delta,
        use_attack_frequency=1,

        # Default empty values, not present in TFL
        burning_death_projectile_group_tag=all_on,
        experience_kill_bonus=0,
        experience_bonus_radius=0,
        propelled_system_shock=0,
        damage_to_propulsion=0,
        map_action_tag=all_on,
        hack_flags=0,
        more_hack_flags=0,
        maximum_mana=0,
        mana_recharge_rate=0,
        berserk_system_shock=0,
        berserk_vitality=0,
        maximum_artifacts_carried=0,
        initial_artifacts_projectile_group_tag=all_on,
        extra_flags=0

        # Unused
        # visual_distance
        # intelligence
        # melee_power
        # sound_pitch_lower_bound
        # sound_pitch_delta
    )

    sb_full_content = sb_mons_header.value

    # 3. Make new SB headers
    sb_header = myth_headers.tfl2sb(tfl_header, sb_full_content)
    return (sb_header, sb_full_content)

def encode_tag(tag_header, mons_tag):
    tag_data = mons_tag.value

    tag_data_size = len(tag_data)

    # Adjust tag header size
    new_tag_header = myth_headers.normalise_tag_header(
        tag_header,
        tag_data_size=tag_data_size
    )
    return (
        new_tag_header.value
        + tag_data
    )

def unit_stats(tags, data_map, tag_id):
    unit_data = loadtags.get_tag_data(tags, data_map, 'unit', tag_id)
    unit_tag = parse_unit(unit_data)
    (mons_loc, mons_header, mons_data) = loadtags.get_tag_info(
        tags, data_map, 'mons', codec.decode_string(unit_tag.mons)
    )
    return mons2stats.get_mons_dict(myth_headers.game_version(mons_header), tags, data_map, mons_header, mons_data, mons_loc)
