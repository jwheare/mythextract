#!/usr/bin/env python3
import enum
import os

import myth_headers
import codec
import loadtags
import utils

DEBUG = (os.environ.get('DEBUG') == '1')

class ObjeFlags(enum.Flag):
    DRAW_SELECTION_BOX = enum.auto()
    DRAW_VITALITY_BOX = enum.auto()
    MAINTAINS_CONSTANT_HEIGHT_ABOVE_MESH = enum.auto()
    IGNORE_MODEL_AND_OBJECT_COLLISIONS = enum.auto()
    OBJECT_IS_SOLID = enum.auto()
    OBJECT_CANNOT_BE_DEFLECTED = enum.auto()
    OBJECT_IGNORES_AREA_OF_EFFECT_DAMAGE = enum.auto()
    OBJECT_NOT_ACCELERATED_BY_DAMAGE = enum.auto()

ObjeEffectFmt = ('ObjeEffect', [
    ('h', 'slashing_damage', codec.ShortFixed),
    ('h', 'kinetic_damage', codec.ShortFixed),
    ('h', 'explosive_damage', codec.ShortFixed),
    ('h', 'electric_damage', codec.ShortFixed),
    ('h', 'fire_damage', codec.ShortFixed),
    ('h', 'paralysis_duration', codec.ShortFixed),
    ('h', 'stone', codec.ShortFixed),
    ('h', 'gas_damage', codec.ShortFixed),
    ('h', 'confusion', codec.ShortFixed),
    ('14x', None),
])
ObjeEffectI = codec.input_codec(ObjeEffectFmt)

ObjeTagFmt = ('ObjeTag', [
    ('h', 'flags', ObjeFlags),
    ('h', 'gravity', codec.World),
    ('h', 'elasticity', codec.ShortFixed),
    ('h', 'terminal_velocity', codec.World),
    ('h', 'vitality_lower_bound', codec.ShortFixed),
    ('h', 'vitality_delta', codec.short_fixed_delta('vitality_lower_bound')),
    ('h', 'scale_lower_bound', codec.ShortFixed),
    ('h', 'scale_delta', codec.short_fixed_delta('scale_lower_bound')),
    ('32s', 'effect_modifiers', codec.codec(ObjeEffectFmt)),
    ('h', 'minimum_damage', codec.ShortFixed),
    ('14x', None),
])
ObjeTagI = codec.input_codec(ObjeTagFmt)

ObjeTagFmtTFL = ('ObjeTagTFL', [
    ('h', 'gravity', codec.WorldTFL),
    ('h', 'elasticity', codec.ShortFixed),
    ('h', 'terminal_velocity', codec.WorldTFL),
    ('10x', None),
])

EFFECT_ONE = ObjeEffectI(
    slashing_damage=codec.SHORT_FIXED_SF,
    kinetic_damage=codec.SHORT_FIXED_SF,
    explosive_damage=codec.SHORT_FIXED_SF,
    electric_damage=codec.SHORT_FIXED_SF,
    fire_damage=codec.SHORT_FIXED_SF,
    paralysis_duration=codec.SHORT_FIXED_SF,
    stone=codec.SHORT_FIXED_SF,
    gas_damage=0,
    confusion=0,
)
EFFECT_ZERO = ObjeEffectI(
    slashing_damage=0,
    kinetic_damage=0,
    explosive_damage=0,
    electric_damage=0,
    fire_damage=0,
    paralysis_duration=0,
    stone=0,
    gas_damage=0,
    confusion=0,
)
EFFECT_EXPLOSIVE = EFFECT_ZERO._replace(
    explosive_damage=codec.SHORT_FIXED_SF,
    electric_damage=codec.SHORT_FIXED_SF,
    fire_damage=codec.SHORT_FIXED_SF,
)

DEFAULT_OBJE = ObjeTagI(
    flags=0,
    gravity=-2,
    elasticity=int(codec.SHORT_FIXED_SF / 2),
    terminal_velocity=0,
    
    effect_modifiers=EFFECT_ONE.value,
    
    vitality_lower_bound=codec.SHORT_FIXED_SF, # 1-1
    vitality_delta=0,
    scale_lower_bound=codec.SHORT_FIXED_SF, # 1-1
    scale_delta=0,
    minimum_damage=0,
)
ZERO_OBJE = DEFAULT_OBJE._replace(
    effect_modifiers=EFFECT_ZERO.value
)

