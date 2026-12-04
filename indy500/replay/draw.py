"""The scene of the Instant Replay: the camera of the replay and the cars of its list (the part of 9F9C that sets up the camera, then the drawing of the scene)."""
from indy500.render3d.camera import set_camera
from indy500.render3d.common import signed
from indy500.render3d.views import HIGH_CAMERA, draw_far_cars, draw_in_car, draw_sections_and_cars, draw_sky


def draw_replay(scene, directory, code, stack_bytes, prepared=False, far_directory=None):
    """The scene of the Instant Replay: the camera of the replay (copied from 2E78 to 9540 as 9F9C does) and the cars of its list. The bonnet and the
    dashboard of the view from the car are the caller's."""
    m = scene.m
    scene.replay = True
    if not prepared:                                            # (a state taken after 9F9C has them)
        m[0x2E78], m[0x9584] = m[0x9584], 0                      # 9F9C: the camera record to the camera block, then AFBF
        for k in range(10):
            m[0x9540 + 2 * k] = m[0x2E78 + 2 * k]
        from indy500.replay import cars as replay_cars
        replay_cars.visible(m)
    m[0x9568], m.data[0x957C] = 2, 0
    m.data[0x957B] &= ~1
    scene.cache.clear()
    scene.slots.clear()
    scene.deferred.clear()
    set_camera(m, m[0x9542], m[0x9544], m[0x9546], m[0x9548], m[0x954A], m[0x954C])
    draw_sky(scene, code, m[0x954A], m[0x954C])
    draw_in_car(scene)
    if signed(m[0x9546]) > HIGH_CAMERA:                          # 0F94: a high camera draws the cars with the far set
        draw_far_cars(scene, far_directory, code, stack_bytes)
    else:
        draw_sections_and_cars(scene, directory, code, stack_bytes)
    scene.draw_effects()
