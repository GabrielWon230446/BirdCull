"""Make the macOS app icon (birdcull/gui/birdcull.icns) from the 1024 px master of the Windows icon.

macOS draws app icons on Apple's grid: the rounded square is 824 px of the 1024 px canvas, centred, with
a soft shadow below it; a full-bleed square looks a size too big in the Dock next to other apps. The
master is already a rounded square (corner radius 21 %, close to Apple's 22.4 %), so it is scaled to 824 px
and given the shadow.

  python tools/make_icns.py <1024 px master PNG> [out.icns]
"""
import sys
from pathlib import Path

from PIL import Image, ImageFilter

CANVAS, BODY = 1024, 824


def mac_icon(master: Image.Image) -> Image.Image:
    master = master.convert("RGBA").resize((BODY, BODY), Image.LANCZOS)
    off = (CANVAS - BODY) // 2
    shadow = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    alpha = master.getchannel("A").point(lambda a: a * 0.30)
    shadow.paste((0, 0, 0, 255), (off, off + 12), alpha)  # 12 px lower, blurred: light from above
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    out = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    out.alpha_composite(shadow)
    out.alpha_composite(master, (off, off))
    return out


def main():
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / "birdcull" / "gui" / "birdcull.icns"
    icon = mac_icon(Image.open(src))
    # every size macOS asks for, each resized from the 1024 px picture (Pillow writes the ICNS entries)
    sizes = [icon.resize((s, s), Image.LANCZOS) for s in (16, 32, 64, 128, 256, 512)]
    icon.save(dst, format="ICNS", append_images=sizes)
    icon.save(dst.with_suffix(".mac.png"))
    print(dst, dst.stat().st_size)


if __name__ == "__main__":
    main()
