# 38/29 重判與現行 subject 對照

> 磁碟佇列 67 資料列＝66 active（READY）＋1 withdrawn（C21-MK-003 → residual）。
> 重判結果：**active 66 ＝ 29 實質 ＋ 37 核銷**；若把 withdrawn 計入非實質桶，**67 ＝ 29 實質 ＋ 38 非實質（37 核銷＋1 withdrawn）**，與票面『約 38 核銷／29 實質』相符。
> 加入 VT-11..15（5）＋封閉生成/fuzz（2）後，**active 分母＝73**。

## 29 實質列（批別）

| carrier | stable_id | batch | baseline IDs | 重判理由 |
|---|---|---|---|---|
| C21-MK-001 | HCS-S1-005 | BATCH-1 | ND-R5-003;ND-R9-003 | 現行 subject 仍無授權 production KB endpoint；為 full factory 研究/知識供給地基，維持實質批1。 |
| C21-MK-002 | HCS-S1-006 | BATCH-1 | ND-R9-003;ND-R8-006 | 現行 subject 可用原生子代理，但 CKRS 尚未綁 per-session host receipt；屬全工廠並行地基。 |
| C21-MK-004 | HCS-S1-008 | BATCH-1 | ND-R5-003;ND-R9-003 | local bounded runner 可用但 native background=false；列地基能力，不列已完成。 |
| C21-MK-005 | HCS-S1-010 | BATCH-1 | ND-R5-003;ND-R9-004 | U1-dependent；現行無 real U1 HIT，維持實質批1但受 U1 gate。 |
| C21-MK-006 | HCS-S1-024 | BATCH-1 | ND-R5-003;ND-R9-004 | parse-mature 已配置但本普查未對真 PDF/OOXML 實跑；列地基。 |
| C21-MK-007 | HCS-S1-025 | BATCH-1 | ND-R5-003;ND-R8-006 | 現行無 real U1 HIT；此列為 U1 系列地基。 |
| C21-MK-008 | HCS-S1-026 | BATCH-1 | ND-R7-004;ND-R8-006 | native subagents 已有，但 receipt/fixture 分離尚未落盤；列地基。 |
| C21-MK-009 | HCS-S1-027 | BATCH-1 | ND-R5-001;ND-R9-003 | runtime present/tested，仍需真輸入與 persistent journal receipt；列地基。 |
| C21-MK-010 | HCS-S1-028 | BATCH-1 | ND-R7-004;ND-R8-006 | 工具已註冊且本票開始使用，仍待真收據與負測；列地基。 |
| C21-MK-011 | HCS-S1-029 | BATCH-1 | ND-R9-003;ND-R7-002 | runtime identity 實際可讀，但需對現行 subject 綁 receipt；列地基。 |
| C21-MK-012 | HCS-S1-034 | BATCH-1 | ND-R5-001;ND-R7-005 | facade 存在但 live PDP/PEP 全鏈未證；列控制面地基。 |
| C21-MK-013 | HCS-S1-035 | BATCH-1 | ND-R5-001;ND-R9-004 | P2 管線可達但非每 action 自動引用；列地基接線。 |
| C21-MK-014 | HCS-S1-037 | BATCH-1 | ND-R5-001;ND-R7-005;ND-R8-003 | policy evaluator 可跑，但未證明為每個 effect/claim 的 PEP；列地基 guardrail。 |
| C21-MK-039 | HCS-S6-037 | BATCH-1 | ND-R5-001;ND-R7-005 | schema/evaluator 已測但需 proven runtime PEP 路徑，和 S1-037 成組；列地基。 |
| C21-MK-057 | HCS-S8-006 | BATCH-1 | ND-R5-003;ND-R9-004 | U1 evidence store 存在，但無 real U1 HIT；列實質。 |
| C21-MK-067 | HCS-S6-047 | BATCH-1 | ND-R5-001;ND-R7-005;ND-R8-003 | 依賴自由掃描目前只有 test caller；列地基 guardrail。 |
| C21-MK-017 | HCS-S2-007 | BATCH-3 | ND-R5-002;ND-R3-005 | Hermes 由現行 Muse L1 降為後續軌，不可作本批前置；保留為後續軌實質列。 |
| C21-MK-018 | HCS-S2-008 | BATCH-3 | ND-R5-002;ND-R9-005 | Muse 為現行初期 L1，但 VM 遠端未驗；列後續主體實質。 |
| C21-MK-025 | HCS-S4-003 | BATCH-3 | ND-R5-002;ND-R3-005 | Hermes 橋接歷史有效但非現行 L1；列後續軌實質。 |
| C21-MK-026 | HCS-S4-004 | BATCH-3 | ND-R5-002;ND-R9-005 | Muse L1 現行宿主，bridge 仍是歷史 12-24 資料；列實質。 |
| C21-MK-029 | HCS-S5-004 | BATCH-3 | ND-R9-003;ND-R8-006 | V6 PASS 為歷史、V5 Orca live 仍需 Owner 開；列第二席實質 refresh。 |
| C21-MK-030 | HCS-S5-005 | BATCH-3 | ND-R5-006;ND-R9-005 | trial-only、無真 L2 dispatch；列後續實質，受 Owner 授權觸發。 |
| C21-MK-034 | HCS-S6-032 | BATCH-3 | ND-R5-005;ND-R8-004 | policy pack v1 與 v3 safe-hold 有實質分歧；列實質。 |
| C21-MK-035 | HCS-S6-033 | BATCH-3 | ND-R7-005;ND-R8-004 | amendment class 有定義，但 guardian/replay 未實跑；列實質。 |
| C21-MK-036 | HCS-S6-034 | BATCH-3 | ND-R7-005;ND-R8-004 | 同上；RELAX 風險較高，列實質。 |
| C21-MK-037 | HCS-S6-035 | BATCH-3 | ND-R7-005;ND-R8-004 | 同上；列實質。 |
| C21-MK-058 | HCS-S8-007 | BATCH-3 | ND-R7-004;ND-R9-004 | 現行 EDL 是 toy add fixture、same_oracle hardcoded；列實質驗收能力。 |
| C21-MK-059 | HCS-S8-010 | BATCH-3 | ND-R5-006;ND-R7-002 | R1-A1 指 validator 未綁 provider source；列實質。 |
| C21-MK-060 | HCS-S8-011 | BATCH-3 | ND-R9-004;ND-R6-003 | n=1 descriptive only；列實質評估能力，但不切 active routing。 |

