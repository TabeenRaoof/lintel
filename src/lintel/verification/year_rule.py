"""
The tax-year rule: which NOA years an application needs.

Business rules (docs/decisions.md, rows 7 and 10)
-------------------------------------------------
1. An application made in year Y needs NOAs for tax years Y-1 and Y-2.
   Applying in 2026 -> the 2025 and 2024 NOAs.

2. Early-year window. NOAs only arrive after the April 30 filing deadline, so early in the year
   most people don't have their Y-1 NOA yet. Before the agency's cutoff date (default June 1),
   Y-3 is accepted in place of Y-1. Each agency can turn the window off or move the cutoff.

3. The cutoff is compared with the APPLICATION date, not the upload date. Someone who applied on
   May 20 can upload a Y-3 NOA on June 10 and it still counts (their application date is
   preserved, so the rule that applied on that date is preserved too).

Putting it together, every adult who needs NOAs gets two upload slots:
    Slot A: always Y-2.
    Slot B: Y-1, or before the cutoff either Y-1 or Y-3.

Example for 2026 with the default June 1 cutoff:
    applied 2026-05-20 -> slot A accepts {2024}, slot B accepts {2025, 2023}
    applied 2026-07-01 -> slot A accepts {2024}, slot B accepts {2025}
"""

from dataclasses import dataclass
from datetime import date

DEFAULT_CUTOFF_MONTH = 6  # June
DEFAULT_CUTOFF_DAY = 1


# A dataclass is a plain container for a few values. We use it here (rather than pydantic) because
# this value is created only by our own code, never parsed from outside data, so there's nothing
# to validate. frozen=True makes it read-only once created.
@dataclass(frozen=True)
class SlotRequirement:
    slot: str  # "A" or "B"
    preferred_year: int  # the year we ask for, shown in the slot's label
    accepted_years: frozenset[int]  # every year this slot will accept


def required_slots(
    application_date: date,
    early_window_enabled: bool = True,
    cutoff_month: int = DEFAULT_CUTOFF_MONTH,
    cutoff_day: int = DEFAULT_CUTOFF_DAY,
) -> list[SlotRequirement]:
    """Return the two NOA slots (A and B) for an application made on `application_date`."""

    application_year = application_date.year

    # Slot A never changes: it always asks for the NOA from two years before the application.
    slot_a = SlotRequirement(
        slot="A",
        preferred_year=application_year - 2,
        accepted_years=frozenset({application_year - 2}),
    )

    # Slot B asks for last year's NOA...
    slot_b_years = {application_year - 1}

    # ...and, inside the early-year window, also accepts the one from three years before.
    if early_window_enabled:
        # date() raises ValueError for an impossible cutoff such as February 30, which is what we
        # want: a bad agency setting should fail loudly, not be silently ignored.
        cutoff = date(application_year, cutoff_month, cutoff_day)

        # "Before the cutoff" means the cutoff day itself is NOT in the window: with June 1,
        # May 31 is the last day that accepts Y-3.
        if application_date < cutoff:
            slot_b_years.add(application_year - 3)

    slot_b = SlotRequirement(
        slot="B",
        preferred_year=application_year - 1,
        accepted_years=frozenset(slot_b_years),
    )

    return [slot_a, slot_b]
