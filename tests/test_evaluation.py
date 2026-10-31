"""Tests for the evaluation: manifest, runner (resume, guardrails) and metrics."""

import json

import pytest

from lintel.evaluation.manifest import ManifestItem, load_manifest, should_pass
from lintel.evaluation.metrics import build_report, percentile, summarize, upper_bound_95
from lintel.evaluation.runner import load_rows, run_evaluation
from lintel.verification.contract import CheckResult, DocumentClass, Source

# ---------------------------------------------------------------------------
# A fake checker: decides from the file name, so tests control every answer.
# ---------------------------------------------------------------------------


class FakeVerifier:
    name = "fake"

    def __init__(self):
        self.calls = 0

    def check(self, files):
        self.calls += 1
        file_name = files[0].name
        if file_name.startswith("t4"):
            return CheckResult(
                backend=self.name,
                source=Source.TEXT_LAYER,
                document_class=DocumentClass.OTHER_CRA,
                looks_like="T4 slip",
            )
        if file_name.startswith("crash"):
            raise RuntimeError("boom")
        year = int(file_name[3:7])  # "noa2024.pdf" -> 2024
        return CheckResult(
            backend=self.name,
            source=Source.TEXT_LAYER,
            document_class=DocumentClass.NOA,
            tax_year=year,
            complete=True,
            readable=True,
        )

    def describe(self):
        return {"backend": "fake", "model": "none"}


def item(
    id,
    file_name,
    true_class="noa",
    true_year=2024,
    accepted=(2024,),
    dataset="synthetic_positive",
    input_type="text_pdf",
    **extra,
):
    return {
        "id": id,
        "files": [file_name],
        "dataset": dataset,
        "input_type": input_type,
        "true_class": true_class,
        "true_year": true_year,
        "accepted_years": list(accepted),
        **extra,
    }


def write_manifest(folder, items):
    path = folder / "manifest.jsonl"
    path.write_text("\n".join(json.dumps(i) for i in items) + "\n")
    return path


@pytest.fixture
def manifest(tmp_path):
    return write_manifest(
        tmp_path,
        [
            item("a", "noa2024.pdf"),  # good -> should pass, passes
            item("b", "noa2021.pdf", true_year=2021),  # wrong year -> should warn, warns
            item("c", "t4.pdf", true_class="other_cra", true_year=None, dataset="hard_negative"),
            item(
                "d", "noa2024.pdf", true_year=2023, tags=["confuser:date_issued"]
            ),  # reads wrong year
        ],
    )


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------


def test_should_pass_needs_class_year_pages_and_readability():
    good = ManifestItem(**item("x", "f.pdf"))
    assert should_pass(good)
    assert not should_pass(ManifestItem(**item("x", "f.pdf", true_year=2021)))
    assert not should_pass(ManifestItem(**item("x", "f.pdf", true_complete=False)))
    assert not should_pass(ManifestItem(**item("x", "f.pdf", true_readable=False)))
    assert not should_pass(ManifestItem(**item("x", "f.pdf", true_class="other", true_year=None)))


def test_duplicate_ids_are_rejected(tmp_path):
    path = write_manifest(tmp_path, [item("a", "noa2024.pdf"), item("a", "noa2024.pdf")])
    with pytest.raises(ValueError, match="duplicate id"):
        load_manifest(path)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def test_run_writes_one_row_per_item(manifest, tmp_path):
    out = tmp_path / "results.jsonl"
    rows = run_evaluation(FakeVerifier(), manifest, out, log=lambda m: None)
    assert len(rows) == 4
    assert len(load_rows(out)) == 4
    first = load_rows(out)[0]
    assert first["backend_info"] == {"backend": "fake", "model": "none"}  # recorded on every row


def test_restart_skips_finished_items(manifest, tmp_path):
    out = tmp_path / "results.jsonl"
    run_evaluation(FakeVerifier(), manifest, out, limit=2, log=lambda m: None)

    second = FakeVerifier()
    rows = run_evaluation(second, manifest, out, log=lambda m: None)
    assert second.calls == 2  # only the two unfinished items ran
    assert sorted(r["item_id"] for r in rows) == ["a", "b", "c", "d"]
    assert len(load_rows(out)) == 4  # no duplicates on disk


def test_half_written_last_line_is_dropped_and_rerun(manifest, tmp_path):
    out = tmp_path / "results.jsonl"
    run_evaluation(FakeVerifier(), manifest, out, limit=2, log=lambda m: None)
    with open(out, "a") as f:
        f.write('{"item_id": "c", "resu')  # killed mid-write

    second = FakeVerifier()
    run_evaluation(second, manifest, out, log=lambda m: None)
    assert second.calls == 2
    assert len(load_rows(out)) == 4


def test_crashing_checker_is_recorded_not_raised(tmp_path):
    path = write_manifest(tmp_path, [item("a", "crash.pdf")])
    rows = run_evaluation(FakeVerifier(), path, tmp_path / "r.jsonl", log=lambda m: None)
    assert rows[0]["result"]["issues"] == ["check_failed"]
    assert rows[0]["applicant_warned"] is False


def test_parallel_workers_give_the_same_rows(manifest, tmp_path):
    rows = run_evaluation(
        FakeVerifier(), manifest, tmp_path / "r.jsonl", workers=4, log=lambda m: None
    )
    assert sorted(r["item_id"] for r in rows) == ["a", "b", "c", "d"]


def test_filters(manifest, tmp_path):
    rows = run_evaluation(
        FakeVerifier(),
        manifest,
        tmp_path / "r.jsonl",
        datasets=["hard_negative"],
        log=lambda m: None,
    )
    assert [r["item_id"] for r in rows] == ["c"]


# --- Guardrails for the real held-out set ---


