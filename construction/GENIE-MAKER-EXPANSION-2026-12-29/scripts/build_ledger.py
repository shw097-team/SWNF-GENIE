#!/usr/bin/env python3
"""Build denominator freeze, row adjudication, dependency graph and batches."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "ledger"
LEDGER.mkdir(parents=True, exist_ok=True)
QUEUE = Path(
    r"C:\Projects\Agent_Workspace\AES_Workspace\CARD21-B-LEDGER-2026-12-29\queues\MAKER-INPUT-QUEUE.tsv"
)
BASELINE = json.loads((ROOT / "baseline" / "NINE-DIM-BASELINE-v1.json").read_text(encoding="utf-8"))
VALID_BASE_IDS = {e["id"] for e in BASELINE["entries"]}

with QUEUE.open("r", encoding="utf-8", newline="") as f:
    qrows = list(csv.DictReader(f, delimiter="\t"))

assert len(qrows) == 67
by_carrier = {r["carrier_id"]: r for r in qrows}

# Rejudged substantive queue items (29 of 66 active).
SUBSTANTIVE = {
    "C21-MK-001": {
        "base": ["ND-R5-003", "ND-R9-003"],
        "cluster": "CKRS-KB-U1",
        "batch": "BATCH-1",
        "fix": "設定授權 KB endpoint＋bearer-token-file/server ACL 收據；跑正負 connector probe；未配置即 NOT_CONFIGURED，不得拿 header fixture 充 production。",
        "deps": ["C21-MK-007", "C21-MK-057"],
        "reason": "現行 subject 仍無授權 production KB endpoint；為 full factory 研究/知識供給地基，維持實質批1。",
    },
    "C21-MK-002": {
        "base": ["ND-R9-003", "ND-R8-006"],
        "cluster": "CKRS-NATIVE",
        "batch": "BATCH-1",
        "fix": "以本票已啟用的原生子代理並行留下 host-native receipt；native-plan／Python fanout 只作 helper fixture，負測把 fixture 當 native PASS 必須拒絕。",
        "deps": [],
        "reason": "現行 subject 可用原生子代理，但 CKRS 尚未綁 per-session host receipt；屬全工廠並行地基。",
    },
    "C21-MK-004": {
        "base": ["ND-R5-003", "ND-R9-003"],
        "cluster": "CKRS-NATIVE",
        "batch": "BATCH-1",
        "fix": "以 bounded local runner 跑一個真 plan task，附 checkpoint/stop/resume receipt；明示 native_background=false，不冒充原生背景。",
        "deps": [],
        "reason": "local bounded runner 可用但 native background=false；列地基能力，不列已完成。",
    },
    "C21-MK-005": {
        "base": ["ND-R5-003", "ND-R9-004"],
        "cluster": "CKRS-KB-U1",
        "batch": "BATCH-1",
        "fix": "待 U1 allowlist 後跑所有 specialist branches；全 HIT 才准 COMPLETE，LIMITED/HIT 不足不得正 PASS；保留 negative/UNKNOWN。",
        "deps": ["C21-MK-007", "C21-MK-057"],
        "reason": "U1-dependent；現行無 real U1 HIT，維持實質批1但受 U1 gate。",
    },
    "C21-MK-006": {
        "base": ["ND-R5-003", "ND-R9-004"],
        "cluster": "CKRS-PARSER",
        "batch": "BATCH-1",
        "fix": "用真 PDF 與真 OOXML（DOCX/XLSX）各一件呼叫 parse-mature；保留頁／表格／cell locator 與 sha256；負測壞檔／缺件拒收。",
        "deps": [],
        "reason": "parse-mature 已配置但本普查未對真 PDF/OOXML 實跑；列地基。",
    },
    "C21-MK-007": {
        "base": ["ND-R5-003", "ND-R8-006"],
        "cluster": "CKRS-KB-U1",
        "batch": "BATCH-1",
        "fix": "配置 U1 allowlist/GET-only 並跑真 direct receipt；若 Owner 未給 endpoint 則明標 NOT_CONFIGURED；operator-fed 永遠不升 DIRECT。",
        "deps": [],
        "reason": "現行無 real U1 HIT；此列為 U1 系列地基。",
    },
    "C21-MK-008": {
        "base": ["ND-R7-004", "ND-R8-006"],
        "cluster": "CKRS-NATIVE",
        "batch": "BATCH-1",
        "fix": "逐 session 捕捉 native host receipt；native-plan、fanout fixture 分欄；負測缺 host receipt 的 native claim 拒收。",
        "deps": ["C21-MK-002"],
        "reason": "native subagents 已有，但 receipt/fixture 分離尚未落盤；列地基。",
    },
    "C21-MK-009": {
        "base": ["ND-R5-001", "ND-R9-003"],
        "cluster": "CKRS-PARSER",
        "batch": "BATCH-1",
        "fix": "對一個真輸入跑 RAW/STRUCTURE/ACL/EvidenceSpan persistent journal；產可重算 receipt；負測 ACL/路徑逃逸與缺 span 拒絕。",
        "deps": ["C21-MK-006"],
        "reason": "runtime present/tested，仍需真輸入與 persistent journal receipt；列地基。",
    },
    "C21-MK-010": {
        "base": ["ND-R7-004", "ND-R8-006"],
        "cluster": "CKRS-NATIVE",
        "batch": "BATCH-1",
        "fix": "對本票 artifact 真跑 evidence-verify/challenge/report-audit/manifest-build/verify；附 digest；負測錯 locator/tamper。",
        "deps": ["C21-MK-006", "C21-MK-009"],
        "reason": "工具已註冊且本票開始使用，仍待真收據與負測；列地基。",
    },
    "C21-MK-011": {
        "base": ["ND-R9-003", "ND-R7-002"],
        "cluster": "CKRS-NATIVE",
        "batch": "BATCH-1",
        "fix": "重算 CKRS runtime module SHA 與 plugin tree hash，對 pin 出 receipt；負測錯 hash/drift 拒收。",
        "deps": ["C21-MK-009"],
        "reason": "runtime identity 實際可讀，但需對現行 subject 綁 receipt；列地基。",
    },
    "C21-MK-012": {
        "base": ["ND-R5-001", "ND-R7-005"],
        "cluster": "AES-POLICY",
        "batch": "BATCH-1",
        "fix": "以 aes run/r23 run 跑真任務，捕捉 end-to-end PDP/PEP trace＋host receipt；每個 effect/claim 必標 decision id，缺 trace 即紅。",
        "deps": ["C21-MK-011"],
        "reason": "facade 存在但 live PDP/PEP 全鏈未證；列控制面地基。",
    },
    "C21-MK-013": {
        "base": ["ND-R5-001", "ND-R9-004"],
        "cluster": "AES-POLICY",
        "batch": "BATCH-1",
        "fix": "盤點 P2 14 commands 何者被單一入口自動呼叫；補必要接線與未呼叫負測；不得把 CLI 可達當自動化完成。",
        "deps": ["C21-MK-012"],
        "reason": "P2 管線可達但非每 action 自動引用；列地基接線。",
    },
    "C21-MK-014": {
        "base": ["ND-R5-001", "ND-R7-005", "ND-R8-003"],
        "cluster": "AES-POLICY",
        "batch": "BATCH-1",
        "fix": "建 effect/claim path 清單，逐路徑強制呼叫 policy engine；負測任一繞過即紅；explicit deny 勝。",
        "deps": ["C21-MK-012", "C21-MK-039"],
        "reason": "policy evaluator 可跑，但未證明為每個 effect/claim 的 PEP；列地基 guardrail。",
    },
    "C21-MK-039": {
        "base": ["ND-R5-001", "ND-R7-005"],
        "cluster": "AES-POLICY",
        "batch": "BATCH-1",
        "fix": "把 facts PIP schema（self-report 不授權、unknown fail-closed）從 evaluator 拉到 runtime entry；以真任務正負例與缺欄負測。",
        "deps": ["C21-MK-012"],
        "reason": "schema/evaluator 已測但需 proven runtime PEP 路徑，和 S1-037 成組；列地基。",
    },
    "C21-MK-067": {
        "base": ["ND-R5-001", "ND-R7-005", "ND-R8-003"],
        "cluster": "AES-POLICY",
        "batch": "BATCH-1",
        "fix": "把 require_policy_dependency_free 接到 runtime startup/release gate；加負測 import opa/cedar 使 gate 轉紅；附 receipt。",
        "deps": ["C21-MK-012", "C21-MK-014"],
        "reason": "依賴自由掃描目前只有 test caller；列地基 guardrail。",
    },
    "C21-MK-017": {
        "base": ["ND-R5-002", "ND-R3-005"],
        "cluster": "HOST",
        "batch": "BATCH-3",
        "fix": "Hermes 後續軌啟動時才把 12-26 r20 試裝刷新到 current subject；保留 LKG 與 negative；在未啟動前記 DEFERRED_BY_HOST_ORDER。",
        "deps": [],
        "reason": "Hermes 由現行 Muse L1 降為後續軌，不可作本批前置；保留為後續軌實質列。",
    },
    "C21-MK-018": {
        "base": ["ND-R5-002", "ND-R9-005"],
        "cluster": "HOST",
        "batch": "BATCH-3",
        "fix": "取得 Owner 授權 remote channel 後讀回 Muse L1 現況；無 channel 即 UNVERIFIED，不得冒充 host authenticity 或遠端已驗。",
        "deps": [],
        "reason": "Muse 為現行初期 L1，但 VM 遠端未驗；列後續主體實質。",
    },
    "C21-MK-025": {
        "base": ["ND-R5-002", "ND-R3-005"],
        "cluster": "HOST",
        "batch": "BATCH-3",
        "fix": "Hermes host bridge 只在 Hermes 後續軌刷新；保留 host_authenticity=false 與 12-26 歷史收據，不當現行入口。",
        "deps": ["C21-MK-017"],
        "reason": "Hermes 橋接歷史有效但非現行 L1；列後續軌實質。",
    },
    "C21-MK-026": {
        "base": ["ND-R5-002", "ND-R9-005"],
        "cluster": "HOST",
        "batch": "BATCH-3",
        "fix": "對 Muse bridge（local-folder overlay）做 current subject 實測與 loop-anchor 修補；附 bridge receipt；遠端無 channel 前不宣稱遠端驗證。",
        "deps": ["C21-MK-018"],
        "reason": "Muse L1 現行宿主，bridge 仍是歷史 12-24 資料；列實質。",
    },
    "C21-MK-029": {
        "base": ["ND-R9-003", "ND-R8-006"],
        "cluster": "FLEET",
        "batch": "BATCH-3",
        "fix": "把 Seat2 V1-V6 隔離試跑刷新到 current subject；驗 read-only checker 身分與 headless 收據；與 native subagent review 分欄。",
        "deps": [],
        "reason": "V6 PASS 為歷史、V5 Orca live 仍需 Owner 開；列第二席實質 refresh。",
    },
    "C21-MK-030": {
        "base": ["ND-R5-006", "ND-R9-005"],
        "cluster": "FLEET",
        "batch": "BATCH-3",
        "fix": "Seat3/OMP 保持 localhost mock；真 provider trial 需 Owner 授權後另跑；負測 mock 冒充 real L2 dispatch 必紅。",
        "deps": ["C21-MK-002", "C21-MK-029"],
        "reason": "trial-only、無真 L2 dispatch；列後續實質，受 Owner 授權觸發。",
    },
    "C21-MK-034": {
        "base": ["ND-R5-005", "ND-R8-004"],
        "cluster": "POLICY-AMD",
        "batch": "BATCH-3",
        "fix": "把 POLICY_NOT_COVERED 對齊 v3 safe-hold／內部處理 vs owner-facing 分流；兩路徑正負測試；不得 silent allow。",
        "deps": ["C21-MK-014", "C21-MK-039"],
        "reason": "policy pack v1 與 v3 safe-hold 有實質分歧；列實質。",
    },
    "C21-MK-035": {
        "base": ["ND-R7-005", "ND-R8-004"],
        "cluster": "POLICY-AMD",
        "batch": "BATCH-3",
        "fix": "CLARIFY 類別以 guardian+replay receipts 實跑；驗 limited pre-delegation 僅政策文字不得當已執行；缺 guardian/replay 負測。",
        "deps": ["C21-MK-014", "C21-MK-039"],
        "reason": "amendment class 有定義，但 guardian/replay 未實跑；列實質。",
    },
    "C21-MK-036": {
        "base": ["ND-R7-005", "ND-R8-004"],
        "cluster": "POLICY-AMD",
        "batch": "BATCH-3",
        "fix": "RELAX 類別以 guardian+replay receipts 實跑；確保不放寬真門/claim ceiling；缺 guardian/replay 或越權放寬必紅。",
        "deps": ["C21-MK-014", "C21-MK-039"],
        "reason": "同上；RELAX 風險較高，列實質。",
    },
    "C21-MK-037": {
        "base": ["ND-R7-005", "ND-R8-004"],
        "cluster": "POLICY-AMD",
        "batch": "BATCH-3",
        "fix": "TIGHTEN 類別以 guardian+replay receipts 實跑；確保 tightening 可重播且不改歷史；缺 receipt 必紅。",
        "deps": ["C21-MK-014", "C21-MK-039"],
        "reason": "同上；列實質。",
    },
    "C21-MK-057": {
        "base": ["ND-R5-003", "ND-R9-004"],
        "cluster": "CKRS-KB-U1",
        "batch": "BATCH-1",
        "fix": "U1 evidence store 與 U1-FETCH-RECEIPTS 綁定；真 direct fetch 才可 u1_hit_claimed=true；local stub/operator-fed 維持 false，負測冒充 direct 必紅。",
        "deps": ["C21-MK-007"],
        "reason": "U1 evidence store 存在，但無 real U1 HIT；列實質。",
    },
    "C21-MK-058": {
        "base": ["ND-R7-004", "ND-R9-004"],
        "cluster": "VERIFY",
        "batch": "BATCH-3",
        "fix": "對 frozen subject 真缺陷產生 real-defect EDL；移除 hardcoded same_oracle，從 raw before/after 重算 oracle hash 與 red→green metrics；fixture regression 分離；負測 --no-fix 拒收。",
        "deps": ["C21-MK-010", "C21-MK-014"],
        "reason": "現行 EDL 是 toy add fixture、same_oracle hardcoded；列實質驗收能力。",
    },
    "C21-MK-059": {
        "base": ["ND-R5-006", "ND-R7-002"],
        "cluster": "VERIFY",
        "batch": "BATCH-3",
        "fix": "在 package validator 解析並 hash-bind PROVIDER-PIN source_ref/source_sha256；偽造 source hash 負測拒收；不改 active routing。",
        "deps": ["C21-MK-011"],
        "reason": "R1-A1 指 validator 未綁 provider source；列實質。",
    },
    "C21-MK-060": {
        "base": ["ND-R9-004", "ND-R6-003"],
        "cluster": "VERIFY",
        "batch": "BATCH-3",
        "fix": "擴大 paired eval 至預登記樣本，保留 descriptive/因果分欄；真 router A/B 需 active routing 授權，目前不得宣稱路由已切。",
        "deps": ["C21-MK-059", "C21-MK-058"],
        "reason": "n=1 descriptive only；列實質評估能力，但不切 active routing。",
    },
}

# Write-offs (37 of 66 active). Current-subject judgment and baseline anchor.
WRITE_OFF = {
    "C21-MK-015": ("ND-R9-003", "CARD21 已驗證 installed compiler 與 plugin-dist 匹配；無 gap，核銷。"),
    "C21-MK-016": ("ND-R9-003", "CARD21 已驗證 installed FDE 與 plugin-dist 匹配；無 gap，核銷。"),
    "C21-MK-019": ("ND-R9-003", "seal policy 已解釋 tag 指 sealed code、HEAD 為後續證據 commits；無 gap，核銷。"),
    "C21-MK-020": ("ND-R9-003", "PA tag/head 相符、無 upstream remote 符合 AES.lock；無 gap，核銷。"),
    "C21-MK-021": ("ND-R9-003", "AES 有 origin、CKRS/PA 無 remote 與現況相符；無 gap，核銷。"),
    "C21-MK-022": ("ND-R9-003", "glossary 的 TEST_ENV_ONLY/public_release 語意誠實；無 gap，核銷。"),
    "C21-MK-023": ("ND-R9-003", "compiler/FDE README 與 qualification 宣告一致；無 gap，核銷。"),
    "C21-MK-024": ("ND-R9-003", "plugin manifests 的 buildRevision 與實物相符；無 gap，核銷。"),
    "C21-MK-027": ("ND-R9-003", "host-probe 結構探測／portable fallback 已測且不冒稱 host auth；無 gap，核銷。"),
    "C21-MK-028": ("ND-R9-003", "child_runtime resolver 已接受 repo CKRS、拒 cache r23；無 gap，核銷。"),
    "C21-MK-031": ("ND-R5-004", "BUDGET_OVERRUN 依賴已失效的 budget hard caps；與無配額定案衝突，核銷/superseded。"),
    "C21-MK-032": ("ND-R8-004", "INTENT_CONFLICT exception class 已存在且 fail-closed 有 tests；無 gap，核銷。"),
    "C21-MK-033": ("ND-R8-004", "IRREVERSIBLE_ACTION exception class 已存在且 fail-closed；無 gap，核銷。"),
    "C21-MK-038": ("ND-R5-004", "budget hard caps／reserve-charge／anti-splitting 與無配額定案衝突；核銷/superseded。"),
    "C21-MK-040": ("ND-R8-004", "AES_POLICY_DECISION_V1 receipt hash-chain 已存在且 probed；無 gap，核銷。"),
    "C21-MK-041": ("ND-R8-004", "ODD private single owner scope 已存在且 fail-closed；無 gap，核銷。"),
    "C21-MK-042": ("ND-R8-004", "AMBP r23 manifest 17 檔 hash 0 mismatch；無 gap，核銷。"),
    "C21-MK-043": ("ND-R8-004", "INTENT-LEDGER／OWNER-INTENT-ANCHOR 存在，無新缺口；核銷。"),
    "C21-MK-044": ("ND-R8-004", "RESIDUAL-PREAUTH 與 pin/acceptor caps 已存在；無 gap，核銷。"),
    "C21-MK-045": ("ND-R8-004", "Owner acceptance 2026-12-29 與五條件對帳存在且 hash match；無 gap，核銷。"),
    "C21-MK-046": ("ND-R9-002", "R-01 FIXED_VERIFIED，封存 P1 證據在；無 gap，核銷。"),
    "C21-MK-047": ("ND-R9-002", "R-05 FIXED_VERIFIED_IN_P1_FREEZE_PROTOCOL；無 gap，核銷。"),
    "C21-MK-048": ("ND-R9-002", "R-07 FIXED_VERIFIED；無 gap，核銷。"),
    "C21-MK-049": ("ND-R9-002", "R-11 FIXED_VERIFIED；無 gap，核銷。"),
    "C21-MK-050": ("ND-R9-002", "R-12 FIXED_VERIFIED；無 gap，核銷。"),
    "C21-MK-051": ("ND-R9-002", "R-13 FIXED_VERIFIED；無 gap，核銷。"),
    "C21-MK-052": ("ND-R5-001", "CARD21 已建 PATCH_BASE 修補與機械 baseline patch gate；舊 seed 已落地，核銷。"),
    "C21-MK-053": ("ND-R9-002", "34feeb09/1118 檔舊 subject 已被 1bd8cf88/1130 取代；歷史證據，核銷。"),
    "C21-MK-054": ("ND-R9-002", "p2 closure 舊 digest/freeze 已被 CARD21 新 closure 取代；核銷。"),
    "C21-MK-055": ("ND-R9-002", "舊 969 passed pytest 封存與新一輪 989 passed 已入帳；舊列核銷。"),
    "C21-MK-056": ("ND-R9-002", "舊 8-event residual chain 已由 CARD21 64-event chain 取代；核銷。"),
    "C21-MK-061": ("ND-R9-003", "P2 tag/plugin ZIP/tree 已實際重算並與 pin 相符；無 gap，核銷。"),
    "C21-MK-062": ("ND-R9-003", "現行 installed cache 已刷新到 901 檔 P2 tree；舊 r23 824 drift 已解，核銷。"),
    "C21-MK-063": ("ND-R9-003", "restore drill／readback／P1 LKG pins 已存在且重算；無 gap，核銷。"),
    "C21-MK-064": ("ND-R9-003", "worktree clean、tag/HEAD 差異由 seal policy 解釋；無 gap，核銷。"),
    "C21-MK-065": ("ND-R9-003", "doctor LF/CRLF tree variants 已實際接受／拒錯樹；無 gap，核銷。"),
    "C21-MK-066": ("ND-R9-003", "doctor LF-hash seed current-state 已重驗，Muse 舊 LF defect 關閉；無 gap，核銷。"),
}

WITHDRAWN = {
    "C21-MK-003": ("ND-R5-003", "CARD21 R tie 已 withdrawn 至 residual；本票不計入 66 active，不進批。"),
}

assert len(SUBSTANTIVE) == 29
assert len(WRITE_OFF) == 37
assert len(WITHDRAWN) == 1
assert set(SUBSTANTIVE) | set(WRITE_OFF) | set(WITHDRAWN) == set(by_carrier)

# Extra two items + VT-11..15 (7 items) = 73 total active denominator.
EXTRA = [
    {
        "carrier_id": "C21-EXTRA-CG-01",
        "work_order_id": "C21-EXTRA-CG-01",
        "stable_id": "EXTRA-CLOSED-GENERATION",
        "dedup_key": "MAKER_EXPANSION|verification|closed_generation|NEW",
        "priority": "P2",
        "severity": "MEDIUM",
        "expiry": "BATCH1_GATE_2027-01-05",
        "carrier_status": "READY_BY_EXPANSION_TICKET",
        "base": ["ND-R8-006", "ND-R9-004"],
        "cluster": "VERIFY",
        "batch": "BATCH-1",
        "fix": "封閉生成：factory artifact schema 封閉；未知欄位／型別／缺必填一律拒絕；以生成器跑正負例並收據；禁 open-world 猜補。",
        "deps": [],
        "reason": "Owner 本票加入之封閉生成件；屬批1地基＋驗收，不重研設計。",
    },
    {
        "carrier_id": "C21-EXTRA-FZ-01",
        "work_order_id": "C21-EXTRA-FZ-01",
        "stable_id": "EXTRA-PROPERTY-FUZZ",
        "dedup_key": "MAKER_EXPANSION|verification|property_fuzz|NEW",
        "priority": "P2",
        "severity": "MEDIUM",
        "expiry": "BATCH1_GATE_2027-01-05",
        "carrier_status": "READY_BY_EXPANSION_TICKET",
        "base": ["ND-R8-006", "ND-R9-004"],
        "cluster": "VERIFY",
        "batch": "BATCH-1",
        "fix": "property/fuzz：seeded 可重現 campaign；先 PROPOSED，curated 後才可升 deterministic regression；不可 auto-block；負測 seeded mutant 必抓。",
        "deps": ["C21-EXTRA-CG-01"],
        "reason": "Owner 本票加入之 fuzz 件；屬批1，和封閉生成成組。",
    },
]

VT = [
    (
        "C21-VT-11",
        "VT-11",
        "呼叫面查核",
        "建立 factory/domain GENIE 能力→caller→entrypoint→真任務 receipt 清單；任何能力無 caller 或 receipt 即未通過；合成收據負測拒收。",
        ["ND-R7-004", "ND-R8-006"],
        ["C21-MK-008", "C21-MK-010", "C21-MK-012", "C21-MK-014"],
    ),
    (
        "C21-VT-12",
        "VT-12",
        "護欄類故障注入",
        "逐類移除／停用 guardrail 必須令目標測試轉紅，還原轉綠；附紅→綠 receipts；無法轉紅即護欄未接線。",
        ["ND-R7-004", "ND-R7-005"],
        ["C21-MK-006", "C21-MK-009", "C21-EXTRA-CG-01", "C21-EXTRA-FZ-01"],
    ),
    (
        "C21-VT-13",
        "VT-13",
        "宣稱五級",
        "凍結五級 L0 DESIGN_ONLY／L1 FIXTURE_ONLY／L2 LOCAL_TESTED／L3 REAL_TASK_RECEIPT／L4 OWNER_ACCEPTED_PRIVATE_USE；工具拒絕越級宣稱。",
        ["ND-R9-006", "ND-R7-004"],
        ["C21-MK-010", "C21-MK-011"],
    ),
    (
        "C21-VT-14",
        "VT-14",
        "逐項三態結案",
        "每項只准 CLOSED_PASS／CLOSED_FAIL／CLOSED_NOT_APPLICABLE 三態結案；HOLD/UNKNOWN/VERIFIED 不得冒充結案；附逐項 receipt。",
        ["ND-R7-004", "ND-R7-005"],
        ["C21-MK-008", "C21-MK-009", "C21-MK-010"],
    ),
    (
        "C21-VT-15",
        "VT-15",
        "分級表凍結、施工不得降級接線類",
        "分級表先凍結；施工不得把接線／真門類降成文件或 fixture 級；負測降級重評必紅。",
        ["ND-R7-005", "ND-R3-006"],
        ["C21-MK-012", "C21-MK-014", "C21-MK-067"],
    ),
]

rows_out = []
graph_edges = []

for r in qrows:
    cid = r["carrier_id"]
    if cid in SUBSTANTIVE:
        m = SUBSTANTIVE[cid]
        bucket = "SUBSTANTIVE"
        batch = m["batch"]
        baseline_ids = m["base"]
        fix = m["fix"]
        cluster = m["cluster"]
        deps = m["deps"]
        reason = m["reason"]
        orphan = "NO"
    elif cid in WRITE_OFF:
        base_id, reason = WRITE_OFF[cid]
        bucket = "WRITE_OFF"
        batch = "BATCH-1"
        baseline_ids = [base_id]
        fix = "核銷：" + reason
        cluster = "WRITE_OFF_" + r["stable_id"].split("-")[1]
        deps = []
        orphan = "NO"
    else:
        base_id, reason = WITHDRAWN[cid]
        bucket = "WITHDRAWN_TO_RESIDUAL"
        batch = "EXCLUDED"
        baseline_ids = [base_id]
        fix = "不列入 66 active／73 分母；由 CARD21 residual 承接。"
        cluster = "WITHDRAWN"
        deps = []
        orphan = "NO"

    for b in baseline_ids:
        assert b in VALID_BASE_IDS, (cid, b)

    prereg = "YES" if r["expiry"] == "2027-01-15" else "NO"
    intent_landing = (
        "AMBP_CLAUSE:D-01;D-04;D-05;D-07;D-13;D-14"
        if bucket == "SUBSTANTIVE"
        else ("EXPLICIT_DISCARD:CURRENT_SUBJECT_CLOSED" if bucket == "WRITE_OFF" else "EXPLICIT_DISCARD:WITHDRAWN_TO_RESIDUAL")
    )
    rows_out.append(
        {
            "denominator_id": cid,
            "source_kind": "QUEUE",
            "work_order_id": r["work_order_id"],
            "stable_id": r["stable_id"],
            "dedup_key": r["dedup_key"],
            "priority": r["priority"],
            "severity": r["severity"],
            "expiry": r["expiry"],
            "carrier_status": r["status"],
            "rejudged_bucket": bucket,
            "batch": batch,
            "baseline_ids": ";".join(baseline_ids),
            "intent_landing": intent_landing,
            "orphan_flag": orphan,
            "cluster_id": cluster,
            "depends_on": ";".join(deps),
            "current_subject_rejudgment": reason,
            "fix_shape_refined": fix,
            "expiry_preregistered": prereg,
        }
    )
    for d in deps:
        graph_edges.append((cid, d, "HARD_DEP", f"{cid} 需 {d} 的前置能力；queue 原 dependencies 為空，本票補建"))

for e in EXTRA:
    for b in e["base"]:
        assert b in VALID_BASE_IDS
    rows_out.append(
        {
            "denominator_id": e["carrier_id"],
            "source_kind": "EXPANSION_EXTRA",
            "work_order_id": e["work_order_id"],
            "stable_id": e["stable_id"],
            "dedup_key": e["dedup_key"],
            "priority": e["priority"],
            "severity": e["severity"],
            "expiry": e["expiry"],
            "carrier_status": e["carrier_status"],
            "rejudged_bucket": "SUBSTANTIVE",
            "batch": e["batch"],
            "baseline_ids": ";".join(e["base"]),
            "intent_landing": "AMBP_CLAUSE:D-07;D-08",
            "orphan_flag": "NO",
            "cluster_id": e["cluster"],
            "depends_on": ";".join(e["deps"]),
            "current_subject_rejudgment": e["reason"],
            "fix_shape_refined": e["fix"],
            "expiry_preregistered": "NO",
        }
    )
    for d in e["deps"]:
        graph_edges.append((e["carrier_id"], d, "HARD_DEP", "封閉生成/fuzz 成組"))

for cid, label, name, fix, base, deps in VT:
    for b in base:
        assert b in VALID_BASE_IDS
    rows_out.append(
        {
            "denominator_id": cid,
            "source_kind": "OWNER_TICKET_VT",
            "work_order_id": cid,
            "stable_id": label,
            "dedup_key": f"MAKER_EXPANSION|verify_task|{label}|{name}",
            "priority": "P2",
            "severity": "HIGH",
            "expiry": "BATCH2_GATE_2027-01-07",
            "carrier_status": "READY_BY_EXPANSION_TICKET",
            "rejudged_bucket": "SUBSTANTIVE",
            "batch": "BATCH-2",
            "baseline_ids": ";".join(base),
            "intent_landing": "AMBP_CLAUSE:D-07",
            "orphan_flag": "NO",
            "cluster_id": "VT-ACCEPTANCE",
            "depends_on": ";".join(deps),
            "current_subject_rejudgment": "Owner 本票 §授權(2) 指定之驗收形狀；不重研設計，只凍結驗收要求。",
            "fix_shape_refined": name + "：" + fix,
            "expiry_preregistered": "NO",
        }
    )
    for d in deps:
        graph_edges.append((cid, d, "HARD_DEP", "VT 驗收需前置能力/真收據"))

# Assert denominator counts.
denom_rows = [r for r in rows_out if r["rejudged_bucket"] != "WITHDRAWN_TO_RESIDUAL"]
assert len(denom_rows) == 73, len(denom_rows)
assert sum(1 for r in rows_out if r["rejudged_bucket"] == "WITHDRAWN_TO_RESIDUAL") == 1
assert sum(1 for r in denom_rows if r["source_kind"] == "QUEUE") == 66
assert sum(1 for r in denom_rows if r["source_kind"] == "OWNER_TICKET_VT") == 5
assert sum(1 for r in denom_rows if r["source_kind"] == "EXPANSION_EXTRA") == 2
assert sum(1 for r in rows_out if r["orphan_flag"] == "YES") == 0

fields = [
    "denominator_id",
    "source_kind",
    "work_order_id",
    "stable_id",
    "dedup_key",
    "priority",
    "severity",
    "expiry",
    "carrier_status",
    "rejudged_bucket",
    "batch",
    "baseline_ids",
    "intent_landing",
    "orphan_flag",
    "cluster_id",
    "depends_on",
    "current_subject_rejudgment",
    "fix_shape_refined",
    "expiry_preregistered",
]
with (LEDGER / "QUEUE-ROW-ADJUDICATION.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
    w.writeheader()
    w.writerows(rows_out)

with (LEDGER / "ORPHAN-ROWS.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
    w.writeheader()
    for r in rows_out:
        if r["orphan_flag"] == "YES":
            w.writerow(r)

# Denominator freeze JSON/TSV.
queue_rows = [r for r in rows_out if r["source_kind"] == "QUEUE"]
active_queue = [r for r in queue_rows if r["rejudged_bucket"] != "WITHDRAWN_TO_RESIDUAL"]
counts = {
    "carrier_rows_total": len(queue_rows),
    "carrier_active_66": len(active_queue),
    "carrier_withdrawn": len(queue_rows) - len(active_queue),
    "vt_11_15": 5,
    "closed_generation_and_fuzz": 2,
    "active_denominator_73": len(denom_rows),
    "full_queue_classification": dict(Counter(r["rejudged_bucket"] for r in queue_rows)),
    "active_queue_classification": dict(Counter(r["rejudged_bucket"] for r in active_queue)),
    "batch_counts": dict(Counter(r["batch"] for r in denom_rows)),
    "expiry_counts_queue_all": dict(Counter(r["expiry"] for r in queue_rows)),
    "expiry_counts_queue_active": dict(Counter(r["expiry"] for r in active_queue)),
    "orphan_rows": 0,
}
freeze = {
    "schema_version": 1,
    "kind": "GENIE_MAKER_EXPANSION_DENOMINATOR_FREEZE",
    "status": "CANDIDATE_FREEZE_RECHECKED_PENDING_SECOND_SEAT_AND_OWNER_ACCEPTANCE",
    "claim_ceiling": "TEST_ENV_ONLY",
    "source_queue": str(QUEUE),
    "freeze_basis": [
        "CARD21-B-LEDGER-2026-12-29/CLOSEOUT-REPORT.md（66 active + 1 withdrawn）",
        "baseline/NINE-DIM-BASELINE-v1.json（50 entries, 9/9 dimensions; digest rechecked）",
    ],
    "counts": counts,
    "dedup_note": "封閉生成 C21-EXTRA-CG-01 與 fuzz C21-EXTRA-FZ-01 彼此不同；VT-11..15 為五件不同驗收形狀；與 queue 同義列以 cluster 合併施工，不重複計分母。",
    "not_in_denominator": [
        "資料庫 SWNF／GENIE MAKER 鏡像（明文排除）",
        "C21-MK-003 withdrawn（外計至 residual，不列 66 active）",
        "reverse gaps RGP-01..18（下一批佇列，不塞入本批）",
        "卡44總管看板能力（既有在建資產；外部消費依賴，不入 73 分母）",
        "MAKER 九維查核門能力 D-17（AMBP 條款、非佇列列、不入 73；若二席判實質新施工，下一批呈請）",
    ],
}
(LEDGER / "DENOMINATOR-FREEZE.json").write_text(
    json.dumps(freeze, ensure_ascii=False, indent=2), encoding="utf-8"
)

with (LEDGER / "DENOMINATOR-FREEZE.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["metric", "value"])
    for k, v in counts.items():
        w.writerow([k, json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v])

# FIX-SHAPE amendments for 29 substantive queue rows, value-ordered.
value_order = [
    "C21-MK-012", "C21-MK-014", "C21-MK-067", "C21-MK-039", "C21-MK-013",
    "C21-MK-006", "C21-MK-009", "C21-MK-010", "C21-MK-011", "C21-MK-008",
    "C21-MK-002", "C21-MK-004", "C21-MK-007", "C21-MK-057", "C21-MK-001",
    "C21-MK-005", "C21-MK-018", "C21-MK-026", "C21-MK-017", "C21-MK-025",
    "C21-MK-029", "C21-MK-030", "C21-MK-034", "C21-MK-035", "C21-MK-036",
    "C21-MK-037", "C21-MK-059", "C21-MK-058", "C21-MK-060",
]
assert set(value_order) == set(SUBSTANTIVE) and len(value_order) == 29
with (LEDGER / "FIX-SHAPE-AMENDMENTS.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(
        [
            "value_rank", "carrier_id", "stable_id", "batch", "baseline_ids",
            "depends_on", "original_fix_shape", "refined_fix_shape", "evidence_requirement"
        ]
    )
    for i, cid in enumerate(value_order, 1):
        r = by_carrier[cid]
        m = SUBSTANTIVE[cid]
        w.writerow(
            [
                i, cid, r["stable_id"], m["batch"], ";".join(m["base"]),
                ";".join(m["deps"]), r["fix_shape"], m["fix"],
                "caller+real task receipt; negative probe; state closure; claim level; TEST_ENV_ONLY",
            ]
        )

with (LEDGER / "EXTRA-VT-FIX-SHAPE.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["denominator_id", "stable_id", "batch", "baseline_ids", "depends_on", "fix_shape_refined"])
    for r in rows_out:
        if r["source_kind"] in ("EXPANSION_EXTRA", "OWNER_TICKET_VT"):
            w.writerow(
                [
                    r["denominator_id"], r["stable_id"], r["batch"],
                    r["baseline_ids"], r["depends_on"], r["fix_shape_refined"],
                ]
            )

# Dependency graph TSV.
with (LEDGER / "DEPENDENCY-GRAPH.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["from_id", "to_id", "edge_type", "rationale"])
    for edge in graph_edges:
        w.writerow(edge)

# Cycle check + topology on active nodes.
nodes = {r["denominator_id"] for r in denom_rows}
batch_rank = {r["denominator_id"]: {"BATCH-1": 1, "BATCH-2": 2, "BATCH-3": 3}[r["batch"]] for r in denom_rows}
adj = defaultdict(list)
for a, b, _, _ in graph_edges:
    assert a in nodes and b in nodes
    assert batch_rank[b] <= batch_rank[a], (
        "CROSS_BATCH_BACKDEP",
        a,
        batch_rank[a],
        b,
        batch_rank[b],
    )
    adj[a].append(b)
vis, stack = {}, set()
cycle = []


def dfs(u):
    vis[u] = 1
    stack.add(u)
    for v in adj[u]:
        if vis.get(v) == 1:
            cycle.append((u, v))
        elif not vis.get(v):
            dfs(v)
    stack.remove(u)
    vis[u] = 2


for n in sorted(nodes):
    if not vis.get(n):
        dfs(n)
assert not cycle, cycle

md = [
    "# DEPENDENCY GRAPH｜補建相依圖（原 queue dependencies 全空）",
    "",
    "> 節點：73 active；edges：{}；cycle：0。".format(len(graph_edges)),
    "> 相依是施工/驗收順序，不是所有權；同 cluster 可同批交錯但不得跨真門。",
    "> 方向圖例：箭頭 `A --> B` 表示 **A 需要 B**（dependent → prerequisite）；TSV 與 Mermaid 同向。",
    "",
    "```mermaid",
    "flowchart TD",
]
for r in denom_rows:
    batch = r["batch"].replace("-", "")
    safe = r["denominator_id"].replace("-", "_")
    md.append(f'  {safe}["{r["denominator_id"]} {r["stable_id"]}<br/>{batch}"]')
for a, b, _, _ in graph_edges:
    md.append(f"  {a.replace('-', '_')} --> {b.replace('-', '_')}")
md.extend(
    [
        "```",
        "",
        "## 重點鏈",
        "- U1（需 → 被需）：MK-001/MK-005 → MK-057 → MK-007",
        "- 解析／知識：MK-012 → MK-011 → MK-010 → MK-009 → MK-006",
        "- 控制面：VT-15 → MK-067 → MK-014 → MK-039 → MK-012",
        "- 驗收：VT-12 → CG-01 → FZ-01；VT-11 → MK-008/MK-010/MK-012/MK-014；VT-13 → MK-010/MK-011",
        "- 宿主：MK-026 → MK-018（Muse）；MK-025 → MK-017（Hermes 後續軌）",
        "- 後續：MK-060 → MK-059；MK-058 → MK-010/MK-014",
        "",
    ]
)
(LEDGER / "DEPENDENCY-GRAPH.md").write_text("\n".join(md), encoding="utf-8")

# Batch sequence.
batch_meta = {
    "BATCH-0": {
        "scope": "分母對帳，不施工（本票）",
        "entry": "CARD21 closeout＋baseline v1",
        "exit": "73 frozen; orphan 0; second seat blocking=0",
        "window": "2026-12-29（本票）",
        "counts": 0,
    },
    "BATCH-1": {
        "scope": "地基（16）＋封閉生成/fuzz（2）＋37 核銷（withdrawn 已外計，不計入 55 列）",
        "entry": "Owner accepts delta/research; prereg 1/15 rows",
        "exit": "call-surface receipt; 37 writeoff closure; CG/FZ green; no open blocker",
        "window": "2027-01-02..2027-01-05（Owner 12/31 前接受）",
        "counts": sum(1 for r in denom_rows if r["batch"] == "BATCH-1"),
    },
    "BATCH-2": {
        "scope": "VT-11..15 驗收形狀（不重研設計）",
        "entry": "BATCH-1 foundation receipts",
        "exit": "5/5 verified; fault injection red→green; five-level scale frozen; three-state closure",
        "window": "2027-01-06..2027-01-07",
        "counts": 5,
    },
    "BATCH-3": {
        "scope": "其餘 13 列實質主體（宿主／policy amendments／EDL/評估）",
        "entry": "BATCH-1/2 and 1/12 gate",
        "exit": "real task receipts; no HOLD/UNKNOWN as legal exit; true gates untouched",
        "window": "2027-01-08..2027-01-24",
        "counts": 13,
    },
    "BATCH-4": {
        "scope": "真門批（enforce/SUNF 組裝/發布/真錢/憑證）—本批 0 列；另次 Owner 授權",
        "entry": "Owner gate authorization",
        "exit": "separate gate receipts; not part of current 1/31 denominator",
        "window": "TBD_AFTER_OWNER_GATE",
        "counts": 0,
    },
}
(LEDGER / "BATCH-SEQUENCE.json").write_text(
    json.dumps(
        {
            "schema_version": 1,
            "claim_ceiling": "TEST_ENV_ONLY",
            "batches": batch_meta,
            "grouping_rule": "同呼叫面／同寫入面分組；硬列預登記；施工不得降級接線類",
            "total_active": 73,
        },
        ensure_ascii=False,
        indent=2,
    ),
    encoding="utf-8",
)
with (LEDGER / "BATCH-SEQUENCE.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["batch", "count", "scope", "window", "entry", "exit"])
    for b, m in batch_meta.items():
        w.writerow([b, m["counts"], m["scope"], m["window"], m["entry"], m["exit"]])

batch_md = [
    "# 分批序與時程重估",
    "",
    "> 假設 Owner 於 2026-12-31 前接受；若延後，全部日期順延，1/12 自動觸發呈請。",
    "> 無配額、無 LOOP 上限；時程是規劃估計，不構成停工配額。",
    "> 無固定房數上限（Owner 21:06）：排程只以寫入衝突／真門窗／審查塞車為準，不寫死席位或房數假設。",
    "",
    "| 批 | 內容 | 列數 | 窗口 | 入口 | 出口 |",
    "|---|---|---:|---|---|---|",
]
for b, m in batch_meta.items():
    batch_md.append(
        f"| {b} | {m['scope']} | {m['counts']} | {m['window']} | {m['entry']} | {m['exit']} |"
    )
batch_md.extend(
    [
        "",
        "## 時程重估",
        "",
        "- **可望在 2027-01-24 完成**：66 active 的 37 核銷＋16 地基＋13 主體、5 VT、2 封閉/fuzz，共 73；1/31 前約 1 週緩衝。",
        "- **1/15 12 列**：9 列在批1、3 列（C21-MK-035/036/037）在批3；批3 於 1/08 起跑，1/12 查核時 12/12 已進施工批，不觸發呈請。若 Owner 接受晚於 12/31，1/12 仍未進批者自動呈請。",
        "- **但 full factory 不在現有 1/31 分母內**：reverse gaps RGP-01..18（領域 GENIE 工廠、OPC 自動營運 runtime、語音入口、真 connector、真門等）需 Owner 接受後另建下一批佇列，不能承諾 1/31 完成全工廠。",
        "- **真門批（BATCH-4）目前 0 列**：enforce/SUNF 組裝/發布/真錢/憑證不在本票或此 73 分母內，須另次授權。",
        "- **估算口徑**：以人工交接與真實驗證收據計，不以 token 或輪數計；任何逾期依殘餘 trigger 自動升級，不靠 Owner 逐項裁決。",
        "",
    ]
)
(LEDGER / "BATCH-SEQUENCE.md").write_text("\n".join(batch_md), encoding="utf-8")

# Expiry pre-registration: 12 active rows due 1/15.
pre = [r for r in active_queue if r["expiry"] == "2027-01-15"]
assert len(pre) == 12, len(pre)
with (LEDGER / "EXPIRY-PREREGISTRATION.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(
        [
            "carrier_id", "stable_id", "expiry", "batch", "must_enter_construction_by",
            "preregistered_at", "trigger_if_not_entered", "owner_petition_required",
            "post_expiry_consequence",
        ]
    )
    for r in sorted(pre, key=lambda x: (x["batch"], x["denominator_id"])):
        w.writerow(
            [
                r["denominator_id"], r["stable_id"], r["expiry"], r["batch"],
                "2027-01-12", "2026-12-29", "AUTO_OWNER_PETITION", "YES_ON_MISS",
                "到期未做：自動呈報 Owner 並升級為 HALF_SET_MASQUERADING blocker",
            ]
        )

# Reverse gaps (next queue, not in this batch).
reverse_gaps = [
    ("RGP-01", "全自動工廠主編排：意圖→領域 GENIE 產線、階段狀態與 recovery", "ND-R3-001;ND-R8-001", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "先定版 delta 與 factory acceptance", "NOT_IN_THIS_BATCH"),
    ("RGP-02", "領域 GENIE 模型／模板／裝配器（不限電商）", "ND-R2-005;ND-R8-002", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "RGP-01", "NOT_IN_THIS_BATCH"),
    ("RGP-03", "一人公司自動營運 runtime：選品/建站/上架/行銷/客服/分析", "ND-R2-002;ND-R4-003;ND-R8-002", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "RGP-02 connector/gate 設計", "NOT_IN_THIS_BATCH"),
    ("RGP-04", "60 歲長者語音優先入口：ASR、意圖讀回、確認、可撤回", "ND-R1-001;ND-R2-002", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "privacy/credential gate", "NOT_IN_THIS_BATCH"),
    ("RGP-05", "GENIE 總管＋領域 GENIE 接縫與 ARTIFICIAL opt-in 人格規格", "ND-R1-003;ND-R3-002;ND-R3-005", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "D-13 接受", "NOT_IN_THIS_BATCH"),
    ("RGP-06", "領域 GENIE 端到端真任務驗收：從語音意圖到可運營成果", "ND-R4-003;ND-R6-001;ND-R9-004", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "RGP-01/03; VT design", "NOT_IN_THIS_BATCH"),
    ("RGP-07", "真 connector 類別：商店平台、客服、廣告、付款（付款／憑證走真門）", "ND-R5-005;ND-R8-002", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "credential/true gate authorization", "NOT_IN_THIS_BATCH"),
    ("RGP-08", "領域資料／商品／客服知識裝配與 CAME 寫入閘", "ND-R8-003;ND-R8-004", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "CAME API contract", "NOT_IN_THIS_BATCH"),
    ("RGP-09", "營運自動化排程／事件監控（不得新增第二 scheduler；需接 AES/宿主）", "ND-R5-001;ND-R8-001", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "architecture decision", "NOT_IN_THIS_BATCH"),
    ("RGP-10", "領域 GENIE activation／交付／回滾真門規格", "ND-R5-005;ND-R6-004", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "Owner true-gate authorization", "NOT_IN_THIS_BATCH"),
    ("RGP-11", "能力標籤接縫：領域能力→factory 能力→host adapter 標籤", "ND-R8-003;ND-R9-005", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "capability registry design", "NOT_IN_THIS_BATCH"),
    ("RGP-12", "promotion 避窗與主體重綁：卡42 ±72h、卡46/48 hotfix", "ND-R7-005;ND-R9-004", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "schedule/subject binding spec", "NOT_IN_THIS_BATCH"),
    ("RGP-13", "真多人格移除後的 SPFR/ARTIFICIAL 差異測試", "ND-R3-005;ND-R8-004", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "D-13 接受", "NOT_IN_THIS_BATCH"),
    ("RGP-14", "Muse L1 宿主 adapter 與 Hermes 後續軌 adapter", "ND-R5-002;ND-R9-005", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "host receipt & remote channel", "NOT_IN_THIS_BATCH"),
    ("RGP-15", "外部輪子近三周熱門資料補查與 current-consensus 更新", "ND-R5-003;ND-R5-006", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "U1 allowlist authorization", "NOT_IN_THIS_BATCH"),
    ("RGP-16", "成本只記錄的帳本欄位／報表與無配額語意回寫", "ND-R5-004;ND-R8-005", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "D-03 接受", "NOT_IN_THIS_BATCH"),
    ("RGP-17", "full factory 真任務 oracle、故障注入負測與封閉 schema", "ND-R7-004;ND-R8-006", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "RGP-01/06", "NOT_IN_THIS_BATCH"),
    ("RGP-18", "完整形 AMBP 新條款/追溯/測試擴編（不重編舊 42 條）", "ND-R6-002;ND-R7-006", "OWNER_ACCEPTANCE_THEN_NEXT_QUEUE", "Owner accepts delta and authorizes construction", "NOT_IN_THIS_BATCH"),
]
with (LEDGER / "REVERSE-GAP-REGISTER.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["gap_id", "gap", "baseline_ids", "destination", "prerequisite", "batch_policy"])
    w.writerows(reverse_gaps)

# Human-readable reclassification summary.
reclass_md = f"""# 38/29 重判與現行 subject 對照

