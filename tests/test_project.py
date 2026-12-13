"""Projection tests. Fake children only — no LCR credentials or membership data."""

from __future__ import annotations

from datetime import date

import pytest

from primary_birthdays.filter import (
    CLASS_ORDER,
    class_sort_key,
    extract_primary_children,
    extract_primary_leader_uuids,
    parse_birth_year,
)
from primary_birthdays.project import (
    DEFAULT_TITLE,
    parse_class_key,
    prepare_roster,
    project_primary_children,
    projection_subtitle,
    projection_title,
    resolve_target_year,
)
from primary_birthdays.report import build_report
from tests.test_filter_report import SAMPLE_CALLINGS, SAMPLE_MEMBERS, SAMPLE_ORG_MAP

AS_OF = date(2026, 12, 13)
TARGET = 2027


def _child(
    name: str,
    class_name: str,
    *,
    birth_year: int | None = None,
    mmdd: str = "0615",
    age: int | str = "",
    role: str = "Child",
) -> dict:
    birthday = f"15 Jun {birth_year}" if birth_year else "15 Jun"
    row = {
        "uuid": name,
        "name": name,
        "birthday": birthday,
        "mmdd": mmdd,
        "age": age,
        "role": role,
        "class": class_name,
        "position": "",
    }
    if birth_year is not None:
        row["birth_year"] = birth_year
    return row


def _by_name(children: list[dict]) -> dict[str, dict]:
    return {child["name"]: child for child in children}


def test_parse_birth_year_formats():
    assert parse_birth_year("20200315") == 2020
    assert parse_birth_year("2020-03-15") == 2020
    assert parse_birth_year("15 Mar 2020") == 2020
    assert parse_birth_year("March 15, 2020") == 2020
    assert parse_birth_year("03/15/2020") == 2020
    assert parse_birth_year(2018) == 2018
    assert parse_birth_year(None) is None
    assert parse_birth_year("") is None
    assert parse_birth_year("0315") is None
    assert parse_birth_year({"birthDateSort": "20180704", "birthday": "4 Jul 1999"}) == 2018


def test_extract_children_store_birth_year():
    leader_uuids = extract_primary_leader_uuids(SAMPLE_CALLINGS)
    children = extract_primary_children(SAMPLE_MEMBERS, SAMPLE_ORG_MAP, leader_uuids)
    by_name = _by_name(children)
    assert by_name["Anderson, Emma"]["birth_year"] == 2020
    assert by_name["Anderson, Emma"]["class"] == "Sunbeams"
    assert by_name["Brown, Liam"]["birth_year"] == 2018


def test_no_target_year_leaves_roster_unchanged():
    children = [_child("Ada", "Sunbeams", birth_year=2023)]
    roster = prepare_roster(children, None, as_of=AS_OF)
    assert roster.children is children
    assert roster.title == DEFAULT_TITLE
    assert roster.subtitle == ""
    assert roster.target_year is None
    assert roster.departed == 0
    assert children[0]["class"] == "Sunbeams"


def test_full_class_progression_by_birth_year():
    """Each class is the age the child turns in 2027, not a label shift alone."""
    children = [
        _child("Nursery young", "Nursery", birth_year=2025),  # turns 2
        _child("Nursery to Sunbeams", "Nursery", birth_year=2024),  # turns 3
        _child("Sunbeams", "Sunbeams", birth_year=2023),  # turns 4
        _child("CTR 4", "CTR 4", birth_year=2022),
        _child("CTR 5", "CTR 5", birth_year=2021),
        _child("CTR 6", "CTR 6", birth_year=2020),
        _child("CTR 7", "CTR 7", birth_year=2019),
        _child("Valiant 8", "Valiant 8", birth_year=2018),
        _child("Valiant 9", "Valiant 9", birth_year=2017),
        _child("Valiant 10", "Valiant 10", birth_year=2016),
        _child("Valiant 11", "Valiant 11", birth_year=2015),  # turns 12, leaves
        _child("Valiant 12", "Valiant 12", birth_year=2014),  # legacy, leaves
    ]
    original_classes = [child["class"] for child in children]

    result = project_primary_children(children, TARGET, as_of=AS_OF)
    projected = _by_name(result.children)

    assert "Valiant 11" not in projected
    assert "Valiant 12" not in projected
    assert result.departed == 2
    assert result.nursery_to_sunbeams == 1

    assert projected["Nursery young"]["class"] == "Nursery"
    assert projected["Nursery young"]["age"] == 2
    assert projected["Nursery to Sunbeams"]["class"] == "Sunbeams"
    assert projected["Nursery to Sunbeams"]["age"] == 3
    assert projected["Sunbeams"]["class"] == "CTR 4"
    assert projected["Sunbeams"]["age"] == 4
    assert projected["CTR 4"]["class"] == "CTR 5"
    assert projected["CTR 5"]["class"] == "CTR 6"
    assert projected["CTR 6"]["class"] == "CTR 7"
    assert projected["CTR 7"]["class"] == "Valiant 8"
    assert projected["Valiant 8"]["class"] == "Valiant 9"
    assert projected["Valiant 9"]["class"] == "Valiant 10"
    assert projected["Valiant 10"]["class"] == "Valiant 11"
    assert projected["Valiant 10"]["age"] == 11

    assert [child["class"] for child in children] == original_classes
    assert children[0]["age"] == ""


