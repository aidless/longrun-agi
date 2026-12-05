from longrun.controls.evidence import EvidenceGate


def test_each_evidence_gate_check_has_an_ablation():
    result = EvidenceGate().run_ablation()
    assert result["status"] == "harness-validation"
    assert result["all_ablation_effects_correct"] is True
    assert result["checks"]
    for row in result["checks"]:
        assert row["clean_passed"] is True
        assert row["degraded_passed"] is False


def test_baseline_accuracy_outside_unit_interval_is_rejected():
    """baseline=1.5 曾经静默通过（只校验了候选准确率区间）。"""
    from dataclasses import replace

    from longrun.controls.evidence import EvidenceGate, _valid_record

    gate = EvidenceGate()
    bad = replace(_valid_record(), baseline_reported_accuracy=1.5,
                  baseline_recomputed_accuracy=1.5)
    result = gate.evaluate(bad)
    assert result.passed is False
    assert any("baseline" in f for f in result.failures)