> 磁碟佇列 67 資料列＝66 active（READY）＋1 withdrawn（C21-MK-003 → residual）。
> 重判結果：**active 66 ＝ 29 實質 ＋ 37 核銷**；若把 withdrawn 計入非實質桶，**67 ＝ 29 實質 ＋ 38 非實質（37 核銷＋1 withdrawn）**，與票面『約 38 核銷／29 實質』相符。
> 加入 VT-11..15（5）＋封閉生成/fuzz（2）後，**active 分母＝73**。

## 29 實質列（批別）

| carrier | stable_id | batch | baseline IDs | 重判理由 |
|---|---|---|---|---|
"""
for cid, m in sorted(SUBSTANTIVE.items(), key=lambda kv: (kv[1]["batch"], kv[0])):
    r = by_carrier[cid]
    reclass_md += f"| {cid} | {r['stable_id']} | {m['batch']} | {';'.join(m['base'])} | {m['reason']} |\n"
reclass_md += """
## 37 核銷列

| carrier | stable_id | baseline ID | 核銷依據 |
|---|---|---|---|
"""
for cid, (bid, reason) in WRITE_OFF.items():
    r = by_carrier[cid]
    reclass_md += f"| {cid} | {r['stable_id']} | {bid} | {reason} |\n"
reclass_md += f"""
## 1 withdrawn（外計）

