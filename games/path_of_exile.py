from talon import Module, Context, actions, cron, ui
from enum import Enum, auto
from itertools import cycle
from pathlib import Path
import random

from ..plugin.gamepad.gamepad_types import Button, Trigger
from ..plugin.screen.screen_scanner import ImageFinder, top_left
from .character_regexes import get_regex

mod = Module()

ctx = Context()
ctx.matches = r"""
app: PathOfExileSteam.exe
"""
ctx.tags = ["user.game", "user.voice_buttons"]

# -----------------------------------------------------------------------------
# Action mode -- so actions can have different behavior sets
# -----------------------------------------------------------------------------

class ActionMode(Enum):
    COMBAT = auto()
    INVENTORY = auto()

action_mode = ActionMode.COMBAT

def set_action_mode(mode: ActionMode):
    global action_mode
    if mode != action_mode:
        action_mode = mode
        print(f"Path of Exile action mode: {mode.name}")

# -----------------------------------------------------------------------------
# Screen Scanning to set action modes
# -----------------------------------------------------------------------------

IMAGE_DIR = Path(__file__).parent / "images"

class InventoryDetector:
    """One image and the screen position where it's expected."""

    def __init__(self, image_name: str, x: int, y: int, threshold: float = 0.85, padding: int = 10):
        # x/y: the image's top-left corner, from the main screen's top-left corner
        self.name = image_name
        self.finder = ImageFinder(IMAGE_DIR / image_name, threshold=threshold)
        self.rect = (x - padding, y - padding, self.finder.width + 2 * padding, self.finder.height + 2 * padding)
        self._last_error = None

    def is_visible(self) -> bool:
        try:
            match = self.finder.find_on_screen(top_left(*self.rect))
        except Exception as e:
            # Log each distinct error once instead of twice a second.
            if repr(e) != self._last_error:
                self._last_error = repr(e)
                print(f"inventory watcher [{self.name}]: {e!r}")
            return False
        self._last_error = None
        return match is not None

INVENTORY_DETECTORS = [
    InventoryDetector("inventory_bottom_line.png", 265, 1260),
    InventoryDetector("inventory_bottom_line.png", 645, 1260),
    InventoryDetector("atlas_filter.png", 1040, 5),
]

def is_inventory_visible() -> bool:
    return any(detector.is_visible() for detector in INVENTORY_DETECTORS)

scan_job = None

def scan():
    set_action_mode(ActionMode.INVENTORY if is_inventory_visible() else ActionMode.COMBAT)

def activate():
    global scan_job
    if scan_job is None:
        scan_job = cron.interval("500ms", scan)

def deactivate():
    global scan_job
    if scan_job is not None:
        cron.cancel(scan_job)
        scan_job = None
    release_all_pedals()

def on_app_activate(app):
    if Path(app.exe).name.lower() == "pathofexilesteam.exe":
        activate()
    else:
        deactivate()

ui.register("app_activate", on_app_activate)

# -----------------------------------------------------------------------------
# Pedal behaviors: each one presses, then returns the function that releases it
# -----------------------------------------------------------------------------

DELAY_TIME_MIN = 80
DELAY_TIME_MAX = 100

def hold_button(button):
    def press():
        actions.user.controller_button_down(button)
        return lambda: actions.user.controller_button_up(button)
    return press

def hold_key(key):
    def press():
        actions.key(f"{key}:down")
        return lambda: actions.key(f"{key}:up")
    return press

def cycle_buttons(*buttons):
    def press():
        sequence = cycle(buttons)

        def step():
            actions.user.controller_button_press(next(sequence))

        step()
        delay = random.randint(DELAY_TIME_MIN, DELAY_TIME_MAX)
        job = cron.interval(f"{delay}ms", step)
        return lambda: cron.cancel(job)
    return press

def hold_eyestick():
    actions.user.eyestick_start()
    return lambda: actions.user.eyestick_stop()

# Pedals that do the same thing in every mode
COMMON_PEDALS = {
    "ikkegol_dual_left": hold_button(Button.X),
    "ikkegol_dual_right": hold_button(Button.X),
    "ikkegol_single": hold_eyestick,
}

