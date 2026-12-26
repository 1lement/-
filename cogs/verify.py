"""Visual assets are optional. Provide an actionable warning."""

from pathlib import Path


def missing():
    return [
        str(p)
        for p in [
            Path("branding"),
            Path("assets/font.ttf"),
            *[Path(f"assets/{i}.gif") for i in range(10)],
        ]
        if not p.exists()
    ]