PROJ_PRESETS = {
    # basic projectile / baob:basic object (also ball:ball) (proj: most)
    b'bapr': (b'basic projectile', ZERO_OBJE),
    # small projectile (proj: various body parts)
    b'smpr': (b'small projectile', ZERO_OBJE._replace(
        scale_lower_bound=229, # 0.895-1.098
        scale_delta=53
    )),

    # basic vapor / bava:basic vapor (also impa:impact) (proj)
    b'bava': (b'basic vapor', ZERO_OBJE._replace(
        gravity=0,
        elasticity=0,
    )),
    # small vapor (proj: smoke, gases, etc)
    b'smva': (b'small vapor', ZERO_OBJE._replace(
        gravity=0,
        elasticity=0,
        scale_lower_bound=229, # 0.895-1.098
        scale_delta=53,
    )),
    # dust / bava:basic vapor (proj)
    b'dust': (b'dust', ZERO_OBJE._replace(
        gravity=0,
        elasticity=0,
        scale_lower_bound=175, # 0.684-1.297
        scale_delta=158,
    )),
    # blood / bloo:blood (proj: flowing, includes leaves, spray)
    b'bloo': (b'blood', ZERO_OBJE._replace(
        elasticity=int(codec.SHORT_FIXED_SF / 4),
        scale_lower_bound=225, # 0.879-1.102
        scale_delta=58,
    )),
    # heavy projectile / heob:heavy object (torsos and large stone chunks)
    b'heob': (b'heavy projectile', ZERO_OBJE._replace(
        elasticity=51,
    )),
    # fast descending monster / fadm:fast descending monster (spiders proj)
    b'fadm': (b'fast descending monster', ZERO_OBJE._replace(
        elasticity=50,
    )),
    # descending monster / demo:descending monster (paratrooper proj)
    b'demo': (b'descending monster', ZERO_OBJE._replace(
        gravity=-1,
        elasticity=0,
        terminal_velocity=-12,
    )),
}
SCEN_PRESETS = {
    # basic scenery / baob:basic object (scen: most)
    b'basc': (b'basic scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        vitality_lower_bound=codec.SHORT_FIXED_SF, # 1-1
        vitality_delta=0,
    )),
    # basic weak scenery / baob:basic object (scen: most)
    b'baws': (b'basic scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        vitality_lower_bound=146, # 0.570-0.680
        vitality_delta=29,
    )),
    # small scenery / baob:basic object
    b'smsc': (b'small scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        vitality_lower_bound=146, # 0.570-0.680
        vitality_delta=29,
        scale_lower_bound=int(codec.SHORT_FIXED_SF / 2), # 0.5-0.5
        scale_delta=0,
    )),
    # medium scenery / baob:basic object
    b'mbsc': (b'medium scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        scale_lower_bound=codec.SHORT_FIXED_SF, # 1-1.5
        scale_delta=int(codec.SHORT_FIXED_SF / 2) + 1,
    )),
    # medium weak scenery / baob:basic object
    b'mwsc': (b'medium weak scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        vitality_lower_bound=146, # 0.570-0.680
        vitality_delta=29,
        scale_lower_bound=codec.SHORT_FIXED_SF, # 1-1.5
        scale_delta=int(codec.SHORT_FIXED_SF / 2) + 1,
    )),
    # large scenery / baob:basic object
    b'lasc': (b'large scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        vitality_lower_bound=146, # 0.570-0.680
        vitality_delta=29,
        scale_lower_bound=int(3 * (codec.SHORT_FIXED_SF / 2)), # 1.5-1.5
        scale_delta=0,
    )),
    # larger scenery / baob:basic object
    b'rwsc': (b'larger scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        scale_lower_bound=int(3 * (codec.SHORT_FIXED_SF / 2)), # 1.5-2.5
        scale_delta=codec.SHORT_FIXED_SF + 1,
    )),
    # larger weak scenery / baob:basic object
    b'rbsc': (b'larger weak scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_EXPLOSIVE.value,
        vitality_lower_bound=146, # 0.570-0.680
        vitality_delta=29,
        scale_lower_bound=int(3 * (codec.SHORT_FIXED_SF / 2)), # 1.5-2.5
        scale_delta=codec.SHORT_FIXED_SF + 1,
    )),
    # invulnerable scenery / baob:basic object
    b'insc': (b'invulnerable scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_ZERO.value,
    )),
    # medium invulnerable scenery / baob:basic object
    b'mins': (b'medium invulnerable scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_ZERO.value,
        scale_lower_bound=codec.SHORT_FIXED_SF, # 1-1.125
        scale_delta=int(codec.SHORT_FIXED_SF / 8) + 1,
    )),
    # large invulnerable scenery / baob:basic object (marsh big trees)
    b'lins': (b'large invulnerable scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_ZERO.value,
        scale_lower_bound=int(3 * (codec.SHORT_FIXED_SF / 2)), # 1.5-1.5
        scale_delta=0,
    )),
    # larger invulnerable scenery / baob:basic object (marsh big trees)
    b'rins': (b'larger invulnerable scenery', DEFAULT_OBJE._replace(
        effect_modifiers=EFFECT_ZERO.value,
        scale_lower_bound=int(3 * (codec.SHORT_FIXED_SF / 2)), # 1.5-2.5
        scale_delta=codec.SHORT_FIXED_SF + 1,
    )),
}