| carrier | stable_id | baseline ID | 處置 |
|---|---|---|---|
| C21-MK-003 | HCS-S1-007 | ND-R5-003 | CARD21 R tie 已 withdraw 至 residual；不列 66 active、73 分母或施工批。 |

## 分母凍結

- queue 67＝66 active＋1 withdrawn；active 66＝29 實質＋37 核銷。
- 加 5 VT＋2 封閉生成/fuzz＝**73 active**。
- orphan rows：**0**；所有 74 筆（含 withdrawn）均掛至少一個九維基線 ID。
- **表列口徑**：`QUEUE-ROW-ADJUDICATION.tsv` 共 74 資料列＝67 QUEUE＋5 OWNER_TICKET_VT＋2 EXPANSION_EXTRA；以 `source_kind=QUEUE` 篩選才是 67（29 實質＋37 核銷＋1 withdrawn）。`EXTRA-VT-FIX-SHAPE.tsv` 另列 7 筆 VT/extra。
"""
(LEDGER / "SUBJECT-RECLASSIFICATION.md").write_text(reclass_md, encoding="utf-8")

print(
    json.dumps(
        {
            "ok": True,
            "rows": len(rows_out),
            "active": len(denom_rows),
            "batch_counts": counts["batch_counts"],
            "queue_classification": counts["full_queue_classification"],
            "edges": len(graph_edges),
            "cycles": 0,
            "orphans": 0,
            "prereg_1_15": len(pre),
            "reverse_gaps": len(reverse_gaps),
        },
        ensure_ascii=False,
    )
)
