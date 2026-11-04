"""
Metrics: turn result rows into the numbers in the Feature Spec, honestly.

The four metrics (Feature Spec, "Success metrics"):
  - False-rejection rate (the primary one): real NOAs that get a warning.
  - Miss rate: documents that should get a warning but don't.
  - Tax-year accuracy: the detected year equals the true year.
  - p95 latency: 95% of checks finish within this time.

Honest reporting rules (Build Plan, "Honest reporting"):
  - Never pool synthetic and real results.
  - Report by input type, because text PDFs flatter every checker.
  - A rate measured on a small set can't support a claim like "under 2%". So next to every rate
    we print the 95% upper bound: the highest true rate that is still consistent with what we saw.
    With 0 errors in 150 items the upper bound is about 2.0%, which is where the Build Plan's
    "about 150 items" rule of thumb comes from.
  - The real held-out set is reported as counts only.
"""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from lintel.verification.contract import NOA_CLASSES, DocumentClass

# ---------------------------------------------------------------------------
# The 95% upper bound
# ---------------------------------------------------------------------------


def _probability_of_at_most(errors: int, total: int, rate: float) -> float:
    """
    If the true error rate were `rate`, how likely is it to see `errors` or fewer errors in
    `total` items? (The binomial cumulative probability.)

    The terms are computed with logarithms (lgamma) because for large `total` the plain formula
    multiplies enormous and tiny numbers and loses precision.
    """
    if rate <= 0.0:
        return 1.0
    if rate >= 1.0:
        return 1.0 if errors >= total else 0.0

    probability = 0.0
    for k in range(errors + 1):
        log_ways = math.lgamma(total + 1) - math.lgamma(k + 1) - math.lgamma(total - k + 1)
        log_term = log_ways + k * math.log(rate) + (total - k) * math.log(1.0 - rate)
        probability += math.exp(log_term)
    return probability


def upper_bound_95(errors: int, total: int) -> float | None:
    """
    The exact one-sided 95% upper bound on an error rate (Clopper-Pearson).

    In words: the highest true error rate at which seeing `errors` or fewer errors would still
    happen at least 5% of the time. We find it by bisection: keep halving the interval
    [observed rate, 1] until it's tiny.
    """
    if total == 0:
        return None
    if errors >= total:
        return 1.0

    low = errors / total  # the true rate can't be below what we saw... for the upper bound
    high = 1.0
    for _ in range(60):  # 60 halvings is far more precision than we need
        middle = (low + high) / 2
        if _probability_of_at_most(errors, total, middle) > 0.05:
            low = middle  # still plausible: the bound is higher
        else:
            high = middle  # too unlikely: the bound is lower
    return high


@dataclass
class Rate:
    """A count of errors out of a total, e.g. 3 false rejections out of 150 real NOAs."""

    errors: int = 0
    total: int = 0

    @property
    def value(self) -> float | None:
        return self.errors / self.total if self.total else None

    @property
    def upper_95(self) -> float | None:
        return upper_bound_95(self.errors, self.total)

    def format(self, counts_only: bool = False) -> str:
        if self.total == 0:
            return "–"
        if counts_only:
            return f"{self.errors} of {self.total}"
        return f"{self.errors}/{self.total} = {self.value:.1%} (≤ {self.upper_95:.1%})"


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------


@dataclass
class Summary:
    """All the metrics for one group of rows (e.g. "photos" or "hard negatives")."""

    items: int = 0
    false_rejections: Rate = None  # errors = warned although it should pass
    misses: Rate = None  # errors = not warned although it should be
    year_errors: Rate = None  # errors = wrong or missing year, over NOAs with a known year
    confuser_year_errors: Rate = None  # same, over items tagged as year confusers
    check_failed: int = 0
    p50_latency_ms: int | None = None
    p95_latency_ms: int | None = None

    def __post_init__(self):
        self.false_rejections = self.false_rejections or Rate()
        self.misses = self.misses or Rate()
        self.year_errors = self.year_errors or Rate()
        self.confuser_year_errors = self.confuser_year_errors or Rate()


def percentile(values: list[int], fraction: float) -> int | None:
    """Nearest-rank percentile: the smallest value that `fraction` of the values don't exceed."""
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(fraction * len(ordered))  # 1-based rank
    return ordered[max(rank, 1) - 1]


