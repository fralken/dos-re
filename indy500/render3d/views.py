"""The views of the scene: how the original chooses the lists to draw (the levels of detail, the sections of the track, the sky) for the cockpit and for a camera that is high or looks the other way."""
from indy500.drivers import gfx as g
from indy500.render3d.camera import camera_record, set_camera
from indy500.render3d.car_sprites import MirrorSprite, PIT_ALONG, car_sprite, far_sprite, listed_cars, predicate, sort_cars, visible_cars
from indy500.render3d.common import LEVEL, signed


# --- the cockpit view (the code of 0DD4-0E83) ---------------------------------------------------------------
LEVELS_BASE, PROJECTION_LISTS = 0x480E, 0x4840


SECTION_LENGTH, LOD_LENGTH = 0x14A, 0x7BC


def level_of_detail(m, si):
    """FFF: the two levels from the tables at 0814h and 0878h, by the mode `9568` and the index."""
    mode = m[0x9568]
    if mode == 2:
        m[0x956C] = m[0x956E] = 0x28
    else:
        m[0x956C] = m[(2 * mode + 4 * si + 0x814) & 0xFFFF]
        m[0x956E] = m[(2 * mode + 4 * si + 0x878) & 0xFFFF]


HIGH_CAMERA, ALONG_TABLES, OTHER_WAY_TABLES = 0xC8, (0x44D2, 0x4504), (0x4174, 0x41A6)


def draw_backward(scene, tables=OTHER_WAY_TABLES):
    """The scene when the car does not look along the track or the camera is high (the code of 0E86-0F4E): the same far lists and section, but
    with other lists (the tables `tables` = [955C] and [955E]: 4174h and 41A6h for the other way, 44D2h and 4504h for a camera above C8h) and
    the lines of 6035h."""
    m = scene.m
    m[0x955C], m[0x955E] = tables
    m.data[0x957C] = 0xFF
    section = m[0x954E] // SECTION_LENGTH
    m[0x9558] = section
    far = m[0x954E] // LOD_LENGTH
    if signed(far) <= 4 and signed(m[0x9550]) < 0x12C:
        far = (far - 5) & 0xFFFF
    far_index = (far << 1) & 0xFFFF
    m[0x955A] = far_index
    level_of_detail(m, far_index)
    first = m[(far_index + LEVELS_BASE) & 0xFFFF]
    m[LEVEL] = m[0x956C]
    scene.draw_first_level(first)
    m[LEVEL] = m[0x956E]
    scene.draw_levels(m[(far_index + 0x47AA) & 0xFFFF])
    m[LEVEL] = m[0x956C]
    scene.draw_levels_absolute(first)
    index = (section << 1) & 0xFFFF
    scene.polylines(index * 2 + 0x6035, 11)
    scene.draw_list(m[(m[0x955C] + far_index) & 0xFFFF])
    m[LEVEL] = m[0x956E]
    scene.draw_levels(m[(far_index + 0x47DC) & 0xFFFF])
    m[LEVEL] = m[0x956C]
    scene.draw_levels(m[(far_index + PROJECTION_LISTS) & 0xFFFF])
    scene.draw_list(m[(m[0x955E] + far_index) & 0xFFFF])


