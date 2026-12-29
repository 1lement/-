def greeting(outgo, name, stamp, extra, avatar=None):
    """Use the shared cinematic renderer for join and farewell cards."""
    from .art import render as cinematic
    return cinematic(
        8 if outgo else 0,
        "ДО ВСТРЕЧИ" if outgo else "ДОБРО ПОЖАЛОВАТЬ",
        [
            str(name),
            "Спасибо за время вместе!" if outgo else "Первый шаг  →  # устав",
            str(extra),
            str(stamp),
        ],
        winter=True,
        portrait_data=avatar,
    )
