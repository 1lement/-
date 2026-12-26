names = "Шлюз Радар Сирена Жетон Терминал Убежище Эфир Арсенал Маяк".split()
palettes = [
    ("Медь", "#ffad69", "#241711"),
    ("Арктика", "#79deff", "#0d202f"),
    ("Изотоп", "#abf783", "#10231e"),
    ("Неон", "#f4a1ef", "#25132a"),
]


def name(j):
    return names[j % 9] + " · " + palettes[j // 9][0]


def price(j):
    return [100, 150, 200, 250][j // 9]


def page(p, a):
    if not 0 <= a < 4:
        raise ValueError("Страница недоступна")
    return [
        f"preview.{j}|{names[j % 9]} "
        + ("✓" if j in p.get("owned", [3]) else str(price(j)))
        for j in range(a * 9, a * 9 + 9)
    ] + [f"shop.{i}|{palettes[i][0]}" for i in range(4) if i != a]


def equip(db, u, j):
    if not 0 <= j < 36:
        raise ValueError("Неизвестный стиль")
    p = db.user(u)
    owned = p.setdefault("owned", [3])
    if j not in owned:
        if p["scrap"] < price(j):
            raise ValueError(
                f"Стиль стоит {price(j)} скрапа. На балансе {p['scrap']}, не хватает {price(j) - p['scrap']}. Выполняйте контракты."
            )
        db.pay(u, "Стиль " + name(j), scrap=-price(j))
        owned.append(j)
    p["skin"] = j
    db.save()
