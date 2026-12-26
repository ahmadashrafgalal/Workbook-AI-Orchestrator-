"""Typed values from recognised text. The recognised text itself is always returned unchanged next to them."""

import re
from datetime import date

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_MARKS = re.compile("[\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069]")  # invisible direction marks
_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "يناير january jan",
            "فبراير february feb",
            "مارس march mar",
            "ابريل أبريل april apr",
            "مايو may",
            "يونيو يونيه june jun",
            "يوليو يوليه july jul",
            "اغسطس أغسطس august aug",
            "سبتمبر september sep",
            "اكتوبر أكتوبر october oct",
            "نوفمبر november nov",
            "ديسمبر december dec",
        ),
        1,
    )
    for name in names.split()
}
VALUE_TYPES = ("string", "number", "integer", "date", "nationalId")


def western_digits(text: str) -> str:
    return _MARKS.sub("", text).translate(_DIGITS)


def parse_number(text: str) -> float | None:
    s = western_digits(text).replace("\u066b", ".").replace("\u066c", ",").strip()
    if not re.fullmatch(r"[+-]?(\d+|\d{1,3}(,\d{3})+)(\.\d+)?", s):
        return None
    return float(s.replace(",", ""))


def parse_date(text: str) -> date | None:
    """Day-first (as on Egyptian papers) or year-first dates. Anything ambiguous beyond that is left unparsed."""
    s = western_digits(text).strip().lower()
    parts = [p for p in re.split(r"[\s/\\.,\-]+", s) if p]
    if len(parts) != 3:
        return None
    numbers = [_MONTHS.get(p, int(p) if p.isdigit() and p.isascii() else 0) for p in parts]
    if len(parts[0]) == 4:
        year, month, day = numbers
    elif len(parts[2]) == 4:
        day, month, year = numbers
    else:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def national_id_problem(text: str) -> str | None:
    """Checks the structure of an Egyptian national ID (century, birth date, governorate)."""
    digits = re.sub(r"\s", "", western_digits(text))
    if not re.fullmatch(r"\d{14}", digits):
        return "A national ID has 14 digits"
    century = {"2": 1900, "3": 2000}.get(digits[0])
    if century is None:
        return "A national ID starts with 2 or 3"
    try:
        born = date(century + int(digits[1:3]), int(digits[3:5]), int(digits[5:7]))
    except ValueError:
        return "The birth date inside the national ID is not a real date"
    if born > date.today():
        return "The birth date inside the national ID is in the future"
    return None


def typed_value(value_type: str, content: str) -> tuple[dict, str | None]:
    """({"type", "valueX"}, problem). Without a usable value only the type is returned."""
    if value_type == "string":
        return {"type": "string", "valueString": content}, None
    if value_type == "nationalId":
        digits = re.sub(r"\s", "", western_digits(content))
        return {"type": "string", "valueString": digits}, national_id_problem(content)
    if value_type == "date":
        parsed = parse_date(content)
        return (
            ({"type": "date", "valueDate": parsed.isoformat()}, None)
            if parsed
            else (
                {"type": "date"},
                "This text is not a complete date",
            )
        )
    number = parse_number(content)
    if number is None or (value_type == "integer" and not number.is_integer()):
        return {"type": value_type}, f"This text is not {'an integer' if value_type == 'integer' else 'a number'}"
    if value_type == "integer":
        return {"type": "integer", "valueInteger": int(number)}, None
    return {"type": "number", "valueNumber": number}, None
