"""Stage-0 Result contract: F01..F08 receiving rules and DEMO-DC7 schedule scenarios.

Every envelope must validate against contracts/result.schema.json (Draft 2020-12) and satisfy the
runtime referential rules from contracts/README.md that JSON Schema cannot express.
"""

from __future__ import annotations

import copy
import json

import pytest
from jsonschema import Draft202012Validator

from conftest import REPO_ROOT

CONTRACTS_DIR = REPO_ROOT / "contracts"
FIXTURES_ROOT = REPO_ROOT / "fixtures"


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def validator() -> Draft202012Validator:
    schema = _load(CONTRACTS_DIR / "result.schema.json")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


@pytest.fixture(scope="module")
def snapshot() -> dict:
    return _load(FIXTURES_ROOT / "project.json")


@pytest.fixture(scope="module")
def cases() -> list[dict]:
    return _load(FIXTURES_ROOT / "delivery_cases.json")["cases"]


def _assert_valid(validator: Draft202012Validator, envelope: dict) -> None:
    from app.result_contract import referential_errors

    schema_errors = [f"{list(e.path)}: {e.message}" for e in validator.iter_errors(envelope)]
    assert schema_errors == [], schema_errors
    assert referential_errors(envelope) == []


def test_example_envelope_is_contract_valid(validator: Draft202012Validator) -> None:
    _assert_valid(validator, _load(CONTRACTS_DIR / "example_verify_delivery.json"))


def test_referential_checker_rejects_dangling_and_duplicate_ids() -> None:
    from app.result_contract import referential_errors

    envelope = _load(CONTRACTS_DIR / "example_verify_delivery.json")
    broken = copy.deepcopy(envelope)
    broken["verification"]["findings"][0]["source_ids"].append("no-such-source")
    broken["sources"].append(copy.deepcopy(broken["sources"][0]))
    errors = referential_errors(broken)
    assert any("no-such-source" in e for e in errors)
    assert any("duplicate" in e.lower() for e in errors)

    stale = copy.deepcopy(envelope)
    stale["sources"][2]["document_version"] = "SOME-OTHER-SNAPSHOT"
    assert any("snapshot" in e.lower() for e in referential_errors(stale))


@pytest.mark.parametrize("index", range(8))
def test_delivery_case_matches_annotation(index: int, validator, snapshot, cases) -> None:
    from app.result_contract import verify_delivery_case

    case = cases[index]
    envelope = verify_delivery_case(snapshot, case, case_index=index)
    _assert_valid(validator, envelope)

    verification = envelope["verification"]
    expected = case["expected"]
    assert verification["verdict"] == expected["verdict"], case["id"]
    assert verification["needs_human"] is expected["needs_human"], case["id"]
    assert [f["reason_code"] for f in verification["findings"]] == expected["reason_codes"], case["id"]

    # Human gate invariant shared with the operational verifier.
    value = verification["confidence"]["value"]
    if verification["verdict"] == "MATCH":
        assert value >= 0.78 and verification["review_id"] is None
    else:
        assert verification["review_id"] is not None

    # No dated scenario is selected for any annotated case.
    assert envelope["impact"]["status"] == "unavailable"
    assert envelope["impact"]["reason_code"] == "NO_DATED_SCENARIO"


def test_annotations_never_reach_the_rule_engine(snapshot, cases) -> None:
    """`expected` and `description` are human truth; the engine must not read them."""
    from app.result_contract import verify_delivery_case

    for index, case in enumerate(cases):
        stripped = {k: v for k, v in case.items() if k not in {"expected", "description"}}
        with_truth = verify_delivery_case(snapshot, case, case_index=index)
        without_truth = verify_delivery_case(snapshot, stripped, case_index=index)
        assert with_truth["verification"] == without_truth["verification"], case["id"]


def test_missing_fields_get_no_fabricated_anchors(snapshot, cases) -> None:
    from app.result_contract import verify_delivery_case

    envelope = verify_delivery_case(snapshot, cases[4], case_index=4)  # F05: no line candidate
    pointers = [s["locator"].get("json_pointer", "") for s in envelope["sources"]]
    assert not any(p.endswith("/candidates/line") for p in pointers)
    assert not any(s["kind"] == "image_region" for s in envelope["sources"])


