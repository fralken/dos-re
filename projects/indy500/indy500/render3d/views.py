"""The views of the scene: how the original chooses the lists to draw (the levels of detail, the sections of the track, the sky) for the cockpit and for a camera that is high or looks the other way."""
from indy500.drivers import gfx as g
from indy500.render3d.camera import camera_record, set_camera
from indy500.render3d.car_sprites import MirrorSprite, PIT_ALONG, car_sprite, far_sprite, listed_cars, predicate, sort_cars, visible_cars
from indy500.render3d.common import LEVEL
from indy500.core.fixed_math import WORD, signed

# variables of the data segment used here
CAMERA_X = 0x9542
CAMERA_Y = 0x9544
CAMERA_HEIGHT = 0x9546
CAMERA_HEADING = 0x9548
CAMERA_PITCH = 0x954A
CAMERA_ROLL = 0x954C
CAMERA_ALONG = 0x954E
CAMERA_LATERAL = 0x9550
CAMERA_REFERENCE = 0x9552
CAMERA_SECTION = 0x9558                 # the camera's place on the lap in sections of SECTION_LENGTH
FAR_SECTION = 0x955A
BACKWARD_LISTS, BACKWARD_LAST_LISTS = 0x955C, 0x955E    # the two tables of lists of the view the other way or from above (0E86-0E9A)
DRAW_MODE = 0x9568
DETAIL_LEVEL, OTHER_DETAIL_LEVEL = 0x956C, 0x956E      # the two levels of detail, from the tables at 0814h and 0878h (FFF)
EYE_RAISE, EYE_TILT = 0x9570, 0x9574    # added to the height and taken from the pitch of the eye (0D66-0D78); not written by the main code: 0 in the image
SCENE_FLAGS = 0x957B
DRAW_FLAGS = 0x957C
ALONG_LAP = 0x9592
LATERAL = 0x9594
ROAD_DIRECTION = 0x9596                 # the direction of the road at the car (camera_record, 3030)


# --- the cockpit view (the code of 0DD4-0E83) ---------------------------------------------------------------
LEVELS_BASE, PROJECTION_LISTS = 0x480E, 0x4840                  # the tables of the data segment, a word for each far section (954E / 7BCh)
OTHER_WAY_LEVELS, OTHER_WAY_LAST_LEVELS = 0x47AA, 0x47DC         # the same, for the view the other way, drawn at the other level of detail
DETAIL_TABLES = (0x814, 0x878)                                   # the two levels of detail by mode and far section
NEAR_LISTS, NEAR_LISTS_LOW = 0x3ACE, 0x3A92                      # the near lists by section; the second for the first sections when the lateral is below 300
LAST_NEAR_LISTS, LAST_NEAR_LISTS_LOW = 0x3C0A, 0x3BC6
IN_CAR_LINES, OTHER_WAY_LINES = 0x604D, 0x6035                   # the polylines of each section: 5 of them in the car, 11 the other way
BACKDROPS = (0x6011, 0x5FED)                                     # the two objects of the sky when the camera leans too far for the disc
LOW_LATERAL = 300


SECTION_LENGTH, LOD_LENGTH = 0x14A, 0x7BC


def level_of_detail(m, si):
    """FFF: the two levels from the tables at 0814h and 0878h, by the mode `9568` and the index."""
    mode = m[DRAW_MODE]
    if mode == 2:
        m[DETAIL_LEVEL] = m[OTHER_DETAIL_LEVEL] = 0x28
    else:
        m[DETAIL_LEVEL] = m[(2 * mode + 4 * si + DETAIL_TABLES[0]) & WORD]
        m[OTHER_DETAIL_LEVEL] = m[(2 * mode + 4 * si + DETAIL_TABLES[1]) & WORD]


HIGH_CAMERA, ALONG_TABLES, OTHER_WAY_TABLES = 0xC8, (0x44D2, 0x4504), (0x4174, 0x41A6)


