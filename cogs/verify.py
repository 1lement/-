"""Visual assets are optional. Provide an actionable warning."""

from pathlib import Path


def missing():
    return [
        str(p)
        for p in [
            Path(__file__).resolve().parents[1] / "branding",
            Path(__file__).resolve().parents[1] / "assets/font.ttf",
            *[Path(__file__).resolve().parents[1] / f"assets/{i}.gif" for i in range(10)],
        ]
        if not p.exists()
    ]
