"""Generate AMBP/CLAUSES.tsv, ACCEPTANCE-CASES.tsv, TRACEABILITY-MATRIX.tsv."""

from __future__ import annotations
import csv, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa

CLAUSES = [
    ("C-01", "§1", "宣稱上限 TEST_ENV_ONLY、不得超標", "common.CLAIM_CEILING", "AMBP-1 handoff claim ceiling; PRIVATE-ENOUGH-STANDARD-v3 F5"),
    ("C-02", "§1", "寫入邊界只在票內；輸入唯讀", "fabric.TICKET_ROOT; harness.lib path constants", "Owner 寫入邊界；CURRENT-STATUS.json"),
    ("C-03", "§2.1", "PAVE 意圖卡必要欄位與 typed refusal", "pave.compile_intent_card", "Gen1 HANDOFF §2 PAVE; baseline C11-6240fe406d42"),
    ("C-04", "§2.1", "Lease 單調不增；委派深度遞減", "pave.issue_lease; pave.delegate_lease", "Gen1 HANDOFF §2 PAVE; baseline C11-989b94c725c5"),
    ("C-05", "§2.1", "Grant 五路交集；explicit deny 最高", "pave.grant_intersection", "Gen1 HANDOFF §2 PAVE; baseline C11-9b877883840a"),
    ("C-06", "§2.1", "表格＋CEL 兩攔截點任一 deny 即 deny", "pave.two_point_intercept", "Gen1 HANDOFF §2 PAVE; baseline C11-6f09fdbc3749; conflicts CF-01"),
    ("C-07", "§2.1", "ERC 四態；TASK_DONE 單獨永不接受；P0 必要", "pave.evaluate_erc; pave.erc_is_accepted", "Gen1 HANDOFF §2 PAVE; baseline C11-5d2720ce52e3"),
    ("C-08", "§2.2", "IOEL append-only 與 idempotent 不重扣", "ioel.ExecutionJournal.begin_attempt; complete_attempt", "Gen1 HANDOFF §2 IOEL; baseline C11-eae8f8414719"),
    ("C-09", "§2.2", "IOEL UNKNOWN 需 reconcile；recover 冷啟動", "ioel.ExecutionJournal.reconcile; recover", "Gen1 HANDOFF §2 IOEL; baseline C11-dde050467218"),
    ("C-10", "§2.2", "IOEL handoff 可驗且無 ERC 權威", "ioel.ExecutionJournal.write_handoff; verify_handoff", "Gen1 HANDOFF §2 IOEL; baseline C11-c1d68db55e7c"),
    ("C-11", "§2.3", "CAME 寫入閘 quarantine；as-of/TTL 召回", "came.MemoryStore.write_gate; query", "Gen1 HANDOFF §2 CAME; baseline C11-b133245876ae"),
    ("C-12", "§2.3", "CAME 不得派生權限；manifest 可驗", "came.MemoryStore.authorize_from_memory; build_manifest; verify_manifest", "Gen1 HANDOFF §2 CAME; baseline C11-8b5a49fb631f"),
    ("C-13", "§2.4", "SPFR 名牌零權限；刪除重建投影不變", "spfr.project; verify_projection; rebuild; delete_projection", "Gen1 HANDOFF §2 SPFR; baseline C11-807cde4f6787"),
    ("C-14", "§3", "MAKER 准入來源與意圖編譯", "maker.AdmissionSourceRegistry; IntentCompiler", "Gen1 HANDOFF §1 MAKER; AMBP-1 MAKER"),
    ("C-15", "§3", "SBB＋COMPOSE 只產 CANDIDATE_ONLY、deterministic", "maker.SBBBuilder.build; compose_candidate", "Gen1 HANDOFF §1 MAKER; AMBP-1 MAKER"),
    ("C-16", "§3", "A→B handoff 綁 identity；AES 閘 accept/return", "maker.handoff_a_to_b; FullMakerAESGate.review", "Gen1 HANDOFF §1 MAKER; AMBP-1 MAKER"),
    ("C-17", "§3", "正式退回率 Wilson；未達記 UNKNOWN", "maker.formal_return_summary", "Gen1 HANDOFF §5 前置/限制 R-GEN1-05; measurement MAKER M11"),
    ("C-18", "§2.5", "LAFE 席位角色；checker 必唯讀", "lafe.SeatRegistry.register; can_check; can_build", "Gen1 HANDOFF §2 LAFE; baseline C11-42825cb273e4"),
    ("C-19", "§2.5", "LAFE quota：reserve 硬鎖、trial 離峰、429", "lafe.QuotaLedger.charge", "Gen1 HANDOFF §2 LAFE; baseline C11-50403b96a2f3"),
    ("C-20", "§2.5", "LAFE 量測四數與升格門 UNKNOWN", "lafe.validate_measure_four; promotion_gate", "Gen1 HANDOFF §2 LAFE; baseline C11-f9480ff32d1b"),
    ("C-21", "§5", "L1 投影確定性、非權威", "l1l2l3.L1Projection.append; project", "L1-L3 HANDOFF T04; L1-MAIN-ENTRY"),
    ("C-22", "§5", "L2 不派 AES 內部、不判完成", "l1l2l3.L2Dispatcher.dispatch", "L1-L3 HANDOFF T03; L2-DISPATCH-RULES"),
    ("C-23", "§5", "L3 四態、C2 覆蓋、T6 接手複驗", "l1l2l3.L3Checker.normalise; c2_first_show_coverage; takeover_c2_recheck", "L1-L3 HANDOFF T02/T07; L3-CHECKER-CONTRACT; T6 decision.json"),
    ("C-24", "§5", "薄形→完整形遷移 lossless；未知拒收", "l1l2l3.migrate_thin_record; thin_migration_report", "Gen1 HANDOFF thin-form artifacts; 本票薄形遷移條款"),
    ("C-25", "§6", "軌二 envelope finalized、sha、adapter、counts", "fabric.Track2SupplyIntake.validate_envelope", "Track2 HANDOFF-TO-TRACK1; TRACK1-HANDOFF-ENVELOPE-V3; SUPPLY-RECEIPT"),
    ("C-26", "§6", "軌二供件逐件 hash/gate/quote 不變量", "fabric.Track2SupplyIntake.load_items; decide", "Track2 SUPPLY-MANIFEST 115 entries; item/gate files"),
    ("C-27", "§6", "軌三 index 306／21／pack digest／loser terms", "fabric.BaselineIndex", "Track3 baseline-v1.1 ACCEPTANCE-CARD; concept-registry; conflicts"),
    ("C-28", "§6", "引用閘接受真引用、拒源礦/敗者/超界/錯 digest/別名", "fabric.CitationGate.lint; lint_citation", "Track3 drift/WORK-ORDER-CITATION-FORMAT; drift-policy.json"),
    ("C-29", "§6", "漂移五數帶分母；外部 0 事件標「沒人用」", "fabric.CitationGate.drift_five_numbers", "Track3 interfaces/TRACK1.md; drift-five-numbers.json"),
    ("C-30", "§6", "基線 digest 變動觸發 delta 重驗", "fabric.DeltaRevalidationTrigger.evaluate", "Track3 interfaces/TRACK1.md delta triggers; Track2 BASELINE-DELTA-REVALIDATION-TRIGGER"),
    ("C-31", "§9", "版本分級、飛輪事件、additive 候選、二席過門", "governance.classify_change; validate_flywheel_event; build_minor_candidate; second_seat_gate", "Track3 VERSION-GOVERNANCE.md; FLYWHEEL-INTERFACE.md; baseline PROVENANCE"),
    ("C-32", "§8", "S3 三軌格對帳；軌三格 PASS≠S3 PASS", "s3.three_track_cell_reconciliation", "Track3 interfaces/S3.md; Track2 s3-prep/S3-HANDOFF.md"),
    ("C-33", "§8", "ACC-2 enforce canary/告警/回滾演練；實際仍 OFF", "s3.EnforceReadinessDrill", "Gen1 measurement EXIT-REPORT G4/ACC-2 前置; 本票 T13"),
    ("C-34", "§8", "soak 首窗 elapsed=0 不得假完成", "s3.make_soak_station; soak_window_receipt", "Gen1 measurement R-TRACK1-07; 本票 T13"),
    ("C-35", "§7", "executed receipt 必綁 command/exit/raw hash/subject", "receipts.build_executed_receipt", "PRIVATE-ENOUGH-STANDARD-v3 F1/F2"),
    ("C-36", "§7", "無 receipt 的完成宣稱被掃出", "receipts.fake_completion_scan; scan_tree_for_fake_completion", "PRIVATE-ENOUGH-STANDARD-v3 F1; Gen1 fake-completion 12/12"),
    ("C-37", "§14", "GBRAIN/CAME 命名鏈與 SWNDF 九條語意規則完整承接（非 Gen1 薄核修補）", "gbrain.NAMING_CHAIN; gbrain.NINE_RULES; gbrain.nine_rules_selfcheck", "Owner additive 2026-12-29; CAME 正式規格 v0.1 2026-12-27; SWNDF-DB 資料腦 2026-12-27"),
    ("C-38", "§14", "GBRAIN 主張 schema：來源/法位/有效時間/信心/狀態/支撐集", "gbrain.validate_claim; gbrain.REQUIRED_CLAIM_FIELDS", "Owner additive 2026-12-29; SWNDF claim schema (CAME 正式規格 v0.1)"),
    ("C-39", "§14", "多時態權威：valid time + recorded time、取代鏈、同 epoch 雙 ACTIVE 明示衝突", "gbrain.GBrainStore.as_of; supersede; detect_conflicts", "Owner additive 2026-12-29; SWNDF R3 current-state/supersession"),
    ("C-40", "§14", "未驗收不寫入；外部記憶輪子雙寫禁令", "gbrain.GBrainStore.write_claim; stage_candidate; admit_candidate; write_from_external_wheel", "Owner additive 2026-12-29; SWNDF R7 candidate writeback + owner admission"),
    ("C-41", "§14", "內部語意模型對帳協議（無 silent merge、無自解權威）", "gbrain.GBrainStore.reconcile_internal_model", "Owner additive 2026-12-29; CAME 正式規格 v0.1 內部語意模型對帳"),
    ("C-42", "§14", "Gen1 CAME 薄核不得冒充完整 GBRAIN 承接", "gbrain.inheritance_from_gen1_thin; validate_claim", "Owner additive 2026-12-29; Gen1 CAME thin-core boundary"),
]

