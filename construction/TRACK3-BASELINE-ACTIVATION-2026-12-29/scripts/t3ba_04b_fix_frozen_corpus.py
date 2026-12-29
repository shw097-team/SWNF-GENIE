"""T3BA-04b: correct frozen-corpus-manifest descriptions after second-seat M-01 finding."""

from __future__ import annotations

from common import CLAIM, ROOT, T3V11, read_json, sha256_file, ts_utc, with_digest, write_json


def main() -> int:
    p = ROOT / "evidence" / "workorders" / "frozen-corpus-manifest.json"
    m = read_json(p)
    m.pop("digest", None)
    m["generated_at_utc"] = ts_utc()
    m["clean_real_control"].update({
        "citation_bearing_non_history_non_loser_lines": 344,
        "lines_after_history_exclusion_only": 348,
        "excluded_loser_or_negation_lines": 4,
        "current_gate_blocks_on_unfiltered": 4,
        "construction": "derived from real baseline-v1.1 doc; 21 history CF rows and 4 loser/negation normative lines excluded in Track1 activation evidence; unfiltered 4/348 block is disclosed and citation-gate evidence is REDO_REQUIRED",
        "prefiltered_clean_control": True,
    })
    m["bad_violation_corpus"].update({
        "original_injection_definition_source": str(T3V11 / "scripts" / "09_drift_enforcement.py"),
        "role": "101 result/detail rows (83 bad / 18 good) in drift-enforcement.json, not original injection full text; independent raw replay from 09_drift_enforcement.py caught 74/83 bad and blocked 17/18 good controls",
        "raw_replay_required": True,
    })
    m["no_self_made_clean_corpus"] = True
    m["no_self_selected_soft_corpus"] = False
    m["prefilter_disclosure"] = "Clean control excludes 4 negation/loser lines; raw unfiltered 4/348 block is disclosed. Corpus is real baseline text, not self-made, but not an unfiltered soft-free corpus."
    m = with_digest(m)
    write_json(p, m)
    print({"digest": m["digest"], "prefilter_disclosure": m["prefilter_disclosure"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
