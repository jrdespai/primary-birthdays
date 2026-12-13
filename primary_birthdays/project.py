"""Project Primary children into next year's classes.

Primary classes follow the age a child turns during the calendar year, not a
simple rename of whatever class they sit in today:

- Nursery is mixed (about 18 months through age 2). Only children turning 3
  move to Sunbeams; younger nursery children stay.
- Sunbeams turn 3, CTR 4–7 turn 4–7, and Valiant 8–11 turn 8–11.
- Children turning 12 or older leave Primary (today that is Valiant 11, plus
  any legacy Valiant 12 class).

Birth year is the source of truth. Class labels are only a fallback, and they
are parsed loosely (``Sunbeam`` / ``Sunbeams``, ``CTR-4``, ``Valiant  10``)
so small LCR naming differences still advance one level. Nursery cannot be
split safely without a birthday, so those children stay in Nursery.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, NamedTuple

from primary_birthdays.filter import parse_birth_year

DEFAULT_TITLE = "Primary Birthday Report"

# Age the child turns during the target year → canonical class name.
# Names match CLASS_ORDER in filter.py (Sunbeams, not Sunbeam).
_MIN_PRIMARY_AGE = 0
_MAX_PRIMARY_AGE = 11
_LEAVES_PRIMARY_AGE = 12


class Projection(NamedTuple):
    children: list[dict[str, Any]]
    target_year: int
    departed: int
    nursery_to_sunbeams: int


class Roster(NamedTuple):
    """Children plus the heading to show on the report."""

    children: list[dict[str, Any]]
    title: str
    subtitle: str
    departed: int
    nursery_to_sunbeams: int
    target_year: int | None


def resolve_target_year(
    *,
    year: int | None,
    next_year: bool,
    today: date | None = None,
) -> int | None:
    """Return the projected calendar year, or None to keep the current roster.

    ``--next-year`` means the calendar year after ``today``. ``--year`` sets
    the year explicitly. Passing both is allowed only when they agree.
    """
    today = today or date.today()
    if year is not None and not 1900 <= year <= 2200:
        raise ValueError(f"Year must be between 1900 and 2200 (got {year}).")
    coming = today.year + 1
    if next_year and year is not None and year != coming:
        raise ValueError(
            f"--year {year} conflicts with --next-year ({coming}). Pass only one."
        )
    if year is not None:
        return year
    if next_year:
        return coming
    return None


def projection_title(target_year: int) -> str:
    return f"Primary Birthday Report ({target_year} projection)"


def projection_subtitle(target_year: int) -> str:
    return (
        f"Projected classes for {target_year}. "
        "Children turning 12 are omitted. Leader callings are unchanged."
    )


def prepare_roster(
    children: list[dict[str, Any]],
    target_year: int | None,
    *,
    as_of: date | None = None,
) -> Roster:
    """Project ``children`` when a target year is set; otherwise return them as-is."""
    if target_year is None:
        return Roster(
            children=children,
            title=DEFAULT_TITLE,
            subtitle="",
            departed=0,
            nursery_to_sunbeams=0,
            target_year=None,
        )

    projection = project_primary_children(children, target_year, as_of=as_of)
    return Roster(
        children=projection.children,
        title=projection_title(target_year),
        subtitle=projection_subtitle(target_year),
        departed=projection.departed,
        nursery_to_sunbeams=projection.nursery_to_sunbeams,
        target_year=target_year,
    )


def project_primary_children(
    children: list[dict[str, Any]],
    target_year: int,
    *,
    as_of: date | None = None,
) -> Projection:
    """Regroup children into the classes they will be in during ``target_year``.

    Does not mutate ``children``. Rows whose role is not a child are copied
    through unchanged. Leaders are not projected; callings do not advance
    automatically.
    """
    as_of = as_of or date.today()
    projected: list[dict[str, Any]] = []
    departed = 0
    nursery_to_sunbeams = 0

    for child in children:
        if child.get("role") not in (None, "", "Child"):
            projected.append(dict(child))
            continue

        placement = _place_child(child, target_year, as_of)
        if placement is None:
            departed += 1
            continue

        class_name, age_turned = placement
        if _is_nursery(str(child.get("class") or "")) and class_name == "Sunbeams":
            nursery_to_sunbeams += 1

        row = dict(child)
        row["class"] = class_name
        if age_turned is not None:
            row["age"] = age_turned
        projected.append(row)

    return Projection(
        children=projected,
        target_year=target_year,
        departed=departed,
        nursery_to_sunbeams=nursery_to_sunbeams,
    )


def class_name_for_age(age: int) -> str | None:
    """Canonical class for the age a child turns in the target year.

    ``None`` means the child leaves Primary (age 12 or older).
    """
    if age >= _LEAVES_PRIMARY_AGE:
        return None
    if age < 3:
        return "Nursery"
    if age == 3:
        return "Sunbeams"
    if 4 <= age <= 7:
        return f"CTR {age}"
    if 8 <= age <= _MAX_PRIMARY_AGE:
        return f"Valiant {age}"
    return "Nursery"


def parse_class_key(class_name: str) -> str | None:
    """Map a class label onto ``nursery``, ``sunbeams``, ``ctr N``, or ``valiant N``.

    Combined labels such as ``CTR 5/6`` return None so they are not guessed.
    """
    text = _normalize_label(class_name)
    if not text:
        return None
    if len(re.findall(r"\d+", text)) > 1:
        return None
    if re.search(r"\bnursery\b", text):
        return "nursery"
    if re.search(r"\bsunbeams?\b", text):
        return "sunbeams"

    ctr = re.search(r"\bctr\s*(\d{1,2})s?\b", text)
    if ctr:
        return f"ctr {int(ctr.group(1))}"

    valiant = re.search(r"\bvaliants?\s*(\d{1,2})s?\b", text)
    if valiant:
        return f"valiant {int(valiant.group(1))}"
    return None


def _place_child(
    child: dict[str, Any],
    target_year: int,
    as_of: date,
) -> tuple[str, int | None] | None:
    """Return ``(class name, age turned)``, or None if the child leaves Primary."""
    birth_year = _birth_year(child, as_of)
    if birth_year is not None:
        age = target_year - birth_year
        if age < _MIN_PRIMARY_AGE:
            return _advance_class_label(str(child.get("class") or ""))
        if age >= _LEAVES_PRIMARY_AGE:
            return None
        return class_name_for_age(age), age
    return _advance_class_label(str(child.get("class") or ""))


def _birth_year(child: dict[str, Any], as_of: date) -> int | None:
    year = parse_birth_year(child)
    if year is not None:
        return year
    return _infer_birth_year_from_age(child, as_of)


def _infer_birth_year_from_age(child: dict[str, Any], as_of: date) -> int | None:
    """Infer birth year from completed age plus month/day, as of ``as_of``.

    Used only when no explicit birth year was stored. Age is the LCR completed
    age on ``as_of``. A birthday that has not yet occurred this year means the
    child was born one year earlier than ``as_of.year - age``.
    """
    age = _coerce_age(child.get("age"))
    if age is None or not 0 <= age <= 14:
        return None

    mmdd = str(child.get("mmdd") or "")
    if len(mmdd) != 4 or not mmdd.isdigit():
        return None
    month = int(mmdd[:2])
    day = int(mmdd[2:])
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None

    birthday_passed = (month, day) <= (as_of.month, as_of.day)
    if birthday_passed:
        return as_of.year - age
    return as_of.year - age - 1


def _advance_class_label(class_name: str) -> tuple[str, int | None] | None:
    """Move one level forward when no birth year is known.

    Nursery stays put (the class mixes ages). Valiant 11, Valiant 12, and any
    class whose number is already 11 or higher leave Primary.
    """
    key = parse_class_key(class_name)
    if key is None:
        cleaned = re.sub(r"\s+", " ", class_name).strip()
        return cleaned, None
    if key == "nursery":
        return "Nursery", None

    current_age = _class_key_age(key)
    if current_age is None:
        return class_name.strip(), None
    next_age = current_age + 1
    if next_age >= _LEAVES_PRIMARY_AGE:
        return None
    projected = class_name_for_age(next_age)
    if projected is None:
        return None
    return projected, next_age


def _class_key_age(key: str) -> int | None:
    if key == "sunbeams":
        return 3
    match = re.search(r"(\d+)$", key)
    if match:
        return int(match.group(1))
    return None


def _is_nursery(class_name: str) -> bool:
    return parse_class_key(class_name) == "nursery"


def _normalize_label(class_name: str) -> str:
    text = class_name.strip().lower().replace(".", "")
    text = re.sub(r"[_\-]+", " ", text)
    return re.sub(r"\s+", " ", text)


def _coerce_age(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw
    text = str(raw).strip()
    if text.isdigit():
        return int(text)
    return None
