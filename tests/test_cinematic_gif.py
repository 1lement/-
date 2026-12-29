"""Visual regression for the BUNKER cinematic Discord GIF renderer."""
import io

from PIL import Image, ImageChops

from core.host import package


def run():
    package("cinematic12")
    from importlib import import_module

    art = import_module("clan_cinematic12.cogs.art")
    motion = import_module("clan_cinematic12.cogs.industrial_motion")

    plain = motion.frames("chart", winter=False)
    winter = motion.frames("chart", winter=True)
    assert len(plain) == len(winter) == motion.FRAMES
    assert ImageChops.difference(plain[0], plain[1]).getbbox()
    assert ImageChops.difference(plain[0], winter[0]).getbbox()

    payload = art.render(
        4,
        "КОМАНДНЫЙ ЦЕНТР",
        ["В составе  26", "Открытых сборов  2"],
        winter=True,
    )
    image = Image.open(io.BytesIO(payload))
    assert image.format == "GIF"
    assert image.size == (960, 400)
    assert image.n_frames == motion.FRAMES
    assert len(payload) > 20_000
    print("OK · cinematic BUNKER GIF, winter layer, 24 frames")


if __name__ == "__main__":
    run()