def draw_backward(scene, tables=OTHER_WAY_TABLES):
    """The scene when the car does not look along the track or the camera is high (the code of 0E86-0F4E): the same far lists and section, but
    with other lists (the tables `tables` = [955C] and [955E]: 4174h and 41A6h for the other way, 44D2h and 4504h for a camera above C8h) and
    the lines of 6035h."""
    m = scene.m
    m[BACKWARD_LISTS], m[BACKWARD_LAST_LISTS] = tables
    m.data[DRAW_FLAGS] = 0xFF
    section = m[CAMERA_ALONG] // SECTION_LENGTH
    m[CAMERA_SECTION] = section
    far = m[CAMERA_ALONG] // LOD_LENGTH
    if signed(far) <= 4 and signed(m[CAMERA_LATERAL]) < LOW_LATERAL:
        far = (far - 5) & WORD
    far_index = (far << 1) & WORD
    m[FAR_SECTION] = far_index
    level_of_detail(m, far_index)
    first = m[(far_index + LEVELS_BASE) & WORD]
    m[LEVEL] = m[DETAIL_LEVEL]
    scene.draw_first_level(first)
    m[LEVEL] = m[OTHER_DETAIL_LEVEL]
    scene.draw_levels(m[(far_index + OTHER_WAY_LEVELS) & WORD])
    m[LEVEL] = m[DETAIL_LEVEL]
    scene.draw_levels_absolute(first)
    index = (section << 1) & WORD
    scene.polylines(index * 2 + OTHER_WAY_LINES, 11)
    scene.draw_list(m[(m[BACKWARD_LISTS] + far_index) & WORD])
    m[LEVEL] = m[OTHER_DETAIL_LEVEL]
    scene.draw_levels(m[(far_index + OTHER_WAY_LAST_LEVELS) & WORD])
    m[LEVEL] = m[DETAIL_LEVEL]
    scene.draw_levels(m[(far_index + PROJECTION_LISTS) & WORD])
    scene.draw_list(m[(m[BACKWARD_LAST_LISTS] + far_index) & WORD])


def draw_in_car(scene):
    """The scene of the in-car view: the far lists by level, the lines, the section and the near lists."""
    m = scene.m
    m.data[DRAW_FLAGS] = 0
    if signed(m[CAMERA_HEIGHT]) > HIGH_CAMERA:
        return draw_backward(scene, ALONG_TABLES)
    if (m[CAMERA_HEADING] - m[CAMERA_REFERENCE] + 0x2000) & WORD >= 0x4000:
        return draw_backward(scene)
    section = m[CAMERA_ALONG] // SECTION_LENGTH
    m[CAMERA_SECTION] = section
    far = m[CAMERA_ALONG] // LOD_LENGTH
    if signed(far) <= 4 and signed(m[CAMERA_LATERAL]) < LOW_LATERAL:
        far = (far - 5) & WORD
    far_index = (far << 1) & WORD
    m[FAR_SECTION] = far_index
    level_of_detail(m, far_index)
    m[LEVEL] = m[DETAIL_LEVEL]
    scene.draw_levels(m[(far_index + LEVELS_BASE) & WORD])
    index = (section << 1) & WORD
    scene.polylines(index * 2 + IN_CAR_LINES, 5)
    base = NEAR_LISTS
    if signed(index) < 0x3C and signed(m[CAMERA_LATERAL]) < LOW_LATERAL:
        base = NEAR_LISTS_LOW
    scene.draw_list(m[(base + index) & WORD])
    scene.draw_levels(m[(m[FAR_SECTION] + PROJECTION_LISTS) & WORD])
    if signed(index) >= 0xE8:
        index -= 0xF0
    if signed(index) <= 0x3A:
        base = LAST_NEAR_LISTS_LOW if signed(m[CAMERA_LATERAL]) < LOW_LATERAL else LAST_NEAR_LISTS
        scene.draw_list(m[(base + index) & WORD])


