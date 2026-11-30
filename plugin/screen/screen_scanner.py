"""
Reusable "is this image on this part of the screen?" logic.

    finder = ImageFinder(Path(__file__).parent / "images" / "thing.png")
    match = finder.find_on_screen(bottom_center(0.30, 0.15))
    if match: ...

Matching is masked, zero-mean normalized cross-correlation (NumPy only):

  * Only the template's bright pixels, plus a thin rim around them, are compared.
    Most of the see-through background is ignored.
  * Overall brightness (black level) and contrast shifts don't change the score.
  * It is NOT scale invariant. The template must be cropped from a screenshot
    taken at the same resolution and UI scale you're scanning.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
from talon import screen
from skia import Image


@dataclass(frozen=True)
class Region:
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Match:
    score: float  # 1.0 is a perfect match
    x: int        # top-left corner, in pixels of the searched image
    y: int

def top_left(left: int, top: int, width: int, height: int) -> Region:
    """A region of the main screen, offset from its top-left corner."""
    rect = screen.main().rect
    return Region(x=rect.x + left, y=rect.y + top, width=width, height=height)


def bottom_center(width_fraction: float, height_fraction: float) -> Region:
    """A region of the main screen, centered horizontally against the bottom edge."""
    rect = screen.main().rect
    width = int(rect.width * width_fraction)
    height = int(rect.height * height_fraction)
    return Region(
        x=rect.x + (rect.width - width) // 2,
        y=rect.y + rect.height - height,
        width=width,
        height=height,
    )


def to_gray(image) -> np.ndarray:
    """Convert a Talon image to a 2D float array."""
    pixels = np.asarray(image)
    if pixels.ndim != 3:
        # Fallback if this Talon version's Image has no NumPy interface.
        data = image.read_pixels(0, 0, image.width, image.height)
        pixels = np.frombuffer(data, dtype=np.uint8).reshape(image.height, image.width, 4)
    c = pixels[..., :3].astype(np.float64)
    # Weighting channels 0 and 2 equally makes RGBA vs BGRA order irrelevant.
    return (c[..., 0] + 2 * c[..., 1] + c[..., 2]) / 4


def _fast_length(n: int) -> int:
    """Smallest size >= n with only 2, 3 and 5 as factors (fast for FFTs)."""
    while True:
        m = n
        for p in (2, 3, 5):
            while m % p == 0:
                m //= p
        if m == 1:
            return n
        n += 1


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    for _ in range(radius):
        p = np.pad(mask, 1)
        mask = np.logical_or.reduce(
            [p[dy:dy + mask.shape[0], dx:dx + mask.shape[1]] for dy in range(3) for dx in range(3)]
        )
    return mask


class ImageFinder:
    def __init__(
        self,
        template_path: Path,
        threshold: float = 0.85,
        foreground_level: int = 60,
        rim: int = 2,
        min_contrast: float = 0.4,
        track_margin: int = 4,
    ):
        """
        threshold         minimum score (0..1) that counts as present
        foreground_level  template pixels brighter than this (0..255) are foreground
        rim               pixels of surrounding background to compare, for edge shape
        min_contrast      reject matches fainter than this fraction of the template's
                          contrast (e.g. a ghost behind a dimmed menu)
        track_margin      after a hit, check this many pixels around it first
        """
        self.template_path = Path(template_path)
        if not self.template_path.is_file():
            raise FileNotFoundError(f"Template image not found: {self.template_path}")

        self.threshold = threshold
        self.min_contrast = min_contrast
        self.track_margin = track_margin

        template = to_gray(Image.load(str(self.template_path)))
        mask = _dilate(template > foreground_level, rim)
        if not mask.any():
            raise ValueError("Template has no pixels above foreground_level")

        self.height, self.width = template.shape
        self._mask = mask.astype(np.float64)
        self._count = self._mask.sum()
        mean = (template * self._mask).sum() / self._count
        self._zero_mean = (template - mean) * self._mask
        self._energy = (self._zero_mean ** 2).sum()
        if self._energy == 0:
            raise ValueError("Template has no contrast")

        self._fft_cache = {}
        self._last_hit = None  # (region, x, y)
        self.last_score = 0.0  # best score from the latest search, hit or miss

    def locate(self, haystack: np.ndarray) -> Optional[Match]:
        """Best placement of the template in a grayscale array, ignoring threshold."""
        rows, cols = haystack.shape
        if rows < self.height or cols < self.width:
            raise ValueError(
                f"Search area {cols}x{rows} is smaller than template {self.width}x{self.height}"
            )

        shape = (_fast_length(rows), _fast_length(cols))
        if shape not in self._fft_cache:
            self._fft_cache[shape] = (
                np.conj(np.fft.rfft2(self._zero_mean, shape)),
                np.conj(np.fft.rfft2(self._mask, shape)),
            )
        template_fft, mask_fft = self._fft_cache[shape]

        def correlate(image_fft, kernel_fft):
            full = np.fft.irfft2(image_fft * kernel_fft, shape)
            return full[: rows - self.height + 1, : cols - self.width + 1]

        image_fft = np.fft.rfft2(haystack, shape)
        numerator = correlate(image_fft, template_fft)
        sums = correlate(image_fft, mask_fft)
        square_sums = correlate(np.fft.rfft2(haystack ** 2, shape), mask_fft)

        # Sum of squared deviations of each window, within the mask.
        energy = np.maximum(square_sums - sums ** 2 / self._count, 0)
        usable = energy > self._energy * self.min_contrast ** 2
        scores = np.zeros_like(numerator)
        scores[usable] = numerator[usable] / np.sqrt(energy[usable] * self._energy)

        y, x = np.unravel_index(np.argmax(scores), scores.shape)
        return Match(score=float(scores[y, x]), x=int(x), y=int(y))

    def find_on_screen(self, region: Region) -> Optional[Match]:
        """Capture a region and return a Match if the template is there, else None."""
        capture = screen.capture(region.x, region.y, region.width, region.height)
        return self.find_in_gray(to_gray(capture), region)

    def find_in_gray(self, haystack: np.ndarray, key=None) -> Optional[Match]:
        # Fast path: HUD prompts rarely move, so look where it was last time.
        if self._last_hit is not None and self._last_hit[0] == key:
            _, last_x, last_y = self._last_hit
            left = max(last_x - self.track_margin, 0)
            top = max(last_y - self.track_margin, 0)
            window = haystack[
                top: last_y + self.height + self.track_margin,
                left: last_x + self.width + self.track_margin,
            ]
            if window.shape[0] >= self.height and window.shape[1] >= self.width:
                match = self.locate(window)
                if match.score >= self.threshold:
                    match = Match(match.score, match.x + left, match.y + top)
                    self._last_hit = (key, match.x, match.y)
                    self.last_score = match.score
                    return match

        match = self.locate(haystack)
        self.last_score = match.score
        if match.score < self.threshold:
            return None
        self._last_hit = (key, match.x, match.y)
        return match