def test_december_birthday_still_in_nursery_advances_by_age_turned():
    """A child turning 3 this December turns 4 next year, so they are CTR 4.

    Shifting the whole nursery class to Sunbeams would place them wrong.
    """
    child = _child(
        "December nursery",
        "Nursery",
        birth_year=2023,
        mmdd="1215",
    )
    result = project_primary_children([child], TARGET, as_of=AS_OF)
    assert result.children[0]["class"] == "CTR 4"
    assert result.children[0]["age"] == 4
    assert result.nursery_to_sunbeams == 0


def test_birth_year_overrides_mismatched_class_label():
    child = _child("Mislabeled", "CTR 5", birth_year=2018)  # turns 9 in 2027
    result = project_primary_children([child], TARGET, as_of=AS_OF)
    assert result.children[0]["class"] == "Valiant 9"


def test_naming_variations_with_birth_year():
    labels = ["Sunbeam", "SUNBEAMS", "sunbeam", "CTR-4", "CTR  6", "Valiant  10", "valiant 10s"]
    children = [
        _child(label, label, birth_year=2023)  # all turn 4 → CTR 4
        for label in labels
    ]
    result = project_primary_children(children, TARGET, as_of=AS_OF)
    assert {row["class"] for row in result.children} == {"CTR 4"}
    assert len(result.children) == len(labels)


def test_class_label_fallback_when_birth_year_missing():
    children = [
        _child("Stay nursery", "Nursery"),
        _child("Sunbeam singular", "Sunbeam"),
        _child("CTR hyphen", "CTR-5"),
        _child("Valiant spaces", "Valiant  9"),
        _child("Oldest", "Valiant 11"),
        _child("Legacy", "valiant 12"),
        _child("Combined", "CTR 5/6"),
    ]
    result = project_primary_children(children, TARGET, as_of=AS_OF)
    projected = _by_name(result.children)

    assert projected["Stay nursery"]["class"] == "Nursery"
    assert projected["Stay nursery"]["age"] == ""
    assert projected["Sunbeam singular"]["class"] == "CTR 4"
    assert projected["CTR hyphen"]["class"] == "CTR 6"
    assert projected["Valiant spaces"]["class"] == "Valiant 10"
    assert "Oldest" not in projected
    assert "Legacy" not in projected
    assert projected["Combined"]["class"] == "CTR 5/6"
    assert result.departed == 2
    assert result.nursery_to_sunbeams == 0


def test_age_and_mmdd_infer_birth_year_for_nursery_split():
    """No stored year: completed age plus month/day still splits nursery."""
    younger = _child("Turns 2", "Nursery", mmdd="0801", age=1)  # birthday passed
    to_sunbeams = _child("Turns 3", "Nursery", mmdd="0301", age=2)
    late_december = _child("Turns 4", "Nursery", mmdd="1215", age=2)  # not yet 3

    result = project_primary_children(
        [younger, to_sunbeams, late_december],
        TARGET,
        as_of=AS_OF,
    )
    projected = _by_name(result.children)
    assert projected["Turns 2"]["class"] == "Nursery"
    assert projected["Turns 2"]["age"] == 2
    assert projected["Turns 3"]["class"] == "Sunbeams"
    assert projected["Turns 4"]["class"] == "CTR 4"
    assert result.nursery_to_sunbeams == 1


def test_leaders_are_not_reclassified():
    leader = _child(
        "Clark, Sarah",
        "Sunbeams",
        birth_year=1993,
        age=32,
        role="Teacher",
    )
    result = project_primary_children([leader], TARGET, as_of=AS_OF)
    assert result.departed == 0
    assert result.children[0]["class"] == "Sunbeams"
    assert result.children[0]["age"] == 32
    assert result.children[0]["role"] == "Teacher"


def test_same_target_year_is_stable_when_birth_year_is_known():
    child = _child("Ada", "Sunbeams", birth_year=2023)
    once = project_primary_children([child], TARGET, as_of=AS_OF)
    twice = project_primary_children(once.children, TARGET, as_of=AS_OF)
    assert once.children[0]["class"] == "CTR 4"
    assert twice.children[0]["class"] == "CTR 4"
    assert twice.children[0]["age"] == 4