def draw_sections_and_cars(scene, directory, code, stack_bytes):
    """801F-81CB: the deferred parts of the scene and the cars, in the order the game uses by the
    position along the lap (`954E`) and the lateral position (`9550`)."""
    m = scene.m
    far, near = sort_cars(m, listed_cars(m) if getattr(scene, 'replay', False) else visible_cars(m))
    along, lateral = m[CAMERA_ALONG], signed(m[CAMERA_LATERAL])

    def cars(name):
        condition = predicate(name)
        for group in (far, near):
            for entry in list(group):
                if condition(entry):
                    group.remove(entry)
                    sprite = car_sprite(m, directory, entry, mirrors=True)
                    if isinstance(sprite, MirrorSprite):
                        groups, colours, column, mirror, scales = sprite
                        g.draw_mirror_shape(scene.ega, code, stack_bytes, groups, colours,
                                            column & WORD, mirror, scales)
                    elif sprite:
                        groups, colours, column, row, mirror, scales = sprite
                        g.draw_far_shape(scene.ega, code, stack_bytes, groups, colours,
                                         column & WORD, mirror, scales, row & WORD)

    first, second, third, lists = (lambda: scene.run_slot(0), lambda: scene.run_slot(2),
                                   lambda: scene.run_slot(4), scene.run_deferred)
    if along >= 0x26AC:
        order = [lists, third, second, first, "81CB"]
    elif lateral >= LOW_LATERAL:
        if along < 0xB04:
            order = ["81D6", first, "81EE", third, lists, second, "81CB"]
        elif along < 0x254E:
            order = ["8202", first, "8223"] + ([third] if along < PIT_ALONG else []) + [lists, third, second, "81CB"]
        else:
            order = ["8255", first, lists, third, second, "81CB"]
    else:
        order = ["826E"]
        if along < 0xB04:
            order += [second, third, lists, "82A0", first, "81CB"]
        elif along < 0x254E:
            order += ["82AF", second]
            if lateral < 0xE6:
                order += ([third] if along < PIT_ALONG else []) + [lists, third, first, "81CB"]
            else:
                order += [first, "81CB"] + ([third] if along < PIT_ALONG else []) + [lists, third]
        else:
            order += [second, lists, third, "82C7", first, "81CB"]
    for step in order:
        if isinstance(step, str):
            cars(step)
        else:
            step()
    for entries in (far, near):                  # whatever is left (the game draws it at the next frame)
        entries.clear()


def draw_far_cars(scene, far_directory, code, stack_bytes):
    """8391: the objects and the cars when the camera is high (above C8h): the slot 0, the deferred lists, the slot 2, the cars of the list at A31E in
    their order with the far set of sprites (`far_sprite`, 8553), the slot 4."""
    m = scene.m
    scene.run_slot(0)
    scene.run_deferred()
    scene.run_slot(2)
    for entry in listed_cars(m):
        sprite = far_sprite(m, far_directory, entry)
        if sprite:
            groups, colours, column, row, mirror, scales = sprite
            g.draw_far_shape(scene.ega, code, stack_bytes, groups, colours, column & WORD, mirror, scales, row & WORD)
    scene.run_slot(4)


def draw_sky(scene, code, pitch, roll):
    """0D87-0DC4: while the camera looks about level (pitch within 780h, roll within 6C0h) the sky is the disc of the driver (entry 37h, in 64ths of the
    angles); beyond that it is the two backdrop objects."""
    pitch, roll = signed(pitch & WORD), signed(roll & WORD)
    if -0x6C0 <= roll <= 0x6C0 and -0x780 <= pitch <= 0x780:
        g.sky_disc(scene.ega, scene.m, code, (pitch + 0x1F) >> 6, (roll + 0x1F) >> 6)
        return
    for backdrop in BACKDROPS:
        scene.draw_object(backdrop)


def draw_cockpit(scene, directory, code, stack_bytes):
    """The scene of the cockpit view from the state of the car: the camera, the backdrop, the lists, the
    cars. The dashboard and the bonnet are drawn by the caller (they are not part of the scene)."""
    m = scene.m
    camera_record(m)
    m[DRAW_MODE], m.data[DRAW_FLAGS] = 2, 0                            # the levels of detail (the session, 9560h, is the game's own)
    m.data[SCENE_FLAGS] |= 1                                         # the cockpit: the mirrors are drawn
    m[CAMERA_ALONG], m[CAMERA_LATERAL], m[CAMERA_REFERENCE] = m[ALONG_LAP], m[LATERAL], m[ROAD_DIRECTION]
    scene.cache.clear()
    scene.slots.clear()
    scene.deferred.clear()
    set_camera(m, m[CAMERA_X], m[CAMERA_Y], (m[CAMERA_HEIGHT] + m[EYE_RAISE]) & WORD, m[CAMERA_HEADING],
               (m[CAMERA_PITCH] - m[EYE_TILT]) & WORD, m[CAMERA_ROLL])
    draw_sky(scene, code, m[CAMERA_PITCH] - m[EYE_TILT], m[CAMERA_ROLL])
    draw_in_car(scene)
    g.clear_mirrors(scene.ega)
    draw_sections_and_cars(scene, directory, code, stack_bytes)
    g.show_mirrors(scene.ega)
    scene.draw_effects()
