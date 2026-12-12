"""The scene of the Instant Replay: the camera of the replay and the cars of its list (the part of 9F9C that sets up the camera, then the drawing of the scene)."""
from indy500.render3d.camera import set_camera
from indy500.render3d.common import signed
from indy500.render3d.views import HIGH_CAMERA, draw_far_cars, draw_in_car, draw_sections_and_cars, draw_sky
from indy500.replay import cars as replay_cars
CAMERA, FRAME_COUNT, CAMERA_BLOCK = 0x2E78, 0x9584, 0x9540                       # the camera record of the replay; the game's frame count and camera block
DRAW_MODE, DRAW_FLAGS, SCENE_FLAGS = 0x9568, 0x957C, 0x957B                      # state of the scene (read in 9F9C; the meaning is not studied)
CAMERA_X, CAMERA_Y, CAMERA_HEIGHT, CAMERA_HEADING, CAMERA_PITCH, CAMERA_ROLL = 0x9542, 0x9544, 0x9546, 0x9548, 0x954A, 0x954C


def draw_replay(scene, directory, code, stack_bytes, prepared=False, far_directory=None):
    """The scene of the Instant Replay: the camera of the replay (copied from 2E78 to 9540 as 9F9C does) and the cars of its list. The bonnet and the
    dashboard of the view from the car are the caller's."""
    m = scene.m
    scene.replay = True
    if not prepared:                                            # (a state taken after 9F9C has them)
        m[CAMERA], m[FRAME_COUNT] = m[FRAME_COUNT], 0                      # 9F9C: the camera record to the camera block, then AFBF
        for k in range(10):
            m[CAMERA_BLOCK + 2 * k] = m[CAMERA + 2 * k]
        replay_cars.visible(m)
    m[DRAW_MODE], m.data[DRAW_FLAGS] = 2, 0
    m.data[SCENE_FLAGS] &= ~1
    scene.cache.clear()
    scene.slots.clear()
    scene.deferred.clear()
    set_camera(m, m[CAMERA_X], m[CAMERA_Y], m[CAMERA_HEIGHT], m[CAMERA_HEADING], m[CAMERA_PITCH], m[CAMERA_ROLL])
    draw_sky(scene, code, m[CAMERA_PITCH], m[CAMERA_ROLL])
    draw_in_car(scene)
    if signed(m[CAMERA_HEIGHT]) > HIGH_CAMERA:                          # 0F94: a high camera draws the cars with the far set
        draw_far_cars(scene, far_directory, code, stack_bytes)
    else:
        draw_sections_and_cars(scene, directory, code, stack_bytes)
    scene.draw_effects()
