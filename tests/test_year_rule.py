"""Tests for the tax-year rule (docs/decisions.md rows 7 and 10)."""

from datetime import date

import pytest

from lintel.verification.year_rule import required_slots


def slots_as_dict(slots):
    """Turn the list of slots into {"A": {2024}, "B": {2025}} so tests read easily."""
    return {slot.slot: set(slot.accepted_years) for slot in slots}


def test_after_cutoff_needs_last_two_years():
    # Applying in July 2026: the 2024 and 2025 NOAs, no early-year window.
    slots = required_slots(date(2026, 7, 1))
    assert slots_as_dict(slots) == {"A": {2024}, "B": {2025}}


def test_before_cutoff_also_accepts_three_years_back_in_slot_b():
    # Applying in May 2026: the 2025 NOA may not exist yet, so slot B also accepts 2023.
    slots = required_slots(date(2026, 5, 20))
    assert slots_as_dict(slots) == {"A": {2024}, "B": {2025, 2023}}


def test_slot_a_is_always_two_years_back():
    for application_date in [
        date(2026, 1, 2),
        date(2026, 5, 31),
        date(2026, 6, 1),
        date(2026, 12, 31),
    ]:
        slot_a = required_slots(application_date)[0]
        assert slot_a.slot == "A"
        assert set(slot_a.accepted_years) == {2024}


def test_preferred_years_are_y_minus_2_and_y_minus_1():
    # The slot labels always ask for Y-2 and Y-1, even when Y-3 is also accepted.
    slot_a, slot_b = required_slots(date(2026, 3, 15))
    assert slot_a.preferred_year == 2024
    assert slot_b.preferred_year == 2025


def test_cutoff_day_itself_is_outside_the_window():
    # May 31 is the last day of the window; June 1 is not in it.
    assert slots_as_dict(required_slots(date(2026, 5, 31)))["B"] == {2025, 2023}
    assert slots_as_dict(required_slots(date(2026, 6, 1)))["B"] == {2025}


def test_agency_can_turn_the_window_off():
    slots = required_slots(date(2026, 2, 1), early_window_enabled=False)
    assert slots_as_dict(slots) == {"A": {2024}, "B": {2025}}


def test_agency_can_move_the_cutoff():
    # An agency with a July 15 cutoff still accepts 2023 for a July 1 application.
    slots = required_slots(date(2026, 7, 1), cutoff_month=7, cutoff_day=15)
    assert slots_as_dict(slots)["B"] == {2025, 2023}


def test_impossible_cutoff_fails_loudly():
    with pytest.raises(ValueError):
        required_slots(date(2026, 1, 10), cutoff_month=2, cutoff_day=30)