def summarize(rows: list[dict]) -> Summary:
    """Compute every metric for a list of result rows (as written by the runner)."""
    summary = Summary(items=len(rows))
    latencies: list[int] = []

    for row in rows:
        result = row["result"]
        warned = row["applicant_warned"]

        # False rejections are counted over the documents that should pass...
        if row["should_pass"]:
            summary.false_rejections.total += 1
            if warned:
                summary.false_rejections.errors += 1
        # ...and misses over the documents that should be warned.
        else:
            summary.misses.total += 1
            if not warned:
                summary.misses.errors += 1

        # Year accuracy only makes sense for NOAs whose true year we know.
        if row["true_class"] in NOA_CLASSES and row["true_year"] is not None:
            year_is_right = result.get("tax_year") == row["true_year"]
            summary.year_errors.total += 1
            if not year_is_right:
                summary.year_errors.errors += 1

            # The same, restricted to the hard cases (date issued, RRSP year, street numbers...).
            if any(tag.startswith("confuser") for tag in row.get("tags", [])):
                summary.confuser_year_errors.total += 1
                if not year_is_right:
                    summary.confuser_year_errors.errors += 1

        if "check_failed" in result.get("issues", []):
            summary.check_failed += 1

        if result.get("latency_ms") is not None:
            latencies.append(result["latency_ms"])

    summary.p50_latency_ms = percentile(latencies, 0.50)
    summary.p95_latency_ms = percentile(latencies, 0.95)
    return summary