MODE_PEDALS = {
    ActionMode.COMBAT: {
        "olympus_left": hold_button(Button.BACK),
        "olympus_center": hold_button(Button.X),
        "olympus_right": hold_button(Button.RB),
    },
    ActionMode.INVENTORY: {
        "olympus_left": cycle_buttons(Button.X, Button.DPAD_LEFT),
        "olympus_center": hold_key("alt"),
        "olympus_right": cycle_buttons(Button.X, Button.DPAD_RIGHT),
    },
}

# pedal id -> release function, decided at the moment the pedal went down
held_pedals = {}

def pedal_down(pedal_id: str):
    if pedal_id in held_pedals:
        return
    press = COMMON_PEDALS.get(pedal_id) or MODE_PEDALS[action_mode][pedal_id]
    held_pedals[pedal_id] = press()

def pedal_up(pedal_id: str):
    release = held_pedals.pop(pedal_id, None)
    if release:
        release()

def release_all_pedals():
    for pedal_id in list(held_pedals):
        pedal_up(pedal_id)

# -----------------------------------------------------------------------------
# Game specific actions
# -----------------------------------------------------------------------------

@mod.action_class
class Actions:
    def insert_regex_name(name: str):
        """Insert a regex name"""
        actions.user.controller_button_press([Button.L3, Button.DPAD_LEFT])
        actions.sleep("50ms")
        actions.clip.set_text(get_regex(name))
        actions.edit.paste()

    def clear_filter():
        """Send vendor clear"""
        actions.user.controller_button_press([Button.L3, Button.DPAD_RIGHT])

    def special_menu_y():
        """Controller special menu"""
        actions.user.controller_button_press([Trigger.LEFT, Trigger.RIGHT, Button.Y])

    def special_menu_a():
        """Controller special menu"""
        actions.user.controller_button_press([Trigger.LEFT, Trigger.RIGHT, Button.A])

# -----------------------------------------------------------------------------
# Path of Exile overrides
# -----------------------------------------------------------------------------

@ctx.action_class("user")
class Actions:
    def talon_noise_pop():
        """Talon pop noise"""
        actions.user.controller_button_press(Button.Y)

    def talon_noise_hiss(active: bool):
        """Talon hiss noise"""
        print(f"poe hiss {active}")

    def parrot_noise_cluck():
        """Parrot cluck"""
        pass

    def parrot_noise_hiss():
        """Parrot hiss"""
        pass

    def parrot_noise_horse_click():
        """Parrot horse_click"""
        actions.user.controller_button_press(Button.Y)

    def parrot_noise_lateral_click():
        """Parrot lateral_click"""
        actions.user.controller_button_press(Button.Y)

    def parrot_noise_whistle():
        """Parrot whistle"""
        actions.user.controller_button_press(Button.A)

    def footpedal_ikkegol_dual_left_down():
        """pedal down"""
        pedal_down("ikkegol_dual_left")

    def footpedal_ikkegol_dual_left_up():
        """pedal up"""
        pedal_up("ikkegol_dual_left")

    def footpedal_ikkegol_dual_right_down():
        """pedal down"""
        pedal_down("ikkegol_dual_right")

    def footpedal_ikkegol_dual_right_up():
        """pedal up"""
        pedal_up("ikkegol_dual_right")

    def footpedal_ikkegol_single_down():
        """pedal down"""
        pedal_down("ikkegol_single")

    def footpedal_ikkegol_single_up():
        """pedal up"""
        pedal_up("ikkegol_single")

    def footpedal_olympus_left_down():
        """pedal down"""
        pedal_down("olympus_left")

    def footpedal_olympus_left_up():
        """pedal up"""
        pedal_up("olympus_left")

    def footpedal_olympus_center_down():
        """pedal down"""
        pedal_down("olympus_center")

    def footpedal_olympus_center_up():
        """pedal up"""
        pedal_up("olympus_center")

    def footpedal_olympus_right_down():
        """pedal down"""
        pedal_down("olympus_right")

    def footpedal_olympus_right_up():
        """pedal up"""
        pedal_up("olympus_right")

    def footpedal_olympus_top_down():
        """pedal down"""
        pass

    def footpedal_olympus_top_up():
        """pedal up"""
        pass
