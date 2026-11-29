
from functools import wraps


class PedalTracker:
    def __init__(self):
        self.held_pedals = set()

    def track(self, func):
        """Decorator that tracks pedal down/up actions by function name."""

        name = func.__name__
        prefix = "footpedal_"

        if not name.startswith(prefix):
            raise ValueError(f"Unexpected pedal action name: {name}")

        if name.endswith("_down"):
            pedal_id = name[len(prefix):-len("_down")]
            is_down = True
        elif name.endswith("_up"):
            pedal_id = name[len(prefix):-len("_up")]
            is_down = False
        else:
            raise ValueError(f"Invalid pedal action name: {name}")

        @wraps(func)
        def wrapper(*args, **kwargs):
            if is_down:
                if pedal_id in self.held_pedals:
                    return None

                self.held_pedals.add(pedal_id)

                try:
                    return func(*args, **kwargs)
                except Exception:
                    self.held_pedals.discard(pedal_id)
                    raise

            try:
                return func(*args, **kwargs)
            finally:
                self.held_pedals.discard(pedal_id)

        return wrapper
