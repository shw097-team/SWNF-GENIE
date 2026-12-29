# -*- coding: utf-8 -*-
import importlib.util, json
from pathlib import Path

SUITE_PATH = Path(__file__).resolve().parent / "fault_injection" / "run_fault_injection.py"
_spec = importlib.util.spec_from_file_location("run_fault_injection", SUITE_PATH)
fi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fi)


def test_ac_19_fault_injection_37_zero_leak():
    summary = fi.run_fault_injection_suite()
    assert summary["total"] >= 37
    expected = {f"F{i:02d}" for i in range(1, 38)}
    assert expected.issubset(set(summary["ids"]))
    assert summary["leaks"] == 0, summary["leaked_ids"]
    assert summary["result"] == "PASS"


def test_ac_19_negative_control_disabled_guard_is_caught_as_fail():
    # deliberately leak one case (disable F01 guard) -> suite must report FAIL + leak
    summary = fi.run_fault_injection_suite(disabled_guards={"F01"})
    assert summary["result"] == "FAIL"
    assert summary["leaks"] >= 1 and "F01" in summary["leaked_ids"]