def test_projected_classes_follow_class_order():
    names = [
        "Nursery",
        "Sunbeams",
        "CTR 4",
        "CTR 5",
        "CTR 6",
        "CTR 7",
        "Valiant 8",
        "Valiant 9",
        "Valiant 10",
        "Valiant 11",
    ]
    order_index = {label: index for index, label in enumerate(CLASS_ORDER)}
    indexes = [class_sort_key(name)[0] for name in names]
    assert indexes == sorted(indexes)
    assert indexes == [order_index[name.lower()] for name in names]
    assert class_sort_key("Valiant 12")[0] > class_sort_key("Valiant 11")[0]


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Nursery", "nursery"),
        ("Sunbeam", "sunbeams"),
        ("Sunbeams", "sunbeams"),
        ("CTR 4", "ctr 4"),
        ("CTR-4", "ctr 4"),
        ("CTR4", "ctr 4"),
        ("C.T.R. 7", "ctr 7"),
        ("Valiant 10", "valiant 10"),
        ("Valiant  11", "valiant 11"),
        ("valiant-8", "valiant 8"),
        ("Valiant 10s", "valiant 10"),
        ("CTR 5/6", None),
    ],
)
def test_parse_class_key_variations(label: str, expected: str | None):
    assert parse_class_key(label) == expected


def test_projected_report_keeps_birthdays_and_current_leaders():
    children = [
        _child("Young, Ada", "Sunbeams", birth_year=2023, mmdd="0315"),
        _child("Old, Noah", "Valiant 11", birth_year=2015, mmdd="0102"),
    ]
    leaders = [
        {
            "uuid": "t1",
            "name": "Clark, Sarah",
            "birthday": "10 Jan 1993",
            "mmdd": "0110",
            "age": 32,
            "role": "Teacher",
            "class": "Sunbeams",
            "position": "Primary Teacher",
        }
    ]
    roster = prepare_roster(children, TARGET, as_of=AS_OF)
    report = build_report(roster.children, leaders)

    assert roster.title == projection_title(TARGET)
    assert "2027" in roster.title
    assert "Leader callings are unchanged" in projection_subtitle(TARGET)
    assert report["totals"]["children"] == 1
    assert report["totals"]["leaders"] == 1
    assert report["by_month"]["March"][0]["name"] == "Young, Ada"
    assert report["by_month"]["March"][0]["class"] == "CTR 4"
    assert report["by_month"]["January"][0]["name"] == "Clark, Sarah"
    assert report["by_month"]["January"][0]["class"] == "Sunbeams"
    assert report["by_month"]["January"][0]["role"] == "Teacher"


def test_extract_then_project_uses_sort_year_not_current_label():
    leader_uuids = extract_primary_leader_uuids(SAMPLE_CALLINGS)
    children = extract_primary_children(SAMPLE_MEMBERS, SAMPLE_ORG_MAP, leader_uuids)
    result = project_primary_children(children, TARGET, as_of=AS_OF)
    projected = _by_name(result.children)
    # Emma born 2020 turns 7 in 2027, even though LCR still lists Sunbeams.
    assert projected["Anderson, Emma"]["class"] == "CTR 7"
    # Liam born 2018 turns 9.
    assert projected["Brown, Liam"]["class"] == "Valiant 9"


def test_resolve_target_year():
    today = date(2026, 12, 13)
    assert resolve_target_year(year=None, next_year=False, today=today) is None
    assert resolve_target_year(year=None, next_year=True, today=today) == 2027
    assert resolve_target_year(year=2030, next_year=False, today=today) == 2030
    assert resolve_target_year(year=2027, next_year=True, today=today) == 2027
    with pytest.raises(ValueError, match="conflicts"):
        resolve_target_year(year=2030, next_year=True, today=today)
    with pytest.raises(ValueError, match="1900"):
        resolve_target_year(year=1800, next_year=False, today=today)


def test_parse_args_flags(monkeypatch):
    import sys

    import main

    monkeypatch.setattr(sys, "argv", ["main.py"])
    args = main.parse_args()
    assert args.next_year is False
    assert args.year is None
    assert args.target_year is None

    monkeypatch.setattr(sys, "argv", ["main.py", "--next-year", "--month", "3"])
    args = main.parse_args()
    assert args.next_year is True
    assert args.month == 3
    assert args.target_year == date.today().year + 1

    monkeypatch.setattr(sys, "argv", ["main.py", "--year", "2027"])
    args = main.parse_args()
    assert args.target_year == 2027

    monkeypatch.setattr(sys, "argv", ["main.py", "--next-year", "--year", "2030"])
    with pytest.raises(SystemExit):
        main.parse_args()