def draw_in_car(scene):
    """The scene of the in-car view: the far lists by level, the lines, the section and the near lists."""
    m = scene.m
    m.data[0x957C] = 0
    if signed(m[0x9546]) > HIGH_CAMERA:
        return draw_backward(scene, ALONG_TABLES)
    if (m[0x9548] - m[0x9552] + 0x2000) & 0xFFFF >= 0x4000:
        return draw_backward(scene)
    section = m[0x954E] // SECTION_LENGTH
    m[0x9558] = section
    far = m[0x954E] // LOD_LENGTH
    if signed(far) <= 4 and signed(m[0x9550]) < 0x12C:
        far = (far - 5) & 0xFFFF
    far_index = (far << 1) & 0xFFFF
    m[0x955A] = far_index
    level_of_detail(m, far_index)
    m[LEVEL] = m[0x956C]
    scene.draw_levels(m[(far_index + LEVELS_BASE) & 0xFFFF])
    index = (section << 1) & 0xFFFF
    scene.polylines(index * 2 + 0x604D, 5)
    base = 0x3ACE
    if signed(index) < 0x3C and signed(m[0x9550]) < 0x12C:
        base = 0x3A92
    scene.draw_list(m[(base + index) & 0xFFFF])
    scene.draw_levels(m[(m[0x955A] + PROJECTION_LISTS) & 0xFFFF])
    if signed(index) >= 0xE8:
        index -= 0xF0
    if signed(index) <= 0x3A:
        base = 0x3BC6 if signed(m[0x9550]) < 0x12C else 0x3C0A
        scene.draw_list(m[(base + index) & 0xFFFF])


def draw_sections_and_cars(scene, directory, code, stack_bytes):
    """801F-81CB: the deferred parts of the scene and the cars, in the order the game uses by the
    position along the lap (`954E`) and the lateral position (`9550`)."""
    m = scene.m
    far, near = sort_cars(m, listed_cars(m) if getattr(scene, 'replay', False) else visible_cars(m))
    along, lateral = m[0x954E], signed(m[0x9550])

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
                                            column & 0xFFFF, mirror, scales)
                    elif sprite:
                        groups, colours, column, row, mirror, scales = sprite
                        g.draw_far_shape(scene.ega, code, stack_bytes, groups, colours,
                                         column & 0xFFFF, mirror, scales, row & 0xFFFF)

    first, second, third, lists = (lambda: scene.run_slot(0), lambda: scene.run_slot(2),
                                   lambda: scene.run_slot(4), scene.run_deferred)
    if along >= 0x26AC:
        order = [lists, third, second, first, "81CB"]
    elif lateral >= 0x12C:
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
            g.draw_far_shape(scene.ega, code, stack_bytes, groups, colours, column & 0xFFFF, mirror, scales, row & 0xFFFF)
    scene.run_slot(4)


def draw_sky(scene, code, pitch, roll):
    """0D87-0DC4: while the camera looks about level (pitch within 780h, roll within 6C0h) the sky is the disc of the driver (entry 37h, in 64ths of the
    angles); beyond that it is the two backdrop objects."""
    pitch, roll = signed(pitch & 0xFFFF), signed(roll & 0xFFFF)
    if -0x6C0 <= roll <= 0x6C0 and -0x780 <= pitch <= 0x780:
        g.sky_disc(scene.ega, scene.m, code, (pitch + 0x1F) >> 6, (roll + 0x1F) >> 6)
        return
    for backdrop in (0x6011, 0x5FED):
        scene.draw_object(backdrop)


def draw_cockpit(scene, directory, code, stack_bytes):
    """The scene of the cockpit view from the state of the car: the camera, the backdrop, the lists, the
    cars. The dashboard and the bonnet are drawn by the caller (they are not part of the scene)."""
    m = scene.m
    camera_record(m)
    m[0x9568], m.data[0x957C] = 2, 0                            # the levels of detail (the session, 9560h, is the game's own)
    m.data[0x957B] |= 1                                         # the cockpit: the mirrors are drawn
    m[0x954E], m[0x9550], m[0x9552] = m[0x9592], m[0x9594], m[0x9596]
    scene.cache.clear()
    scene.slots.clear()
    scene.deferred.clear()
    set_camera(m, m[0x9542], m[0x9544], (m[0x9546] + m[0x9570]) & 0xFFFF, m[0x9548],
               (m[0x954A] - m[0x9574]) & 0xFFFF, m[0x954C])
    draw_sky(scene, code, m[0x954A] - m[0x9574], m[0x954C])
    draw_in_car(scene)
    g.clear_mirrors(scene.ega)
    draw_sections_and_cars(scene, directory, code, stack_bytes)
    g.show_mirrors(scene.ega)
    scene.draw_effects()
