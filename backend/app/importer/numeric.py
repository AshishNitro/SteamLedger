"""Turn text into numbers. One file uses one style: 1,234.5 or 1.234,5."""

import numpy as np
import pandas as pd

from .types import ImportProblem

# A space or an apostrophe between digits can only be a thousands separator.
GROUP_MARKS = "[ \u00a0\u2009\u202f'\u2019]"
MARKED_GROUPS = rf"[+-]?[1-9]\d{{0,2}}(?:{GROUP_MARKS}\d{{3}})+(?:[.,]\d*)?"
UNCLEAR_COMMA = r"[+-]?[1-9]\d{0,2},\d{3}"


def to_numbers(texts: pd.Series) -> pd.Series:
    """Return floats. Text that is not a finite number becomes NaN."""
    texts = texts.str.replace("\u2212", "-", regex=False)  # a typographic minus sign
    marked = texts.str.fullmatch(MARKED_GROUPS)
    texts = texts.mask(marked, texts.str.replace(GROUP_MARKS, "", regex=True))
    decimal, grouping = _find_style(texts)
    has_groups = texts.str.fullmatch(rf"{_grouped(grouping)}(?:[{decimal}]\d*)?")
    plain = texts.mask(has_groups, texts.str.replace(grouping, "", regex=False))
    if decimal == ",":
        plain = plain.str.replace(",", ".", regex=False)
    numbers = pd.to_numeric(plain, errors="coerce").astype(float)
    return numbers.where(np.isfinite(numbers))


def _find_style(texts: pd.Series) -> tuple[str, str]:
    comma = texts.str.fullmatch(_proof(decimal=",", grouping=".")).any()
    point = texts.str.fullmatch(_proof(decimal=".", grouping=",")).any()
    if comma and point:
        raise ImportProblem(
            "The file mixes decimal commas and decimal points. Export it again with one style."
        )
    if not comma and not point and texts.str.fullmatch(UNCLEAR_COMMA).any():
        raise ImportProblem(
            "Values such as 1,234 can have a decimal comma or a thousands separator. "
            "Export the file again without thousands separators, or with a decimal point."
        )
    return (",", ".") if comma else (".", ",")


def _proof(decimal: str, grouping: str) -> str:
    """Match only numbers that make sense with this decimal sign and not with the other one."""
    shapes = (
        rf"{_grouped(grouping)}[{decimal}]\d*",
        rf"[+-]?[1-9]\d{{0,2}}(?:[{grouping}]\d{{2,3}})+[{grouping}]\d{{3}}",
        rf"[+-]?\d*[{decimal}](?:\d{{1,2}}|\d{{4,}})",
        rf"[+-]?(?:\d{{4,}}|0\d*)?[{decimal}]\d+",
        rf"[+-]?\d*[{decimal}]\d+[eE][+-]?\d+",
    )
    return "|".join(f"(?:{shape})" for shape in shapes)


def _grouped(grouping: str) -> str:
    # Indian grouping, such as 12,34,567, has pairs before the last three digits.
    return rf"[+-]?[1-9]\d{{0,2}}(?:[{grouping}]\d{{2,3}})*[{grouping}]\d{{3}}"
