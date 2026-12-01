from pathlib import Path

from talon import Module, screen

from .screen_scanner import ImageFinder, to_gray, top_left

mod = Module()

# ---- Edit these, then save the file ----
IMAGE_NAME = "map_activate.png"
X, Y = 1230, 690
PADDING = 10
THRESHOLD = 0.85
# ----------------------------------------

IMAGE_PATH = Path(__file__).parent / "images" / IMAGE_NAME
OUTPUT_DIR = Path(__file__).parent / "debug"

@mod.action_class
class Actions:
    def debug_scan():
        """Print the best match score and save what was searched and matched"""
        finder = ImageFinder(IMAGE_PATH, threshold=THRESHOLD)
        region = top_left(
            X - PADDING,
            Y - PADDING,
            finder.width + 2 * PADDING,
            finder.height + 2 * PADDING,
        )
        capture = screen.capture(region.x, region.y, region.width, region.height)

        OUTPUT_DIR.mkdir(exist_ok=True)
        search_path = OUTPUT_DIR / "search_area.png"
        capture.save(str(search_path))

        haystack = to_gray(capture)
        print(f"template: {finder.width}x{finder.height}, search capture: {haystack.shape[1]}x{haystack.shape[0]}")
        print(f"saved search area: {search_path}")

        # locate() returns the best position even if it's below the threshold
        match = finder.locate(haystack)
        result = "PASS" if match.score >= THRESHOLD else "FAIL"
        print(f"{result}: score {match.score:.3f} (threshold {THRESHOLD}) at offset ({match.x}, {match.y})")

        found_x = X - PADDING + match.x
        found_y = Y - PADDING + match.y
        print(f"best match position: x={found_x}, y={found_y}")

        # Second capture of just the best-matching rectangle
        found = screen.capture(region.x + match.x, region.y + match.y, finder.width, finder.height)
        found_path = OUTPUT_DIR / "best_match.png"
        found.save(str(found_path))
        print(f"saved best match: {found_path}")
