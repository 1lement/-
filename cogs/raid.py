"""Rust PC vanilla. Source paths and calculation assumptions in RAID.txt."""

targets = [
    ("Стена • дерево", 2, 1, 3, 48),
    ("Стена • камень", 4, 2, 10, 182),
    ("Стена • металл", 8, 4, 23, 399),
    ("Стена • МВК", 15, 8, 46, 798),
    ("Дверь • дерево", 1, 1, 2, 18),
    ("Дверь • металл", 2, 1, 4, 63),
    ("Гаражная дверь", 3, 2, 9, 150),
    ("Бронедверь", 5, 3, 15, 250),
    ("Люк с лестницей", 2, 1, 4, 63),
    ("Внешняя • дерево", 3, 2, 6, 96),
    ("Внешняя • камень", 4, 2, 10, 182),
]


def menu():
    return [f"quantity.{i}|{row[0]}" for i, row in enumerate(targets)]


def calc(idx, count):
    if not 0 <= idx < len(targets) or not 1 <= count <= 100:
        raise ValueError("Укажите от 1 до 100 целей.")
    name, *nums = targets[idx]
    values = [count * x for x in nums]
    sulfur = [v * s for v, s in zip(values, [1400, 2200, 480, 25])]
    sulfur[3] += 25 * (values[3] % 2)
    kinds = ["Ракеты", "C4", "Сумки", "Разрывные 5.56"]
    lines = [f"{name}   × {count}"] + [
        f"{k}   {v} шт.   /   {cost:,} серы".replace(",", " ")
        for k, v, cost in zip(kinds, values, sulfur)
    ]
    lines.append("Меньше серы   •   " + kinds[sulfur.index(min(sulfur))])
    return (7, "КАЛЬКУЛЯТОР РЕЙДА", lines)