def group_rows(rows: list[dict], key: str) -> dict[str, list[dict]]:
    """Split rows by a field, e.g. key="input_type" -> {"photo": [...], "text_pdf": [...]}."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return dict(sorted(groups.items()))


# ---------------------------------------------------------------------------
# Document type: did the checker say what the document is? (decision 51, rule 3)
# ---------------------------------------------------------------------------

NOT_AN_NOA = {DocumentClass.OTHER_CRA, DocumentClass.OTHER}


def type_is_right(row: dict) -> bool:
    """
    Did the checker name the kind of document correctly, at the level the applicant sees?

    An NOA or reassessment must be called one of the two; anything else must be called "not an
    NOA" (other_cra or other). Calling a T4 "unreadable" still warns the applicant, but with the
    wrong message, so it counts as wrong here.
    """
    found = row["result"].get("document_class")
    if row["true_class"] in NOA_CLASSES:
        return found in NOA_CLASSES
    return found in NOT_AN_NOA


def is_degraded(row: dict) -> bool:
    """Deliberately blurred or darkened: the right answer there is "unreadable", not a type."""
    return any(tag.startswith("degraded") for tag in row.get("tags", []))


def item_kind(row: dict) -> str:
    """The kind of synthetic item, from its id: "agency-letter-0412" -> "agency-letter"."""
    return row["item_id"].rsplit("-", 1)[0]


def type_section(rows: list[dict], counts_only: bool) -> list[str]:
    """
    Type errors on readable items, by kind of document (synthetic) or by true class (real).

    The real set is grouped by class, never by item id, so no line describes a single document.
    """
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if not is_degraded(row):
            groups[row["true_class"] if counts_only else item_kind(row)].append(row)

    lines = [
        "| Kind | Type wrong | Wrong answers given |",
        "| --- | --- | --- |",
    ]
    for kind, group in sorted(groups.items()):
        wrong = [row for row in group if not type_is_right(row)]
        answers = Counter(str(row["result"].get("document_class")) for row in wrong)
        given = ", ".join(f"{name} ×{count}" for name, count in answers.most_common()) or "–"
        lines.append(f"| {kind} | {Rate(len(wrong), len(group)).format(counts_only)} | {given} |")
    return lines


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def _summary_line(label: str, summary: Summary, counts_only: bool) -> str:
    latency = (
        f"{summary.p50_latency_ms} / {summary.p95_latency_ms}"
        if summary.p95_latency_ms is not None
        else "–"
    )
    return (
        f"| {label} | {summary.items} "
        f"| {summary.false_rejections.format(counts_only)} "
        f"| {summary.misses.format(counts_only)} "
        f"| {summary.year_errors.format(counts_only)} "
        f"| {summary.confuser_year_errors.format(counts_only)} "
        f"| {summary.check_failed} | {latency} |"
    )


def year_out_of_range(result: dict) -> str | None:
    """
    Did the model give a year outside 1990-2099? "ignored" on a page it called not a notice
    (decision 72), "failed" on a notice (the answer is rejected: check failed), else None.
    """
    if result.get("model_year_out_of_range") is not None:
        return "ignored"
    error = result.get("error") or ""
    if "tax_year" in error and "than_equal" in error:  # pydantic's range error
        return "failed"
    return None


def model_section(rows: list[dict]) -> list[str]:
    """Two counts that only a model produces, as quality signals (decisions 55 and 72)."""
    out_of_range = Counter(year_out_of_range(row["result"]) for row in rows)
    model_only = [row for row in rows if "model_only_noa" in row["result"].get("issues", [])]
    real_notices = sum(row["true_class"] in NOA_CLASSES for row in model_only)
    return [
        f"- Years outside 1990–2099: {out_of_range['ignored']} on pages the model called not a "
        f"notice (ignored), {out_of_range['failed']} on notices (check failed).",
        f"- NOA by the model only (no NOA page found by plain code, flagged for the caseworker): "
        f"{len(model_only)}, of which {real_notices} really are notices.",
    ]


def build_report(rows: list[dict], title: str, backend_info: dict | None = None) -> str:
    """A Markdown report: overall, by input type, by dataset."""
    is_real = any(row["dataset"] == "real" for row in rows)
    counts_only = is_real  # the real set is too small for percentages

    header = (
        "| Group | Items | False rejections | Misses | Year errors | Year errors (confusers) "
        "| Check failed | Latency p50 / p95 (ms) |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |"
    )

    lines = [f"# {title}", ""]
    if backend_info:
        lines.append("**Backend:** " + ", ".join(f"{k}={v}" for k, v in backend_info.items()))
        lines.append("")
    if counts_only:
        lines.append("Real held-out set: counts only, no percentages (too few items).")
    else:
        lines.append(
            "Rates are shown as errors/total = rate (≤ 95% upper bound). Lower is better for every "
            "column. The upper bound is what the rate could still be, given the sample size."
        )
    lines += ["", "## Overall", "", header, _summary_line("All", summarize(rows), counts_only)]
    if any(row["result"].get("source") == "vlm" for row in rows):
        lines += ["", *model_section(rows)]

    lines += ["", "## By input type", "", header]
    for input_type, group in group_rows(rows, "input_type").items():
        lines.append(_summary_line(input_type, summarize(group), counts_only))

    lines += ["", "## By dataset", "", header]
    for dataset, group in group_rows(rows, "dataset").items():
        lines.append(_summary_line(dataset, summarize(group), counts_only))

    lines += [
        "",
        "## Document type",
        "",
        "Did the checker say what the document is? An NOA or reassessment must be called one; "
        'anything else must be called not an NOA ("unreadable" counts as wrong). Deliberately '
        "degraded items are left out.",
        "",
        *type_section(rows, counts_only),
    ]

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Agreement between two checkers (Build Plan finding 9)
# ---------------------------------------------------------------------------


def compare_runs(rows_a: list[dict], rows_b: list[dict], name_a: str, name_b: str) -> str:
    """
    Is agreement between two checkers a useful confidence signal?

    For the items both checked: how often they agree on the applicant's outcome (warned or not),
    and how often that shared outcome is right, compared with the items where they disagree.
    If agreeing items are almost always right, "the checks agree" is worth showing caseworkers.
    """
    by_id_b = {row["item_id"]: row for row in rows_b}
    pairs = [(row, by_id_b[row["item_id"]]) for row in rows_a if row["item_id"] in by_id_b]

    agree_right = agree_wrong = 0
    disagree = 0
    a_right_when_disagree = 0
    for row_a, row_b in pairs:
        expected_warning = not row_a["should_pass"]
        if row_a["applicant_warned"] == row_b["applicant_warned"]:
            if row_a["applicant_warned"] == expected_warning:
                agree_right += 1
            else:
                agree_wrong += 1
        else:
            disagree += 1
            if row_a["applicant_warned"] == expected_warning:
                a_right_when_disagree += 1

    agree = agree_right + agree_wrong
    lines = [
        f"# Agreement: {name_a} vs {name_b}",
        "",
        f"Items checked by both: {len(pairs)}",
        "",
        "| | Items | Outcome right |",
        "| --- | --- | --- |",
        f"| Both agree | {agree} | {Rate(agree_right, agree).format()} |",
        f"| They disagree | {disagree} | {name_a} right in {a_right_when_disagree} of {disagree} |",
        "",
        '"Outcome right" means the applicant was warned exactly when they should have been.',
    ]
    return "\n".join(lines) + "\n"