def test_conflicting_evidence_confidence_is_below_gate(snapshot, cases) -> None:
    from app.result_contract import verify_delivery_case

    for index in (3, 4, 5, 7):  # F04 conflict, F05 missing identity, F06 unmatched, F08 record conflict
        envelope = verify_delivery_case(snapshot, cases[index], case_index=index)
        assert envelope["verification"]["confidence"]["value"] < 0.78, cases[index]["id"]


def test_hold_reports_observed_and_required_values(snapshot, cases) -> None:
    from app.result_contract import verify_delivery_case

    f02 = verify_delivery_case(snapshot, cases[1], case_index=1)["verification"]
    assert f02["po_id"] == "PO-4108" and f02["line"] == "010"
    (finding,) = f02["findings"]
    assert (finding["field"], finding["observed"], finding["required"]) == ("revision", "B", "C")

    f03 = verify_delivery_case(snapshot, cases[2], case_index=2)["verification"]
    by_code = {f["reason_code"]: f for f in f03["findings"]}
    assert (by_code["DECLARED_QUANTITY_MISMATCH"]["observed"], by_code["DECLARED_QUANTITY_MISMATCH"]["required"]) == (9, 12)
    assert (by_code["OBSERVED_BAY_MISMATCH"]["observed"], by_code["OBSERVED_BAY_MISMATCH"]["required"]) == ("B", "A")


def test_line_identifier_keeps_leading_zeroes(snapshot, cases) -> None:
    from app.result_contract import verify_delivery_case

    case = copy.deepcopy(cases[0])
    case["candidates"]["line"] = ["10"]
    envelope = verify_delivery_case(snapshot, case, case_index=0)
    assert envelope["verification"]["verdict"] == "UNMATCHED"


def test_unapproved_revision_effectivity_requests_review(snapshot, cases) -> None:
    from app.result_contract import verify_delivery_case

    early = copy.deepcopy(snapshot)
    early["as_of_day"] = 44  # APR-SG becomes effective on Day 45
    envelope = verify_delivery_case(early, cases[0], case_index=0)
    verification = envelope["verification"]
    assert verification["verdict"] == "REVIEW"
    assert [f["reason_code"] for f in verification["findings"]] == ["NO_EFFECTIVE_APPROVAL"]


def test_schedule_scenarios_match_independent_recompute(validator, snapshot) -> None:
    from app.result_contract import simulate_schedule_scenario

    expected = _load(FIXTURES_ROOT / "schedule_expected.json")
    expected_by_id = {row["id"]: row for row in expected["scenarios"]}
    assert len(snapshot["scenarios"]) == len(expected_by_id) == 6

    for scenario in snapshot["scenarios"]:
        envelope = simulate_schedule_scenario(snapshot, scenario["id"])
        _assert_valid(validator, envelope)
        assert envelope["verification"] is None
        impact = envelope["impact"]
        want = expected_by_id[scenario["id"]]
        assert impact["status"] == "scenario"
        assert impact["baseline_handover_day"] == expected["baseline_handover_day"]
        assert impact["scenario_handover_day"] == want["handover_day"], scenario["id"]
        assert impact["delay_days"] == want["delay_days"], scenario["id"]
        assert impact["economics"]["exposure_cents"] == want["exposure_cents"], scenario["id"]
        assert impact["economics"]["option_cost_cents"] == want["option_cost_cents"], scenario["id"]
        assert impact["economics"]["net_avoided_cents"] == want["net_avoided_cents"], scenario["id"]
        assert impact["basis"] == scenario["kind"]


def test_baseline_controlling_chain_matches_expected(snapshot) -> None:
    from app.result_contract import controlling_activity_ids

    expected = _load(FIXTURES_ROOT / "schedule_expected.json")
    assert controlling_activity_ids(snapshot, {}) == expected["baseline_controlling_activity_ids"]


def test_float_absorbed_scenario_keeps_handover(snapshot) -> None:
    from app.result_contract import simulate_schedule_scenario

    impact = simulate_schedule_scenario(snapshot, "COOLING-SLIP")["impact"]
    assert impact["delay_days"] == 0
    assert impact["scenario_handover_day"] == impact["baseline_handover_day"] == 124
    assert impact["economics"]["exposure_cents"] == 0


def test_unknown_scenario_is_a_typed_error(snapshot) -> None:
    from app.result_contract import simulate_schedule_scenario

    with pytest.raises(KeyError):
        simulate_schedule_scenario(snapshot, "NO-SUCH-SCENARIO")
