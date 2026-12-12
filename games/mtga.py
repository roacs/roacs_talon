import time

from talon import Module, Context, actions, cron, ui

mod = Module()

ctx = Context()
ctx.matches = r"""
app: MTGA.exe
"""
ctx.tags = ["user.game"]

# -----------------------------------------------------------------------------
# Pedal mouse glide: move horizontally inside a corridor while a pedal is held
# -----------------------------------------------------------------------------

# Corridor edges as fractions of screen height, measured from the top
CORRIDOR_TOP = 1340 / 1440
CORRIDOR_BOTTOM = 1440 / 1440
# Screen widths per second (0.25 = 4 seconds to cross the whole screen)
GLIDE_SPEED = 0.25

LEFT = -1
RIGHT = 1

held_directions = set()
glide_job = None
glide_x = 0.0
last_time = 0.0


def glide_step():
    global glide_x, last_time
    now = time.perf_counter()
    elapsed, last_time = now - last_time, now

    screen = ui.main_screen().rect
    top = screen.y + screen.height * CORRIDOR_TOP
    bottom = screen.y + screen.height * CORRIDOR_BOTTOM

    # Keep the current height if already in the corridor, else go to the middle
    y = actions.mouse_y()
    if not top <= y <= bottom:
        y = (top + bottom) / 2

    # Holding both pedals sums to zero, so the mouse stops moving sideways
    glide_x += sum(held_directions) * GLIDE_SPEED * screen.width * elapsed
    glide_x = max(screen.x, min(glide_x, screen.x + screen.width - 1))

    actions.mouse_move(round(glide_x), round(y))


def glide_start(direction: int):
    global glide_job, glide_x, last_time
    held_directions.add(direction)
    if glide_job is None:
        glide_x = actions.mouse_x()
        last_time = time.perf_counter()
        glide_step()  # jump into the corridor immediately
        glide_job = cron.interval("16ms", glide_step)


def glide_stop(direction: int):
    global glide_job
    held_directions.discard(direction)
    if not held_directions and glide_job is not None:
        cron.cancel(glide_job)
        glide_job = None


def glide_stop_all(_=None):
    glide_stop(LEFT)
    glide_stop(RIGHT)


# A pedal released after leaving MTGA never reaches the handlers below
ui.register("app_deactivate", glide_stop_all)

# -----------------------------------------------------------------------------
# MTGA overrides
# -----------------------------------------------------------------------------

@ctx.action_class("user")
class Actions:
    def talon_noise_pop():
        """Talon pop noise"""
        actions.mouse_click(0)

    def talon_noise_hiss(active: bool):
        """Talon hiss noise"""
        pass

    def parrot_noise_cluck():
        """Parrot cluck"""
        pass

    def parrot_noise_hiss():
        """Parrot hiss"""
        pass

    def parrot_noise_horse_click():
        """Parrot horse_click"""
        pass

    def parrot_noise_lateral_click():
        """Parrot lateral_click"""
        pass

    def parrot_noise_whistle():
        """Parrot whistle"""
        pass

    def footpedal_ikkegol_dual_left_down():
        """pedal down"""
        actions.tracking.control_toggle(True)

    def footpedal_ikkegol_dual_left_up():
        """pedal up"""
        actions.tracking.control_toggle(False)

    def footpedal_ikkegol_dual_right_down():
        """pedal down"""
        pass

    def footpedal_ikkegol_dual_right_up():
        """pedal up"""
        pass

    def footpedal_ikkegol_single_down():
        """pedal down"""
        pass

    def footpedal_ikkegol_single_up():
        """pedal up"""
        pass

    def footpedal_olympus_left_down():
        """pedal down"""
        glide_start(LEFT)

    def footpedal_olympus_left_up():
        """pedal up"""
        glide_stop(LEFT)

    def footpedal_olympus_center_down():
        """pedal down"""
        actions.tracking.control_toggle(True)

    def footpedal_olympus_center_up():
        """pedal up"""
        actions.tracking.control_toggle(False)

    def footpedal_olympus_right_down():
        """pedal down"""
        glide_start(RIGHT)

    def footpedal_olympus_right_up():
        """pedal up"""
        glide_stop(RIGHT)

    def footpedal_olympus_top_down():
        """pedal down"""
        pass

    def footpedal_olympus_top_up():
        """pedal up"""
        pass