## 37 核銷列

| carrier | stable_id | baseline ID | 核銷依據 |
|---|---|---|---|
| C21-MK-015 | HCS-S2-003 | ND-R9-003 | CARD21 已驗證 installed compiler 與 plugin-dist 匹配；無 gap，核銷。 |
| C21-MK-016 | HCS-S2-004 | ND-R9-003 | CARD21 已驗證 installed FDE 與 plugin-dist 匹配；無 gap，核銷。 |
| C21-MK-019 | HCS-S2-009 | ND-R9-003 | seal policy 已解釋 tag 指 sealed code、HEAD 為後續證據 commits；無 gap，核銷。 |
| C21-MK-020 | HCS-S2-011 | ND-R9-003 | PA tag/head 相符、無 upstream remote 符合 AES.lock；無 gap，核銷。 |
| C21-MK-021 | HCS-S2-012 | ND-R9-003 | AES 有 origin、CKRS/PA 無 remote 與現況相符；無 gap，核銷。 |
| C21-MK-022 | HCS-S3-005 | ND-R9-003 | glossary 的 TEST_ENV_ONLY/public_release 語意誠實；無 gap，核銷。 |
| C21-MK-023 | HCS-S3-009 | ND-R9-003 | compiler/FDE README 與 qualification 宣告一致；無 gap，核銷。 |
| C21-MK-024 | HCS-S3-010 | ND-R9-003 | plugin manifests 的 buildRevision 與實物相符；無 gap，核銷。 |
| C21-MK-027 | HCS-S4-005 | ND-R9-003 | host-probe 結構探測／portable fallback 已測且不冒稱 host auth；無 gap，核銷。 |
| C21-MK-028 | HCS-S4-006 | ND-R9-003 | child_runtime resolver 已接受 repo CKRS、拒 cache r23；無 gap，核銷。 |
| C21-MK-031 | HCS-S6-029 | ND-R5-004 | BUDGET_OVERRUN 依賴已失效的 budget hard caps；與無配額定案衝突，核銷/superseded。 |
| C21-MK-032 | HCS-S6-030 | ND-R8-004 | INTENT_CONFLICT exception class 已存在且 fail-closed 有 tests；無 gap，核銷。 |
| C21-MK-033 | HCS-S6-031 | ND-R8-004 | IRREVERSIBLE_ACTION exception class 已存在且 fail-closed；無 gap，核銷。 |
| C21-MK-038 | HCS-S6-036 | ND-R5-004 | budget hard caps／reserve-charge／anti-splitting 與無配額定案衝突；核銷/superseded。 |
| C21-MK-040 | HCS-S6-038 | ND-R8-004 | AES_POLICY_DECISION_V1 receipt hash-chain 已存在且 probed；無 gap，核銷。 |
| C21-MK-041 | HCS-S6-039 | ND-R8-004 | ODD private single owner scope 已存在且 fail-closed；無 gap，核銷。 |
| C21-MK-042 | HCS-S7-024 | ND-R8-004 | AMBP r23 manifest 17 檔 hash 0 mismatch；無 gap，核銷。 |
| C21-MK-043 | HCS-S7-025 | ND-R8-004 | INTENT-LEDGER／OWNER-INTENT-ANCHOR 存在，無新缺口；核銷。 |
| C21-MK-044 | HCS-S7-030 | ND-R8-004 | RESIDUAL-PREAUTH 與 pin/acceptor caps 已存在；無 gap，核銷。 |
| C21-MK-045 | HCS-S7-032 | ND-R8-004 | Owner acceptance 2026-12-29 與五條件對帳存在且 hash match；無 gap，核銷。 |
| C21-MK-046 | HCS-S7-033 | ND-R9-002 | R-01 FIXED_VERIFIED，封存 P1 證據在；無 gap，核銷。 |
| C21-MK-047 | HCS-S7-037 | ND-R9-002 | R-05 FIXED_VERIFIED_IN_P1_FREEZE_PROTOCOL；無 gap，核銷。 |
| C21-MK-048 | HCS-S7-039 | ND-R9-002 | R-07 FIXED_VERIFIED；無 gap，核銷。 |
| C21-MK-049 | HCS-S7-043 | ND-R9-002 | R-11 FIXED_VERIFIED；無 gap，核銷。 |
| C21-MK-050 | HCS-S7-044 | ND-R9-002 | R-12 FIXED_VERIFIED；無 gap，核銷。 |
| C21-MK-051 | HCS-S7-045 | ND-R9-002 | R-13 FIXED_VERIFIED；無 gap，核銷。 |
| C21-MK-052 | HCS-S7-049 | ND-R5-001 | CARD21 已建 PATCH_BASE 修補與機械 baseline patch gate；舊 seed 已落地，核銷。 |
| C21-MK-053 | HCS-S8-001 | ND-R9-002 | 34feeb09/1118 檔舊 subject 已被 1bd8cf88/1130 取代；歷史證據，核銷。 |
| C21-MK-054 | HCS-S8-002 | ND-R9-002 | p2 closure 舊 digest/freeze 已被 CARD21 新 closure 取代；核銷。 |
| C21-MK-055 | HCS-S8-003 | ND-R9-002 | 舊 969 passed pytest 封存與新一輪 989 passed 已入帳；舊列核銷。 |
| C21-MK-056 | HCS-S8-005 | ND-R9-002 | 舊 8-event residual chain 已由 CARD21 64-event chain 取代；核銷。 |
| C21-MK-061 | HCS-S9-001 | ND-R9-003 | P2 tag/plugin ZIP/tree 已實際重算並與 pin 相符；無 gap，核銷。 |
| C21-MK-062 | HCS-S9-002 | ND-R9-003 | 現行 installed cache 已刷新到 901 檔 P2 tree；舊 r23 824 drift 已解，核銷。 |
| C21-MK-063 | HCS-S9-003 | ND-R9-003 | restore drill／readback／P1 LKG pins 已存在且重算；無 gap，核銷。 |
| C21-MK-064 | HCS-S9-004 | ND-R9-003 | worktree clean、tag/HEAD 差異由 seal policy 解釋；無 gap，核銷。 |
| C21-MK-065 | HCS-S9-005 | ND-R9-003 | doctor LF/CRLF tree variants 已實際接受／拒錯樹；無 gap，核銷。 |
| C21-MK-066 | HCS-S9-007 | ND-R9-003 | doctor LF-hash seed current-state 已重驗，Muse 舊 LF defect 關閉；無 gap，核銷。 |

## 1 withdrawn（外計）

| carrier | stable_id | baseline ID | 處置 |
|---|---|---|---|
| C21-MK-003 | HCS-S1-007 | ND-R5-003 | CARD21 R tie 已 withdraw 至 residual；不列 66 active、73 分母或施工批。 |

## 分母凍結

- queue 67＝66 active＋1 withdrawn；active 66＝29 實質＋37 核銷。
- 加 5 VT＋2 封閉生成/fuzz＝**73 active**。
- orphan rows：**0**；所有 74 筆（含 withdrawn）均掛至少一個九維基線 ID。
- **表列口徑**：`QUEUE-ROW-ADJUDICATION.tsv` 共 74 資料列＝67 QUEUE＋5 OWNER_TICKET_VT＋2 EXPANSION_EXTRA；以 `source_kind=QUEUE` 篩選才是 67（29 實質＋37 核銷＋1 withdrawn）。`EXTRA-VT-FIX-SHAPE.tsv` 另列 7 筆 VT/extra。