def parse_obje(game_version, data):
    return myth_headers.parse_tag(ObjeTagFmtTFL if game_version == 1 else ObjeTagFmt, data)

def make_obje(new_obje_tag, tag_map, name, obje_tag_id=None):
    # Make the tag
    tag_type_key = 'new_obje'
    new_obje_tag_content = new_obje_tag.value
    name_str = codec.decode_string(name)
    if obje_tag_id is None:
        obje_tag_id = loadtags.unique_tag_id(
            tag_map, tag_type_key, myth_headers.generate_tag_id(name_str)
        )
    if DEBUG:
        print('- OBJE: ', utils.crc_32(new_obje_tag_content), obje_tag_id, name_str)
    obje_tag_header = myth_headers.create_tag_header(
        b'obje', obje_tag_id, name, len(new_obje_tag_content)
    )
    if tag_type_key not in tag_map:
        tag_map[tag_type_key] = {}
    tag_map[tag_type_key][codec.String(obje_tag_id)] = (
        obje_tag_header, obje_tag_header.value + new_obje_tag_content
    )
    return obje_tag_id

def tfl_scen_health_profile(det_chance, safe_accel):
    # TFL used velocity and a random chance to determine scenery destruction
    # SB just relies on vitality and effect modifiers, so let's fudge some values!
    # safe_accel = maximum_safe_acceleration # in world distance
    # det_chance = acceleration_detonation_fraction # 0 | 0.5 | 0.75 | 1
    if det_chance == 0:
        # No detonation chance, leave vitality at 1 and set all modifiers to 0
        effect_modifiers = EFFECT_ZERO
        vitality_lo = 1
        vitality_delta = 0
    else:
        # Chance to detonate, set the modifier values for explosive, electrical and fire
        effect_modifiers = EFFECT_EXPLOSIVE
        # No threshold
        if safe_accel == 0:
            vitality_lo = 1 / det_chance
            vitality_delta = 0
        else:
            # In TFL damage is converted to velocity by downshifting >> 4
            # same as dividing by 16, but we multiply damage number in fixed by
            # 256 to get the integer value. so integer velocity is:
            # fixed damage * (256/16) aka * 16
            # Treat velocity the same as acceleration for these purposes
            damage_lo = 5
            damage_hi = 6
            number_of_hits_lower = safe_accel.value / (damage_lo * 16)
            number_of_hits_upper = safe_accel.value / (damage_hi * 16)
            # Lower bound vitality based on upper bound of hits and vice versa
            # But use lower bound of damage for both otherwise they're the same
            vitality_lo = number_of_hits_upper * damage_lo
            vitality_hi = number_of_hits_lower * damage_lo
            vitality_delta = vitality_hi - vitality_lo

    return (effect_modifiers, vitality_lo, vitality_delta)

def make_tfl_preset_objects(tag_map):
    for obj_id, (obj_name, obj) in SCEN_PRESETS.items():
        make_obje(obj, tag_map, obj_name, obj_id)
    for obj_id, (obj_name, obj) in PROJ_PRESETS.items():
        make_obje(obj, tag_map, obj_name, obj_id)

def tfl2sb_mons_effect(tfl_mons_effect):
    return ObjeEffectI(
        slashing_damage=tfl_mons_effect.slashing_damage.value,
        kinetic_damage=tfl_mons_effect.kinetic_damage.value,
        explosive_damage=tfl_mons_effect.explosive_damage.value,
        electric_damage=tfl_mons_effect.electric_damage.value,
        fire_damage=tfl_mons_effect.fire_damage.value,
        paralysis_duration=tfl_mons_effect.paralysis_duration.value,
        stone=tfl_mons_effect.stone.value,
        gas_damage=0,
        confusion=0,
    )