def test_real_and_synthetic_are_never_mixed(tmp_path):
    path = write_manifest(
        tmp_path, [item("a", "noa2024.pdf"), item("b", "noa2024.pdf", dataset="real")]
    )
    with pytest.raises(ValueError, match="never"):
        run_evaluation(FakeVerifier(), path, None, aggregate_only=True, log=lambda m: None)


def test_real_set_requires_aggregate_only(tmp_path):
    path = write_manifest(tmp_path, [item("a", "noa2024.pdf", dataset="real")])
    with pytest.raises(ValueError, match="aggregate-only"):
        run_evaluation(FakeVerifier(), path, tmp_path / "r.jsonl", log=lambda m: None)


def test_aggregate_only_writes_nothing_per_item(tmp_path):
    path = write_manifest(tmp_path, [item("a", "noa2024.pdf", dataset="real")])
    logged = []
    rows = run_evaluation(FakeVerifier(), path, None, aggregate_only=True, log=logged.append)
    assert len(rows) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["manifest.jsonl"]  # no results file
    assert not any("noa2024" in message or "a:" in message for message in logged)

    report = build_report(rows, "real")
    assert " of " in report and "%" not in report  # counts only


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def test_upper_bound_matches_the_150_item_rule_of_thumb():
    # 0 errors in 150 items: the true rate could still be about 2%.
    assert upper_bound_95(0, 150) == pytest.approx(0.0198, abs=0.0005)


def test_upper_bound_edge_cases():
    assert upper_bound_95(0, 0) is None
    assert upper_bound_95(5, 5) == 1.0
    assert 0.01 < upper_bound_95(1, 100) < 0.06
    assert upper_bound_95(0, 1000) < upper_bound_95(0, 100)  # more data, tighter bound


def test_percentile_nearest_rank():
    assert percentile([], 0.95) is None
    assert percentile([5], 0.95) == 5
    assert percentile(list(range(1, 101)), 0.95) == 95


def test_summary_counts(manifest, tmp_path):
    rows = run_evaluation(FakeVerifier(), manifest, tmp_path / "r.jsonl", log=lambda m: None)
    summary = summarize(rows)

    # Should pass: only "a". It wasn't warned -> 0 false rejections out of 1.
    assert (summary.false_rejections.errors, summary.false_rejections.total) == (0, 1)
    # Should warn: b (wrong year), c (T4), d (true year 2023 not accepted). All warned except d:
    # the fake reads 2024 from d's file name, so d slips through -> 1 miss out of 3.
    assert (summary.misses.errors, summary.misses.total) == (1, 3)
    # Year accuracy over NOAs with a known year: a, b right; d wrong -> 1 error out of 3.
    assert (summary.year_errors.errors, summary.year_errors.total) == (1, 3)
    assert (summary.confuser_year_errors.errors, summary.confuser_year_errors.total) == (1, 1)


def test_compare_counts_agreement(manifest, tmp_path):
    from lintel.evaluation.metrics import compare_runs

    rows = run_evaluation(FakeVerifier(), manifest, tmp_path / "r.jsonl", log=lambda m: None)
    flipped = [
        dict(r, applicant_warned=not r["applicant_warned"]) if r["item_id"] == "a" else r
        for r in rows
    ]
    report = compare_runs(rows, flipped, "fake", "flipped")
    assert "Items checked by both: 4" in report
    assert "| They disagree | 1 |" in report


def result_row(item_id, true_class, found, dataset="hard_negative", tags=()):
    """A result row as the runner writes it, with only what the type section reads."""
    return {
        "item_id": item_id,
        "dataset": dataset,
        "input_type": "photo",
        "should_pass": False,
        "applicant_warned": True,
        "true_class": true_class,
        "true_year": None,
        "tags": list(tags),
        "result": {"document_class": found, "issues": [], "latency_ms": 100},
    }


def test_report_counts_type_errors_by_kind():
    rows = [
        result_row("agency-letter-0001", "other", "noa"),  # fooled: called an NOA
        result_row("agency-letter-0002", "other", "other"),
        result_row("t4-0003", "other_cra", "unreadable"),  # warned, but with the wrong message
        result_row("positive-0004", "noa", "reassessment"),  # same family: right
        result_row("positive-0005", "noa", "other", tags=["degraded:blur"]),  # left out
    ]
    report = build_report(rows, "test")

    assert "| agency-letter | 1/2 = 50.0%" in report
    assert "| noa ×1 |" in report
    assert "| t4 | 1/1 = 100.0%" in report
    assert "| unreadable ×1 |" in report
    assert "| positive | 0/1 = 0.0%" in report  # the degraded one isn't counted


def test_real_set_type_section_groups_by_class_not_item():
    rows = [
        result_row("r01", "other", "noa", dataset="real"),
        result_row("r02", "other", "other", dataset="real"),
    ]
    report = build_report(rows, "real")

    assert "| other | 1 of 2 |" in report
    assert "r01" not in report and "r02" not in report


def test_photos_manifest_lists_every_photo_as_a_non_noa(tmp_path):
    from lintel.evaluation.__main__ import main

    (tmp_path / "IMG-0001.jpg").write_bytes(b"\xff\xd8")
    (tmp_path / "cat.PNG").write_bytes(b"\x89PNG")
    (tmp_path / "notes.txt").write_text("not a photo")

    assert main(["photos-manifest", str(tmp_path)]) == 0
    items = load_manifest(tmp_path / "manifest.jsonl")

    assert [item.id for item in items] == ["everyday-IMG_0001", "everyday-cat"]
    assert all(item.true_class == DocumentClass.OTHER and not should_pass(item) for item in items)
    assert all(item.tags == ["everyday_photo"] for item in items)