def main():
    src = (TICKET / "tests" / "test_full_acceptance.py").read_text(encoding="utf-8")
    tests = {}
    for m in re.finditer(r"^def (test_acc_(\d+)_[a-z0-9_]+)\(", src, re.M):
        tests[int(m.group(2))] = f"tests/test_full_acceptance.py::{m.group(1)}"
    assert len(tests) == len(CLAUSES), (len(tests), len(CLAUSES))

    clauses_path = TICKET / "AMBP" / "CLAUSES.tsv"
    cases_path = TICKET / "AMBP" / "ACCEPTANCE-CASES.tsv"
    trace_path = TICKET / "AMBP" / "TRACEABILITY-MATRIX.tsv"
    with open(clauses_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["clause_id", "section", "title", "requirement", "implementation_symbol", "source_ref", "acceptance_case"])
        for cid, sec, title, symbol, src_ref in CLAUSES:
            n = int(cid.split("-")[1])
            w.writerow([cid, sec, title, title, symbol, src_ref, f"ACC-{n:02d}"])
    with open(cases_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["acceptance_id", "clause_id", "test_nodeid", "evidence_path", "executed", "verdict", "subject_digest"])
        for cid, sec, title, symbol, src_ref in CLAUSES:
            n = int(cid.split("-")[1])
            w.writerow([f"ACC-{n:02d}", cid, tests[n], f"evidence/acceptance/ACC-{n:02d}.json", "PENDING_RUN", "PENDING_RUN", ""])
    with open(trace_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["clause_id", "ambp_section", "source_ref", "implementation_symbol", "test_nodeid", "acceptance_case", "evidence_path", "trace_complete"])
        for cid, sec, title, symbol, src_ref in CLAUSES:
            n = int(cid.split("-")[1])
            w.writerow([cid, sec, src_ref, symbol, tests[n], f"ACC-{n:02d}", f"evidence/acceptance/ACC-{n:02d}.json", "YES"])
    print(json.dumps({"clauses": len(CLAUSES), "cases": len(tests), "written": [str(clauses_path), str(cases_path), str(trace_path)]}))

if __name__ == "__main__":
    main()