def tfl2sb_mons_obje(tfl_header, tfl_mons_header, tag_map):
    # Not yet converted to SB tag data
    tfl_mons_obje = codec.String(tfl_mons_header.object_tag)
    (_, obje_content) = tag_map['obje'][tfl_mons_obje]
    tfl_obje_tag = parse_obje(1, obje_content)

    # Copy over TFL values from MonsEffectFmtTFL
    effect_modifiers = tfl2sb_mons_effect(tfl_mons_header.effect_modifiers)
    obje_flags = (
        ObjeFlags.DRAW_SELECTION_BOX |
        ObjeFlags.DRAW_VITALITY_BOX
    )
    new_obje_tag = ObjeTagI(
        flags=obje_flags.value,
        # From OBJE tag
        gravity=tfl_obje_tag.gravity.value,
        elasticity=tfl_obje_tag.elasticity.value,
        terminal_velocity=tfl_obje_tag.terminal_velocity.value,

        effect_modifiers=effect_modifiers.value,

        # From MONS tag
        vitality_lower_bound=tfl_mons_header.maximum_vitality.value,
        vitality_delta=0,
        scale_lower_bound=tfl_mons_header.object_scale_lower_bound.value,
        scale_delta=tfl_mons_header.object_scale_delta.value,
        minimum_damage=0,
    )
    # Make the tag
    return make_obje(new_obje_tag, tag_map, tfl_header.name.value)

def match_proj_obje(
    tfl_header, tfl_proj_obje, tfl_obje_tag, tfl_proj_header, tag_map
):
    new_obje_tag = ZERO_OBJE._replace(
        gravity=tfl_obje_tag.gravity.value,
        elasticity=tfl_obje_tag.elasticity.value,
        terminal_velocity=tfl_obje_tag.terminal_velocity.value,

        scale_lower_bound=tfl_proj_header.object_scale_lower_bound.value,
        scale_delta=tfl_proj_header.object_scale_delta.value,
    )

    for obj_id, (obj_name, obj) in PROJ_PRESETS.items():
        if obj.value == new_obje_tag.value:
            if DEBUG:
                print('+ OBJE: ', utils.crc_32(obj.value), obj_id, codec.decode_string(obj_name))
            return obj_id

    # No match, create
    # obje_name = f'{tfl_proj_obje}-p {tfl_header.name}'[:31].encode('ascii')
    obje_name = f'{tfl_header.name}'[:31].encode('ascii')
    return make_obje(new_obje_tag, tag_map, obje_name)

def tfl2sb_proj_obje(tfl_header, tfl_proj_header, tag_map):
    # Not yet converted to SB tag data
    tfl_proj_obje = codec.String(tfl_proj_header.object_tag)
    (_, obje_content) = tag_map['obje'][tfl_proj_obje]
    tfl_obje_tag = parse_obje(1, obje_content)
    return match_proj_obje(
        tfl_header, tfl_proj_obje, tfl_obje_tag, tfl_proj_header, tag_map
    )

def match_scen_obje(
    tfl_header, tfl_scen_obje, tfl_obje_tag, tfl_scen_header, tag_map
):
    (effect_modifiers, vitality_lo, vitality_delta) = tfl_scen_health_profile(
        tfl_scen_header.acceleration_detonation_fraction,
        tfl_scen_header.maximum_safe_acceleration
    )
    new_obje_tag = DEFAULT_OBJE._replace(
        gravity=tfl_obje_tag.gravity.value,
        elasticity=tfl_obje_tag.elasticity.value,
        terminal_velocity=tfl_obje_tag.terminal_velocity.value,
        
        effect_modifiers=effect_modifiers.value,

        vitality_lower_bound=int(codec.SHORT_FIXED_SF * vitality_lo),
        vitality_delta=int(codec.SHORT_FIXED_SF * vitality_delta),

        scale_lower_bound=tfl_scen_header.object_scale_lower_bound.value,
        scale_delta=tfl_scen_header.object_scale_delta.value,
    )

    for obj_id, (obj_name, obj) in SCEN_PRESETS.items():
        if obj.value == new_obje_tag.value:
            if DEBUG:
                print('+ OBJE: ', utils.crc_32(obj.value), obj_id, codec.decode_string(obj_name))
            return obj_id

    # No match, create
    # obje_name = f'{tfl_scen_obje}-s {tfl_header.name}'[:31].encode('ascii')
    obje_name = f'{tfl_header.name}'[:31].encode('ascii')
    return make_obje(new_obje_tag, tag_map, obje_name)

def tfl2sb_scen_obje(tfl_header, tfl_scen_header, tag_map):
    # Not yet converted to SB tag data
    tfl_scen_obje = codec.String(tfl_scen_header.object_tag)
    (_, obje_content) = tag_map['obje'][tfl_scen_obje]
    tfl_obje_tag = parse_obje(1, obje_content)

    return match_scen_obje(
        tfl_header, tfl_scen_obje, tfl_obje_tag, tfl_scen_header, tag_map
    )
