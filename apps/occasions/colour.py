"""One colour chosen in the admin → every accent shade the website needs, in both themes.

The site paints text, links and buttons with its accent, so a colour picked for its cheer
(a bright yellow, a pale pink) must still read. Each shade is moved towards black or white
until it reaches the contrast its job needs; the editor never has to think about it.
"""

import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

HEX = re.compile(r"#[0-9a-fA-F]{6}")

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
NIGHT = (16, 19, 23)  # the site's dark --surface

# Against white. High enough that the same shade also passes 4.5:1 as text on the site's
# off-white page and on its own pale tint, which are both a little darker than white.
LIGHT_ACCENT_CONTRAST = 5.2
DARK_TEXT_CONTRAST = 7.0

RGB = tuple[float, float, float]


def validate_colour(value: str) -> None:
    if not HEX.fullmatch(value):
        raise ValidationError(_("Enter a colour as # and six digits, e.g. #b3262e."), code="invalid_colour")


def _rgb(value: str) -> RGB:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _hex(rgb: RGB) -> str:
    return "#" + "".join(f"{round(part):02x}" for part in rgb)


def _mix(a: RGB, b: RGB, share: float) -> RGB:
    """`share` of `a`, the rest `b`."""
    return tuple(x * share + y * (1 - share) for x, y in zip(a, b, strict=True))


def _luminance(rgb: RGB) -> float:
    parts = [p / 255 for p in rgb]
    r, g, b = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    dark, light = sorted((_luminance(_rgb(a)), _luminance(_rgb(b))))
    return (light + 0.05) / (dark + 0.05)


def _until(rgb: RGB, towards: RGB, against: RGB, target: float) -> RGB:
    """Step `rgb` towards black or white until it stands out enough from `against`."""
    while contrast(_hex(rgb), _hex(against)) < target:
        rgb = _mix(rgb, towards, 0.95)
    return rgb


def palette(value: str) -> dict[str, dict[str, str]]:
    base = _rgb(value)
    accent = _until(base, BLACK, WHITE, LIGHT_ACCENT_CONTRAST)
    on_dark = _until(base, WHITE, NIGHT, DARK_TEXT_CONTRAST)
    hover = _mix(accent, BLACK, 0.8)
    return {
        "light": {
            "accent": _hex(accent),
            "accent_hover": _hex(hover),
            "fill": _hex(accent),
            "fill_hover": _hex(hover),
            "soft": _hex(_mix(accent, WHITE, 0.17)),
            "tint": _hex(_mix(accent, WHITE, 0.07)),
            "sage": _hex(_mix(accent, WHITE, 0.20)),
        },
        # Dark mode splits the accent: a light shade for text, the full one behind white labels.
        "dark": {
            "accent": _hex(on_dark),
            "accent_hover": _hex(_mix(on_dark, WHITE, 0.75)),
            "fill": _hex(accent),
            "fill_hover": _hex(hover),
            "soft": _hex(_mix(accent, NIGHT, 0.36)),
            "tint": _hex(_mix(accent, NIGHT, 0.16)),
            "sage": _hex(_mix(accent, NIGHT, 0.22)),
        },
    }
