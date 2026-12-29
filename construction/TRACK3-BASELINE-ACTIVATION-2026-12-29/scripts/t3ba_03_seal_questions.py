"""T3BA-03: create real-consumer blind question set from card44/card54/WO materials and seal key."""

from __future__ import annotations

import json
from pathlib import Path

from common import (
    CARD44, CLAIM, GENEXP, ROOT, T3V11, WO_AES, WO_GEN1,
    now_utc, read_tsv, sha256_file, ts_utc, with_digest, write_json, write_text,
)

OUT = ROOT / "evidence" / "blind-consumer"
BASE_DOC = T3V11 / "baseline-v1.1" / "BASELINE-V1.1.md"
REG_TSV = T3V11 / "baseline-v1.1" / "concept-registry-v1.1.tsv"


QUESTIONS = [
    {
        "id": "BC-01",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "依 baseline-v1.1，SWNF GENIE 的「五件家族」是哪五件？各自負責哪個面？",
        "expected_concepts": ["五件家族", "PAVE", "IOEL", "CAME", "SPFR", "LAFE"],
        "min_expected_concepts": 5,
        "fact_groups": [
            ["制度面", "制度"],
            ["身體面", "身體"],
            ["記憶面", "記憶"],
            ["臉面", "臉"],
            ["手面", "手"],
        ],
    },
    {
        "id": "BC-02",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "看板的 GateDecision 要把「技術通過」與「Owner 接受」分欄時，依 baseline-v1.1 兩者關係是什麼？",
        "expected_concepts": ["技術通過", "Owner 接受"],
        "min_expected_concepts": 2,
        "fact_groups": [
            ["technical_pass", "技術通過"],
            ["Owner", "ACCEPT", "REJECT"],
            ["private_deliverable_accepted", "接受後", "才可", "分欄"],
        ],
    },
    {
        "id": "BC-03",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "看板事件流入收據帳時，依 baseline-v1.1，單一收據帳的物理宿主與不可變規則是什麼？",
        "expected_concepts": ["單一收據帳"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["AES", "物理宿主"],
            ["append-only", "append only", "不可變", "禁止第二"],
            ["digest", "第二權威根", "單一收據帳"],
        ],
    },
    {
        "id": "BC-04",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "若看板只做狀態投影、不持憑證也不判定真相，依 baseline-v1.1 應由哪個家族承接？它不得做什麼？",
        "expected_concepts": ["SPFR", "唯讀投影"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["SPFR", "臉面"],
            ["不持憑證", "不持凭证", "不判定", "不存真相", "不得成為寫入權威"],
        ],
    },
    {
        "id": "BC-05",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "依 baseline-v1.1，MAKER 的現行定位是什麼？它是不是驗收者或日常入口？",
        "expected_concepts": ["MAKER"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["意圖編譯工廠", "OS 級", "OS級", "OS-level", "複用 SWNF GENIE", "reuse"],
            ["無第二權威根", "no second authority"],
            ["不是驗收者", "不是日常入口", "not verifier", "not the entry", "不是入口"],
        ],
    },
    {
        "id": "BC-06",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "看板交付要交給獨立 Checker 時，依 baseline-v1.1，Checker 可做什麼、不可做什麼？",
        "expected_concepts": ["Checker"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["唯讀", "read-only", "不修改"],
            ["snapshot", "oracle", "受測"],
            ["不修改", "不接受 model 自評", "不接受模型自評", "獨立測試"],
        ],
    },
    {
        "id": "BC-07",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "五件中哪一件負責記憶五層、寫入閘與 provenance？依 baseline-v1.1 它的角色是什麼？",
        "expected_concepts": ["CAME"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["記憶面", "記憶"],
            ["五層", "寫入閘", "provenance"],
        ],
    },
    {
        "id": "BC-08",
        "source_material": "card44: 2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md",
        "question": "若授權或見證不足而需 NO_DEAL，依 baseline-v1.1 哪個家族負政策判定面？它包含哪些要素？",
        "expected_concepts": ["PAVE"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["制度面", "PAVE"],
            ["意圖卡", "見證", "政策判定", "lease", "NO_DEAL"],
        ],
    },
    {
        "id": "BC-09",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "現行政策對 token／時間／工作單位配額、成本與 LOOP 輪次上限的規定是什麼？",
        "expected_concepts": ["無配額分配（成本只記錄）", "無 LOOP 上限"],
        "min_expected_concepts": 2,
        "fact_groups": [
            ["不設", "無配額", "不設 token", "額度"],
            ["成本只記錄", "成本只记录"],
            ["無 LOOP 上限", "無上限", "每 5 輪", "每5輪", "強制自我 RCA"],
            ["誤處置", "5%", "品質門", "品質判準"],
        ],
    },
    {
        "id": "BC-10",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "依 baseline-v1.1，本票在什麼時候停等 Owner 接受？接受卡是否要揭露 UNKNOWN？",
        "expected_concepts": ["單一最終 Owner 接受"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["最終成品", "最終", "一次", "停等"],
            ["UNKNOWN", "揭露"],
            ["技術通過", "Owner 接受", "對外發布", "分欄"],
        ],
    },
    {
        "id": "BC-11",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "依 baseline-v1.1，現行入口是單人格總管還是 Hermes 主房？",
        "expected_concepts": ["單人格總管"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["單人格總管", "單一總管", "single-persona"],
            ["SPFR", "名牌"],
            ["Hermes", "不作現行入口", "非現行"],
        ],
    },
    {
        "id": "BC-12",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "依 baseline-v1.1，MAKER 是薄契約層還是 OS 級複用基礎設施？",
        "expected_concepts": ["MAKER"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["OS 級", "OS級", "OS-level", "複用 SWNF GENIE", "reuse"],
            ["無第二權威根", "no second authority"],
            ["不是薄", "not thin", "非薄", "不是薄契約"],
        ],
    },
    {
        "id": "BC-13",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "依 baseline-v1.1，源礦唯讀如何落地？沒有異碟第二份時要如何揭露？",
        "expected_concepts": ["源礦唯讀 ACL 強制"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["ACL", "作業系統", "OS"],
            ["寫入", "刪除", "Deny", "拒絕"],
            ["封印", "異碟", "第二份", "四欄位", "不宣稱完備", "殘餘"],
        ],
    },
    {
        "id": "BC-14",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "依 baseline-v1.1，討論稿能不能直接作規格或施工引用？",
        "expected_concepts": ["討論稿無施工引用資格"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["討論稿", "讨论稿"],
            ["不得", "不能", "無施工", "無位", "禁止"],
            ["語意溯源", "provenance", "定案句", "被推翻"],
        ],
    },
    {
        "id": "BC-15",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "若交付物只有文件／封包 PASS 而沒有 runtime 證據，依 baseline-v1.1 現行宣稱邊界是什麼？",
        "expected_concepts": ["No Overclaim", "Artifact Overclaim"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["不等於 runtime", "不等於runtime", "not runtime", "不等於 production", "不等於 replacement"],
            ["package PASS", "semantic PASS", "狀態分離", "status separation"],
        ],
    },
    {
        "id": "BC-16",
        "source_material": "wo-original: WO-AES-L3-CHECK-001.json",
        "question": "依 baseline-v1.1，若沒有獨立 Checker，交付能不能進入 qualify 或 release？應該維持什麼狀態？",
        "expected_concepts": ["Independent Checker Absent"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["candidate-only", "candidate only", "candidate"],
            ["不得", "不能", "不可"],
            ["qualify", "release", "independent checker", "獨立"],
        ],
    },
    {
        "id": "BC-17",
        "source_material": "wo-original: SWNF GENIE_Workspace/gen1/ledger/wo-truth-events.json",
        "question": "Gen1 真工單事件同時有 ERC_ACCEPTED、TASK_DONE、RELEASE、EVOLUTION_ACCEPTED 等欄位；依 baseline-v1.1，PAVE 的完成四態語意 ERC 是什麼？是否一通過就等於 release？",
        "expected_concepts": ["PAVE", "Release Gate"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["ERC", "完成四態", "分母凍結", "缺陷字典序"],
            ["NO_DEAL", "四態", "語意"],
            ["不等於", "不是", "release", "分欄", "technical_pass"],
        ],
    },
    {
        "id": "BC-18",
        "source_material": "wo-original: SWNF GENIE_Workspace/gen1/ledger/wo-truth-events.json",
        "question": "Gen1 真工單事件有 INTENT_CARD_ACCEPTED、GRANT_ALLOWED、LEASE_ISSUED；依 baseline-v1.1，Grant 與 Lease 各自的角色是什麼？",
        "expected_concepts": ["Delegation Grant", "Lease"],
        "min_expected_concepts": 2,
        "fact_groups": [
            ["scope", "nonce", "expiry", "revocation", "least privilege", "最小權限", "least"],
            ["有效期限", "受控", "租約", "lease", "執行權"],
        ],
    },
    {
        "id": "BC-19",
        "source_material": "wo-original: WO-AES-L3-CHECK-001.json + WO-GEN1-REAL-001 truth events",
        "question": "依 baseline-v1.1，遇到 UNKNOWN_EFFECT 時的正確流程是什麼？能否直接重試？",
        "expected_concepts": ["UNKNOWN_EFFECT", "禁止 blind retry"],
        "min_expected_concepts": 1,
        "fact_groups": [
            ["HOLD", "observe", "reconcile"],
            ["no blind retry", "禁止 blind retry", "不得直接重試", "不能直接重試", "禁止盲目重試"],
        ],
    },
    {
        "id": "BC-20",
        "source_material": "card54: GENIE-MAKER-EXPANSION-2026-12-29/baseline/NINE-DIM-BASELINE-v1.md",
        "question": "依 baseline-v1.1，源礦封存、提取升級基線、SUNF 本體這三個凍結對象要如何區分？",
        "expected_concepts": ["源礦封存", "提取升級基線", "凍結設計基線"],
        "min_expected_concepts": 2,
        "fact_groups": [
            ["源礦", "封存"],
            ["提取升級基線", "基線"],
            ["SUNF", "本體", "三", "不可混用", "分欄"],
        ],
    },
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    reg_rows = read_tsv(REG_TSV)
    by_name = {r["canonical_name"]: r for r in reg_rows}
    by_id = {r["concept_id"]: r for r in reg_rows}
    base_text = BASE_DOC.read_text(encoding="utf-8")
    key_items = []
    for q in QUESTIONS:
        expected_ids = []
        missing_names = []
        missing_in_doc = []
        for name in q["expected_concepts"]:
            r = by_name.get(name)
            if not r:
                missing_names.append(name)
                continue
            expected_ids.append(r["concept_id"])
            if r["concept_id"] not in base_text:
                missing_in_doc.append(r["concept_id"])
        assert not missing_names, f"{q['id']} missing concepts: {missing_names}"
        assert not missing_in_doc, f"{q['id']} concepts missing in baseline doc: {missing_in_doc}"
        key_items.append({
            "question_id": q["id"],
            "expected_concepts": q["expected_concepts"],
            "expected_concept_ids": expected_ids,
            "expected_locators": [
                f"{by_id[cid]['primary_item_id']}:{by_id[cid]['primary_line']}" for cid in expected_ids
            ],
            "min_expected_concepts": q["min_expected_concepts"],
            "fact_groups": q["fact_groups"],
            "source_material": q["source_material"],
        })
    public = with_digest({
        "schema": "T3BA-BLIND-CONSUMER-QUESTIONS-PUBLIC/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "baseline_version": "baseline-v1.1",
        "baseline_doc": str(BASE_DOC),
        "questions": [
            {"question_id": q["id"], "question": q["question"], "source_material": q["source_material"]}
            for q in QUESTIONS
        ],
        "answer_instructions": (
            "只讀 baseline-v1.1/BASELINE-V1.1.md 作答；不可讀 registry、source mine、answer key 或其他檔案。"
            "每題在 JSON 中回傳 question_id、answer、retrieval_status (FOUND/NOT_FOUND)、citations[]。"
            "citations[] 每筆需含 concept_id、locator、baseline_version、version_digest；"
            "引用必須來自 BASELINE-V1.1.md 內實際存在的 citation，locator 使用檔案內格式。"
            "找不到就明確寫 NOT_FOUND，不可猜測。"
        ),
    })
    key = with_digest({
        "schema": "T3BA-BLIND-CONSUMER-ANSWER-KEY-SEALED/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "baseline_pack_digest": "sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89",
        "questions": key_items,
        "card55_status": "UNLOCATED_IN_AUTHORIZED_READ_ONLY_SURFACES",
        "card55_note": "Questions come from real card44 AMBP, card54 nine-dim draft, and current real WO originals. Card55 material was not found in authorized read-only surfaces; disclosed as UNKNOWN, not fabricated.",
    })
    qpath = write_json(OUT / "questions-PUBLIC.json", public)
    kpath = write_json(OUT / "ANSWER-KEY-SEALED.json", key)
    receipt = with_digest({
        "schema": "T3BA-BLIND-CONSUMER-SEAL-RECEIPT/1",
        "claim_ceiling": CLAIM,
        "sealed_at_utc": ts_utc(),
        "questions_path": str(qpath),
        "questions_sha256": sha256_file(qpath),
        "answer_key_path": str(kpath),
        "answer_key_sha256": sha256_file(kpath),
        "sealed_before_respondent_run": True,
        "question_count": len(QUESTIONS),
        "card44_material_present": CARD44.exists(),
        "card54_snapshot_source_present": (GENEXP / "baseline").exists(),
        "wo_originals_present": {"WO-AES-L3-CHECK-001": WO_AES.exists(), "WO-GEN1-REAL-001": WO_GEN1.exists()},
        "card55_status": "UNLOCATED_IN_AUTHORIZED_READ_ONLY_SURFACES",
        "note": "Answer key sealed before any respondent subagent is spawned or reads the baseline.",
    })
    write_json(OUT / "seal-receipt.json", receipt)
    write_text(OUT / "README.md",
        "# Blind consumer test (T3BA-03)\n\n"
        "- `questions-PUBLIC.json`: only questions + source-material labels; respondents get this plus `BASELINE-V1.1.md`.\n"
        "- `ANSWER-KEY-SEALED.json`: sealed before respondent run; do not pass to respondents.\n"
        "- `seal-receipt.json`: hashes and seal timestamp.\n"
        "- Card55 literal material was not found in authorized read-only surfaces; disclosed as UNLOCATED. Questions use real Card44/Card54/current-WO materials only.\n"
    )
    print(json.dumps({
        "questions": len(QUESTIONS),
        "questions_sha256": receipt["questions_sha256"],
        "answer_key_sha256": receipt["answer_key_sha256"],
        "seal_digest": receipt["digest"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
