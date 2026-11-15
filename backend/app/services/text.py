"""Drobne pomocniki tekstowe dla komunikatów w języku polskim."""


def plural(count: int, one: str, few: str, many: str) -> str:
    """Liczba z poprawnie odmienionym rzeczownikiem: 1 wariant, 2 warianty, 5 wariantów, 22 warianty.

    `one` dla 1, `few` dla końcówek 2–4 (poza 12–14), `many` dla pozostałych (także 0).
    """
    if count == 1:
        form = one
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        form = few
    else:
        form = many
    return f"{count} {form}"
