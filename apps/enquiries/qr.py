"""The QR code that opens the QR page (/[lang]/connect), with the logo in the middle.

Downloaded from Admin → Inbox → QR code. Error correction is at its highest level (H: up
to 30% of the code can be missing and it still scans), which is what lets the logo cover
the centre. The logo stays well under that: LOGO_SHARE of the width, about 6% of the area.

Each print run can carry its own `src` (qr-card, qr-booth…): it is stored with every
number left from it, so Admin → QR leads shows which print brought each visitor."""

import base64
import io
import re
from functools import cache
from pathlib import Path

import segno
from django.conf import settings
from PIL import Image, ImageDraw

INK = "#1b3358"  # dark brand blue: strong contrast, still on brand
LOGO = Path(__file__).parent / "static" / "enquiries" / "qr-logo.png"
LOGO_SHARE = 0.24  # logo width / code width, quiet zone excluded
BORDER = 4  # modules of white around the code: the minimum a scanner needs


def clean_source(value: str) -> str:
    return re.sub(r"[^\w.\-]", "", value or "")[:60] or "qr"


def page_url(lang: str, source: str) -> str:
    """The link the code holds: the site's own address, so it never passes a redirect
    it does not need (set FRONTEND_URL to the form the live site answers on)."""
    lang = lang if lang in dict(settings.LANGUAGES) else "ar"
    return f"{settings.FRONTEND_URL.rstrip('/')}/{lang}/connect?src={clean_source(source)}"


def _code(url: str):
    return segno.make(url, error="h", micro=False)


@cache
def _logo() -> Image.Image:
    return Image.open(LOGO).convert("RGBA")


def png(url: str, *, scale: int = 40) -> bytes:
    """`scale` pixels per module: 40 is ~2000 px (print), 12 is ~600 px (WhatsApp)."""
    out = io.BytesIO()
    _code(url).save(out, kind="png", scale=scale, border=BORDER, dark=INK, light="#ffffff")
    img = Image.open(io.BytesIO(out.getvalue())).convert("RGBA")

    inner = img.width - 2 * BORDER * scale
    side = round(inner * LOGO_SHARE)
    pad = max(scale, side // 10)  # white ring so the logo never touches a module
    plate = side + 2 * pad
    x0 = (img.width - plate) // 2
    ImageDraw.Draw(img).rounded_rectangle((x0, x0, x0 + plate - 1, x0 + plate - 1), radius=plate // 5, fill="#ffffff")
    logo = _logo().resize((side, side), Image.LANCZOS)
    img.alpha_composite(logo, (x0 + pad, x0 + pad))

    result = io.BytesIO()
    img.convert("RGB").save(result, "PNG", optimize=True)
    return result.getvalue()


def svg(url: str) -> str:
    """Vector code for printers and designers; the logo rides along as an embedded PNG."""
    code = _code(url)
    out = io.BytesIO()
    code.save(
        out, kind="svg", scale=1, border=BORDER, dark=INK, light="#ffffff", xmldecl=False, svgclass=None, lineclass=None
    )
    doc = out.getvalue().decode()

    size = code.symbol_size(scale=1, border=BORDER)[0]
    inner = size - 2 * BORDER
    side = inner * LOGO_SHARE
    pad = max(1, side / 10)
    plate = side + 2 * pad
    x0 = (size - plate) / 2
    logo = io.BytesIO()
    _logo().resize((256, 256), Image.LANCZOS).save(logo, "PNG", optimize=True)
    data = base64.b64encode(logo.getvalue()).decode()
    overlay = (
        f'<rect x="{x0:.3f}" y="{x0:.3f}" width="{plate:.3f}" height="{plate:.3f}" rx="{plate / 5:.3f}" fill="#ffffff"/>'
        f'<image x="{x0 + pad:.3f}" y="{x0 + pad:.3f}" width="{side:.3f}" height="{side:.3f}" '
        f'href="data:image/png;base64,{data}"/>'
    )
    # A unit-scale SVG is tiny when opened as-is; give it a print-friendly default size.
    doc = re.sub(
        r'width="\d+" height="\d+"',
        f'width="{size * 10}" height="{size * 10}" viewBox="0 0 {size} {size}"',
        doc,
        count=1,
    )
    return doc.replace("</svg>", overlay + "</svg>")
