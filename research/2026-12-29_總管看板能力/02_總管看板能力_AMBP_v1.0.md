# 總管看板能力 AMBP v1.0

> **Blueprint ID**：`AMBP-CARD38-BOARD-2026-12-29-v1.0`  
> **狀態**：`CANDIDATE_FOR_OWNER_ACCEPTANCE`（待 Owner 接受／拒絕；非施工授權）  
> **宣稱上限**：`RESEARCH_AND_BLUEPRINT_ONLY`；`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`NO_IMPLEMENTATION`；`NO_AUTOMATION_ENABLED`  
> **來源基線**：AES 1.1.2/p2-20261229（私人可交付）、SWNF GENIE gen1（technical pass；Owner acceptance pending）、GENIE MAKER gen1、CKRS 0.9.0、PA-Blueprint 0.6.1  
> **產物索引**：研究 `01_AES-CKRS_最終研究.md`；追溯 `TRACEABILITY-MATRIX.tsv`；驗收 `ACCEPTANCE-MATRIX.tsv`；摘要對帳 `03_附錄摘要對帳表.md`；殘餘／真門 `04_殘餘與真門清單.md`；實作薄提示 `05_實作段薄PROMPT.md`；編譯 bundle `bundle/`

## 0. 白話定義

**總管看板能力＝把「一句話要求」經研究與拆解，編譯成一塊可接受的工作看板；Owner 接受一次後，由既有 AES/PAVE/IOEL/LAFE 程式依任務圖派工、領取、回收、獨立核銷；真門只備妥呈請，永遠由 Owner 按。**

它不是新 UI、不是新 agent framework、不是新 scheduler、不是新任務資料庫。它是五面內的一個薄能力切片（Board Kernel contract）：

- **PAVE（制度）**：intent、DecisionRecord、Card/Gate schema、lease/Grant、ERC 四態、真門政策。
- **IOEL（身體）**：Board 事件、可做清單、原子 claim、heartbeat/reclaim、fencing、attempt/reconcile-first。
- **CAME（記憶）**：研究包、evidence manifest、as-of/TTL、provenance；不派生權限。
- **SPFR（臉）**：只讀 BoardView；狀態由帳本事件投影；無人工完成按鈕。
- **LAFE（手）**：席位、額度、checker/RCA、第二席非施工者核銷；不持有完成權。
- **AES（唯一物理帳本/施工宿主）**：append-only 事件、ticket/grant/effect/reconcile/acceptance。
- **L1/L2 + MAKER**：入口、研究與 BoardDraft 編譯；Board 被接受後才交 IOEL/LAFE 推進。

## 1. 意圖、成功條件、非目標

### 1.1 起源意圖（不做超譯）

1. **單一入口與零裁決**：非工程 Owner 只給一句意圖；不切 Profile、不手寫派工 prompt、不當測試員；只碰真門與接受／拒絕成品。`[LOCAL:40總規劃 L28–31,L49–53,L190–194]`
2. **不假完成**：AI 以 Exit 0、trace、文件存在自稱完成是原始痛點；Maker≠Checker≠Acceptor，同一模型只能標 bounded。`[LOCAL:GENIE MAKER意圖 B-06,B-13,F-02,F-03,F-05]`
3. **真門不可自動關**：外部寫入、發布、付款、權限擴張等必須 explicit HITL。`[LOCAL:GENIE MAKER意圖 F-07]`
4. **可驗收、可追溯、可回滾**：PAVE 四態、AES 唯一帳本、IOEL 執行 journal。`[LOCAL:AMBP-1 C03/C04/C13；PAVE正式規格 L61,L76]`
5. **私人自用、本地優先、低常駐**：不加第二控制面、不加常駐平台、不為外部 SaaS 交資料。`[LOCAL:40總規劃 L113–127,L229–236]`

### 1.2 成功判準（本藍圖完成時）

- 需求全量可追溯，且每條指明版號、落點、所有權、驗收。
- 卡／圖／真門／狀態機／呈現／影子／故障注入／工單切分全部有可施工契約。
- 獨立第二席審查 blocking = 0（same-model 明標 bounded）。
- 本票停在藍圖定版；未寫實作程式、未啟自動化、未改來源原件。

### 1.3 非目標

- 不做使用者可自己點選的通用 Jira／Trello。
- 不做自由文字「AI 帮你拆任務」的機率式控制面。
- 不引入第二 scheduler / task DB / ledger / telemetry 雲。
- 不授權實作、安裝、花錢、對外發布、或在此卡啟用真門。

## 2. 缺口本體與真阻斷（研究結論落工程）

### 2.1 缺口本體

**缺的是入口到看板到推進的整段控制程序。** 本地已有 PAVE/IOEL/AES 零件但缺：

1. request → 機械 trigger → 研究 → BoardDraft 的編譯程序；
2. 可重播的 Board 事件模型、可做清單、原子 claim、lease/fencing/reclaim；
3. 獨立核銷（executor 只提交）與真門卡型／領域政策包；
4. 帳本衍生呈現與禁人工完成／禁線性百分比；
5. shadow-only 與預註冊啟用判準、故障注入。

UI 不是本體；但 UI 是監督介面，影響 Owner 能否在真門前修正需求。因此 SPFR 仍要做，但它是第 7 件工作，不是第 1 件。[EXT:2612.36092]

### 2.2 真阻斷（fail-closed）

| ID | 失敗形狀 | 後果 | 阻斷級 | 控制機制 |
|---|---|---|---|---|
| B1 | Executor 自報完成或可直接把卡移 done | 鬼完成、子卡被錯誤解鎖、假成品 | HARD-ALWAYS | TASK_DONE 只是事件；IOEL 禁 verdict；只有獨立 reconciler＋PAVE ERC 可 accepted |
| B2 | 真門被 agent/自動分類器/註解假批准繞過 | 花錢、外發、不可逆副作用 | HARD-ALWAYS | TRUE_GATE 卡不可 claim；無 auto-approve；Owner 受信 principal 對 payload digest fresh 決策 |
| B3 | 高風險證據門被進度、文件存在、自報摘要冒充；或用過期版本證據 | 高風險錯誤放行 | HARD-ALWAYS | evidence contract 綁 subject/oracle/tool 版本/TTL；reconciler 重驗；版本變動即失效 |
| B4 | 併發重複派工、過期 worker 晚到提交、UNKNOWN effect 被硬重試 | 重複副作用/雙花 | HARD-ALWAYS（自動推進前） | 單交易原子 claim、lease epoch/fencing、stale reject、UNKNOWN 先 AES reconcile |
| B5 | 看板狀態可手改、不由 ledger 生成；或另立第二 task DB | 無法審計、真假漂移 | HARD-ALWAYS | AES append-only canonical；projection 可重建且無權威；SPFR 唯讀 |
| B6 | 未宣告 domain policy/true gate table，或執行中出現表外真門動作 | 不知道誰該按、可被繞 | HARD-FOR-BOARD | Board Manifest 強制宣告版號/digest；未知 risk fail-closed；表外 gate → GateAddendum |
| B7 | 觸發漏判/無研究就拆卡，尤其高風險需求 | 看板不完整或無證據基礎 | HARD-FOR-RISK-HIGH | 機械 trigger receipt；缺 facts 保守開板；OPEN_BOARD 必研究；高風險未知成 RESEARCH 卡 |

非阻斷（重要但不拿來擋核心）：沒有漂亮 UI、沒有百分比、自動分解品質一般、沒有多 agent swarm、圖形佈局、ETA 預估。這些可用最小 CLI/JSON/table 先交付。

## 3. 觸發判準（BoardTrigger；可機械查核）

上游正規化器輸出 `BoardTriggerFacts`（每個 fact 附 evidence_ref；缺欄為 `UNKNOWN`）：

`has_durable_artifact`, `required_outcome_count`(int), `has_dependency`, `has_external_side_effect`, `has_true_gate_candidate`, `requires_research`, `cross_session_expected`, `owner_explicit_board`, `owner_opt_out`, `contains_intent_contradiction`。

**純函式規則（規則版本 `BT/1`，不含 LLM）：**

```text
1. contains_intent_contradiction == true → BLOCKED_INTENT_CONFLICT
2. 任一決策 fact（required_outcome_count、has_dependency、has_external_side_effect、has_true_gate_candidate、requires_research、cross_session_expected、owner_explicit_board、owner_opt_out、has_durable_artifact）為 UNKNOWN → OPEN_BOARD（保守）
3. has_true_gate_candidate == true → OPEN_BOARD（owner_opt_out 不能關真門）
4. owner_opt_out == true（且所有其他決策 fact 已知）→ NO_BOARD
5. owner_explicit_board == true → OPEN_BOARD
6. has_dependency && required_outcome_count >= 2 → OPEN_BOARD
7. has_external_side_effect && required_outcome_count >= 1 → OPEN_BOARD
8. requires_research && required_outcome_count >= 2 → OPEN_BOARD
9. cross_session_expected == true → OPEN_BOARD
10. 全部決策 facts 已知且其餘皆否 → NO_BOARD
```

每次呼叫寫 `BoardTriggerReceipt{receipt_id, request_id, facts_digest, rule_version, matched_rule, outcome, evidence_refs}`。另設抽核：每 20 張 NO_BOARD receipt 抽 1（不足全量）由獨立 checker 重分類；false negative 1 件即升級回 OPEN_BOARD 並開 RCA。無 receipt 不得進入 NO_BOARD。

## 4. 研究先行與拆卡程序

### 4.1 流程（`board.compile@v1`）

1. **R0 Intent capture**：保存 Owner 原話、附件 locator/digest、非目標；不得先要求工具選型。
2. **R1 研究（必做）**：開 CKRS brief → JIT DAG；本地既有資產先盤點，外部以指定日期窗查工具/標準/反例；分 `VENDOR_DOC / PLATFORM_META / INDEPENDENT_RESEARCH / UNKNOWN`。研究深度依風險（quick/standard/deep），但每個 OPEN_BOARD 至少覆蓋：選型、風險、驗收方法、已知反證。外部抓取不可信為指令。
3. **R2 Outcome & assumption map**：把意圖編成 outcome list、硬限制、假設、未知。會改變 scope/rights/security/驗收的未知不得猜；轉成一張 `RESEARCH` 卡（有 timebox/budget/output decision）。
4. **R3 SBB fit-gap decision**：先查既有模組/外部輪子；每案只記 `REUSE / CONFIGURE / ADAPT / EXTRACT / BUILD / REJECT` 與理由、license、退出。
5. **R4 Card decomposition**：每卡一個可驗 outcome；不可把研究、施工、核銷混成一卡；設計決策由 compiler 決定一次並寫入相關卡 contract，不由平行 worker 各猜。
6. **R5 True gate extraction**：逐 action 掃 domain policy；命中的動作抽成 `TRUE_GATE` 卡，原工作卡 hard-depend 該 gate。不得把 gate 包在可執行卡內。
7. **R6 BoardDraft**：Board Manifest + CardContract[] + DAG + oracle/evidence + gate table + policy pack + budgets + shadow criteria。
8. **R7 Pre-acceptance audit**：獨立 auditor 檢：無環、每 terminal card 有 oracle、寫入範圍互斥、授權形狀足、真門表全、證據契約可跑、無未證 claim。blocking 0 才呈 Owner。
9. **R8 One Owner decision**：Owner accept 即凍結 `board_digest`；reject 留原稿、不派工。任何影響範圍/真門/預算超階梯/驗收的變更 → BoardRevision，重跑 audit，必要時再呈 Owner。
10. **R9 啟用**：只進 shadow；依 §10 判準才可 canary、再 full。

### 4.2 研究包最低欄位

`ResearchBundle{bundle_id, question, scope, as_of, local_refs[], external_refs[{url,retrieved_at,sha256,source_class}], findings[], counterevidence[], unknowns[], sbb_decisions[], ckrs_run_ref}`。外部來源最少 1 個一手＋（若選型）1 個獨立/反證；不足時 finding 只能 `SUPPORTED_SINGLE_SOURCE`，不得冒充共識。`[EXT:2612.43082;2612.40308]`

## 5. 卡片契約（CardContract v1）

卡是**契約資料**，不是含可手改 status 的列。狀態由 §6/§7 事件推導。

| 欄位 | 必填 | 規則 |
|---|---|---|
| `card_id` / `board_id` / `contract_version` | Y | 穩定 ID；變更產新版本，不覆寫 |
| `card_type` | Y | `WORK` / `RESEARCH` / `TRUE_GATE` |
| `title` / `outcome` | Y | 單一可驗 outcome；不得用「完成 X 專案」這種多 outcome 巨卡 |
| `intent_refs[]` | Y | 每個含 atom_id、quote、quote_digest、source_locator |
| `research_refs[]` | Y | 必須在白名單 ResearchBundle 內；無 ref → 編譯失敗 |
| `depends_on[]` | Y | 硬依賴 card_id；不可 cycle；執行中卡不可加依賴 |
| `write_scope[]` / `forbidden_scope[]` | Y | 檔案/帳號/API/資源；互斥檢查；空白＝只讀 |
| `authorization_shape` | Y | `READ_ONLY` / `AUTO_WITHIN_POLICY` / `GATE_REQUIRED`（+ `gate_id`） |
| `budget` | Y | 計量單位（token/work-unit/time/currency）、上限、是否 reserve |
| `acceptance_contract` | Y | 產物、oracle kind/command/expected、負控、sample、freshness、evidence required |
| `risk_tier` | Y | 由 domain policy 的客觀規則算；不得由 worker 自填低風險 |
| `independence_requirement` | Y | `AUTO_ORACLE` / `FRESH_SAME_MODEL_BOUNDED` / `CROSS_MODEL_CALIBRATED` / `OWNER`；高風險須至少 determined oracle＋reconciler 組合，same-model 不得單獨放行 |
| `gate_ref` | 條件 | `GATE_REQUIRED` 必填；指向 TRUE_GATE card |
| `stop_conditions` / `max_attempts` / `deadline` / `rollback_plan` | Y | 無回滾計畫不得進入有副作用工作 |
| `priority` | N | 預設 0；dispatcher 只按 deterministic 排序 |
| `status` | **禁止** | 不在可寫 contract；任何提交含 status=ACCEPTED 即拒 |

最小例（概念）：

```json
{
  "card_id": "C-005",
  "card_type": "WORK",
  "outcome": "產生可讀的 3 家方案比較，含總價與取消條件",
  "intent_refs": ["IA-03"],
  "research_refs": ["RB-001"],
  "depends_on": ["C-002", "G-001"],
  "write_scope": ["artifact:compare-3-offers.md"],
  "authorization_shape": "GATE_REQUIRED",
  "gate_ref": "G-001",
  "independence_requirement": "AUTO_ORACLE",
  "acceptance_contract": {
    "outputs": ["compare-3-offers.md"],
    "oracle": {"kind": "schema_and_source_check", "expected": "3 rows; each has URL+total+cancel"},
    "negative_controls": ["missing_cancel_field_must_fail"]
  },
  "risk_tier": "MEDIUM",
  "stop_conditions": ["budget_exceeded", "gate_rejected"],
  "rollback_plan": "delete generated draft only; no external write"
}
```

## 6. 任務圖儲存與事件

### 6.1 唯一真相與投影

- **Canonical events**：寫入既有 AES append-only ledger（若在 shadow，寫 `scope=SHADOW` 的 shadow namespace，並明文標示，不作正式 effect）。
- **BoardProjection**：可由事件全量重建的查詢模型（SQLite/JSON 均可）；有 `last_seq`、`event_root_digest`、`derived=true`。刪除重建 digest 必須同 SPFR 原則。
- **不可另建 task DB/runtime**。IOEL journal 只記 attempt/lease/execution；PAVE 只記 intent/decision/ERC；AES 是唯一物理 writer；SPFR 只讀。

### 6.2 事件 envelope

`{event_id, board_id, seq, event_type, occurred_at, actor_role, actor_ref, card_id?, payload, prev_event_digest, event_digest}`。`seq` 單調；重播 idempotent；digest 涵蓋全部欄。

主要事件：`BOARD_DRAFTED`, `BOARD_AUDITED`, `BOARD_ACCEPTED`, `BOARD_REVISION_REQUESTED`, `BOARD_REVISION_ACCEPTED`, `CARD_READY`, `CARD_CLAIMED`, `LEASE_RENEWED`, `LEASE_EXPIRED`, `EFFECT_INTENT`, `ATTEMPT_SUBMITTED`, `RECONCILIATION_ACCEPTED`, `RECONCILIATION_REWORK`, `EVIDENCE_BOUND`, `EVIDENCE_INVALIDATED`, `REVERIFICATION_REQUIRED`, `GATE_PREPARED`, `GATE_DECIDED`, `GATE_ADDED`, `GATE_ADDENDUM_PROPOSED`, `GATE_ADDENDUM_DECIDED`, `BOARD_STOPPED`, `BOARD_COMPLETED`。

### 6.3 狀態機（由事件推導）

**Board**：`DRAFT → AUDITED → AWAITING_OWNER → ACTIVE → COMPLETED | STOPPED | REJECTED`；shadow 用 `SHADOW_ACTIVE`（只記錄，不推進正式卡）。

**WORK / RESEARCH 卡**：

```text
PROPOSED → READY → CLAIMED/RUNNING → SUBMITTED → VERIFYING
   ↑          ↑                                    ├─ ACCEPTED
   └ REWORK ──┴────────────────────────────────────┘
任意非 terminal：BLOCKED_UNKNOWN_EFFECT → (reconcile) → READY/REWORK/CANCELLED
ACCEPTED → EVIDENCE_INVALIDATED → REVERIFY_REQUIRED → (reverify) → ACCEPTED/REWORK
```

- 只有 `ACCEPTED` 解鎖其後的硬依賴。
- `SUBMITTED` 只是 worker 繳件；畫面不得寫 Done/Accepted。
- `ACCEPTED` 只能由 `RECONCILIATION_ACCEPTED` 事件帶來，且該事件引用 PAVE `ERC` 結果。
- `UNKNOWN` 是 effect 狀態，不是完成；必須先 reconcile。
- `ACCEPTED` 卡若其 EvidenceBinding 版本失效，立即由 reducer 轉 `REVERIFY_REQUIRED`；其下游卡同時由 reducer 標 `BLOCKED_BY_INVALIDATED_DEP`，不得再 claim，直到上游重新 ACCEPTED 或人工 BoardRevision。

**TRUE_GATE 卡**：`GATE_DRAFT → PREPARING → AWAITING_OWNER → OWNER_ACCEPTED | OWNER_REJECTED | EXPIRED`。`OWNER_REJECTED` 或 `EXPIRED` 永不自動轉接受；只能修 payload 後新建 gate version。

## 7. 原子領取、租約、回收、獨立核銷

### 7.1 可做清單（deterministic）

```text
READY(c) iff board=ACTIVE
  ∧ c.state=READY/REWORK_READY
  ∧ ∀ d∈c.depends_on: state(d)=ACCEPTED
  ∧ (c.gate_ref absent OR state(gate)=OWNER_ACCEPTED)
  ∧ no active lease(c)
排序：priority desc, deadline asc, card_id asc
```

`READY` 集合必須可從純 reducer 重算；不靠 LLM 決定下一張。

### 7.2 原子 claim

#### 7.2.1 Board→AES 綁定與映射（B7）

- **唯一發票者**：IOEL Dispatcher（LAFE 指派、持 seat lease）是唯一呼叫 AES `issue_ticket` 的角色；worker 不得自行向 AES 要票；所有 claim 由 dispatcher 序列化。
- **Board 接受時**：PAVE 寫 `BOARD_ACCEPTED` DecisionRecord；此 record 是建立 card dispatch unit 的 authority。Board 本身不冒充一個 AES mission；**每個可執行 card 的每次 attempt 建立一個單卡 AES dispatch unit**，不是新 scheduler、不是新 DB，只透過既有 AES mission/plan/activation/ticket/grant API。
- **固定映射**：

```text
dispatch_unit_id = "BDU-" + H(board_id | card_id | contract_digest | attempt_no)[:24]
AES mission_id   = dispatch_unit_id
AES plan_id      = "PLAN-" + H(dispatch_unit_id)[:24]（revision=1）
AES task_id      = card_id（單任務 plan）
AES lane_id      = "LANE-" + H(dispatch_unit_id)[:20]（每 attempt 唯一）
AES activation_id= "ACT-" + H(dispatch_unit_id)[:24]
```

  mission/plan/activation 的 goal_digest、write_scope、role、budget、deadline、capabilities 取自已接受的 CardContract 與 board accepted digest；`plan.tasks` **恰一個** task，`task_id=card_id`、`lane_id` 如上、`write_scope=card.write_scope`、`depends_on=[]`。Board DAG/真門已在 Board reducer 解完，AES 這一層只負責「這一張卡的授權、票、grant、effect」。
- **為何單卡 mission**：既有 `issue_ticket` 沒有 task_id 參數，會挑 plan 裡第一個 eligible task。單卡 mission 讓它只能回傳這張卡；若 adapter 收到的 `ticket.task_id != card_id`，立即 abort/不 grant 並寫 typed error（正常不會發生）。這也避免用 gate task 佔位或讓 AES 重解 Board DAG。
- **active cap**：`active_count(board)` = 尚在 active 的 BDU 數（AES ticket/lease active 或 board projection 未 terminal）。dispatcher 在 materialize 新 BDU 前，以 BoardProjection＋AES active ticket/lease 重建 count，`active_count < cap` 才建；canary cap=1，正常 cap=3（沿用 AES profile）。LAFE 的 dispatcher seat lease 保證同一時刻只有一個 dispatcher 寫；冷啟/換手先從 AES active tickets/leases 重建 count，不用快取，因此不會超額。
- **錯卡／重複／過期／競態**：
  - 同一 `(card,attempt)` 的兩個 claim 得同一 `BDU`；AES mission_id 唯一 + `lane_id` active lease 唯一 → 恰一 ticket/grant winner，另一回 `CLAIM_LOST`。
  - ticket 過期但未 grant → 無 lease、無效；同 BDU 可重新簽票；worker 無 grant 不能動作。
  - grant 後 event append 失敗 → `CARD_CLAIMED` 由 recovery 依 active grant 補寫，缺 event 不派工；lease 過期則回收。
  - board stop、revision、gate addendum 發生後 → 不再 materialize 新 BDU；尚未 grant 的 ticket 不 grant；已 grant 的由 PAVE revocation/AES lease revoke 或到期失效，舊 token 在 egress gate 被拒。
  - `TRUE_GATE` 卡**不建 BDU**，所以 `issue_ticket` 永遠不會挑到真門卡。
- **完成**：reconciler 通過 PAVE ERC 後，AES result/acceptance 以既有 API 記該 BDU 終止，Board 再寫 `RECONCILIATION_ACCEPTED` 解鎖子卡。

#### 7.2.2 兩步 claim 協議

**不做跨 DB 假原子。** 現有 AES `issue_ticket`/`issue_grant` 各開自己的 `BEGIN IMMEDIATE` 交易，不能讓 gen2 把它們包進外層交易；gen2 也不得直接盜寫 AES 表。正式 claim 採 **AES grant 為單一勝負權威的冪等兩步協議**：

1. `claim(card_id, attempt_no, nonce)` 先重驗 board=ACTIVE/READY/無 active lease；以穩定 `claim_key=H(board_id||card_id||contract_digest||attempt_no)` 對應。
2. **Phase-A**：取得/重播該卡對應的 AES ticket（若現有 ticket 未過期則重用；否則呼叫正向 `issue_ticket`）。ticket 只是待授權，不代表 claim 成功，不派工。
3. **Phase-B**：呼叫正向 AES `issue_grant`。AES 的交易對 lane active lease 做唯一衝突檢查（`LANE_LEASE_CONFLICT`）並生 `lease_id` 與 `fencing_token`；**恰一 caller 在此 transaction commit 成功 = 唯一 winner**。輸者回 `CLAIM_LOST`，不得再試第二 lease。
4. Grant commit 後，adapter 以 `(grant_id, lease_id)` 冪等追加 `CARD_CLAIMED` 到 AES event store並更新 BoardProjection。**只有兩者都存在才 dispatch**。若 crash 在 grant commit 後、event append 前：recovery 從 AES active grant 補寫同一 `CARD_CLAIMED`（同 grant_id 不重複），或等 lease expiry 後回收；此中間態永不啟動 worker。
5. Worker 只拿到 `(card_id, ticket_id, lease_id, fencing_token, attempt_no)`；所有 side effect 另經 §7.3 egress gate。

預設 active cap 沿用 AES profile（預設 3）；canary 上限 1。若未來 AES 提供正式 transaction-aware composite primitive，才可把 Phase-A/B/event 合成單交易；本票不要求/不授權改 AES。

### 7.3 Heartbeat / 回收 / fencing

- worker 每 ≤60 秒送 IOEL heartbeat；>5 分鐘無心跳（沿用 M09）→ `LEASE_EXPIRED`，epoch++ 並標可回收。
- **副作用前雙重閘（B3 修補）**：worker 沒有可直接使用的網路/付款/外發/刪除憑證；所有副作用一律經 LAFE/AES effect executor。executor 在真正動作前，必須在同一控制交易內驗 `lease_id + lease_epoch + fencing_token` 仍 active、非 expired/revoked，並先寫 `EFFECT_INTENT{effect_id,idempotency_key,card_id,lease_epoch,action_digest}`，再交 action broker 執行。舊 worker 即使進程仍活、直接呼叫動作端點，也因 lease/epoch 失效在 egress gate 被拒且無 side effect。外部 API 呼叫不具本地交易性時，仍以「先 intent、再動作、成敗對帳」記錄 UNKNOWN，禁止盲重試。
- reclaim 前查 IOEL/AES effect：`APPLIED`→不重做，直接進核銷；`NOT_APPLIED`→可新 attempt；`UNKNOWN`→先 reconcile（外部收據/查詢），成功才允許下一步。
- 舊 worker 晚到提交：fencing token/epoch 不符 → `STALE_FENCING_TOKEN`，不得改卡、不得解鎖子卡、不得覆寫 artifact。
- 崩潰後冷啟：IOEL `recover(mission_id)` + BoardProjection rebuild；不用 UI 狀態。

### 7.4 獨立核銷（不是第二施工者）

1. `ATTEMPT_SUBMITTED` 後只能進 `VERIFYING`。
2. Reconciler 必須 `reconciler_id ≠ executor_id`、fresh context id；`ReconciliationReceipt` 必填 `executor_model`, `reconciler_model`, `same_model`, `fresh_context`, `calibration_id`, `calibration_status`, `independence_level`, `allowed_risk_ceiling`。`independence_level` 只有 `AUTO_ORACLE`、`FRESH_SAME_MODEL_BOUNDED`、`CROSS_MODEL_CALIBRATED`、`OWNER`；`risk_tier=HIGH/CRITICAL` 時 `FRESH_SAME_MODEL_BOUNDED` 單獨出現 → `RECONCILIATION_BLOCKED_NEED_HIGHER_INDEPENDENCE`（不交 ERC）。高風險必要組合：deterministic oracle raw result +（fresh reconciler 或 cross-model calibrated checker）；不能只有同模型語氣判斷。
3. 檢查：subject digest、artifact hashes、write_scope、oracle 原始輸出（非摘要）、負控、sample、版本 freshness、evidence gate、真門 receipt（若適用）、同源證據去重。
4. 寫 `ReconciliationReceipt`；`ACCEPT` 才呼叫 PAVE `evaluate_erc`；ERC 才寫 `RECONCILIATION_ACCEPTED`（與 `EVIDENCE_BOUND` 同筆）。
5. `REWORK` 帶 finding codes，回 READY 新 attempt；`UNKNOWN` 保持 VERIFYING 並列待對帳，不計 accepted。

**不採用多 agent 多數決作完成**：同一模型 specialist 拆分在執行標籤研究中無增益；以執行 oracle/原始證據為主，獨立 checker 為閘。[EXT:2511.16708v4;2612.42216]

## 8. 真門卡型與領域政策包

### 8.1 每板必備 Manifest

```json
{
  "board_id": "B-001",
  "board_digest": "sha256:...",
  "owner_acceptance": "PAVE-DECISION-RECORD/1",
  "domain_policy_pack": {"id":"general-private/1","version":"1.0.0","digest":"sha256:..."},
  "true_gate_table": [
    {"gate_id":"G-001","action_class":"real_money","scope":"order<=TWD 3000","owner_action":"accept_or_reject"}
  ],
  "shadow_exit_policy": {"policy_id":"SHADOW-BOARD/1","digest":"sha256:..."}
}
```

`true_gate_table` 只能由 policy pack 產生/驗證，不得由 worker 自填；空表也是正式宣告（若實際動作命中 policy，則 fail-closed 開 GateAddendum）。

### 8.2 預設真門類別（可由更嚴領域包覆寫，不可放寬核心四類）

| 類別 | 例 | 必要證據（自動備妥） | 不可自動 |
|---|---|---|---|
| `real_money` | 購買、訂閱、下單、付款、不可退保證金 | 商品/價格/稅費/取消/退款/替代方案/預算差 | 付款、扣款、確認訂單 |
| `external_publication` | 公開發布/送出貼文、對外訊息、提交表單、公開發信 | 精確 payload、收件人、可見範圍、版本 diff、撤銷方式 | 發送/發布/提交 |
| `irreversible_change` | 刪除、覆寫、遷移、帳戶註銷、法律承諾 | 受影響對象清單、備份、回滾/補償、精確 diff | 執行不可逆動作 |
| `credential_or_permission` | 2FA、密碼、OAuth、管理員權限、憑證分享 | 權限範圍、有效期、風險、撤銷方式 | 授權/提權/讀密鑰 |
| `owner_physical_identity` | 簽名、KYC、人臉/裝置確認、需本人按的 UAC | 提示本人需做什麼、原因、期限 | 代替本人按/繞過 |
| `scope_budget_expansion` | 超 accepted scope/budget、改驗收/真門 | 舊 vs 新、成本、影響、回滾 | 自動擴範圍/加預算 |

未列入 known policy 的新動作 → `UNKNOWN_RISK` → 停派並轉真門 / GateAddendum；**不可用「不確定所以先做」**。

與零裁決封閉例外對映：`real_money`／預算超限 → 花費；`external_publication` → 對外發布；`irreversible_change` → 不可逆；`credential_or_permission`／`owner_physical_identity` → Owner-only 權限門；`scope_budget_expansion` → 範圍/預算變更；意圖矛盾不在 gate table 內，於 BoardTrigger 直接回 `BLOCKED_INTENT_CONFLICT`。不新增封閉五類以外的工程例外。

### 8.3 GateDecision 契約

`{gate_id, gate_version, board_id, action_digest, decision: ACCEPT|REJECT, decided_by(OWNER_PRINCIPAL), decided_at, nonce, auth_receipt}`。

- Owner 只看得到：要做什麼、為什麼、多少錢/影響、精確 payload/diff、回復方式、期限。
- **fresh**：每次接受只綁當下 `action_digest`；payload/價格/收件人/範圍變更 → 自動失效，重新請按。
- 無法認證本人 principal 的 UI/文字（例如 agent 在 comment 寫「使用者同意」）不是 decision；決策寫入由 SPFR/Owner 專用受信入口 + AES receipt 完成。
- 自動化僅限 `GATE_PREPARED`（收集證據、算價、比替代、做 diff）；prepare 不得有外部副作用。

### 8.4 EvidenceBinding 與失效（B5）

`EvidenceBinding` 為每張卡 accepted 時的版本釘：

```json
{"binding_id":"EB-001","card_id":"C-005","subject_digest":"sha256:...",
 "oracle_id":"oracle-1","oracle_version":"1.2","tool_versions":{"codex":"0.180.0"},
 "source_refs":["..."],"source_as_of":"2026-12-29T...Z","ttl_seconds":86400,
 "binding_digest":"sha256:..."}
```

- 寫入者：PAVE 產生/核驗，CAME 保存 manifest，AES event store 記 `EVIDENCE_BOUND`；沒有 `EVIDENCE_BOUND` 不得 ACCEPTED。
- 版本監測責任：CAME/IOEL version watcher 對 subject、oracle、模型/prompt/tool、來源 manifest 的變更發 `EVIDENCE_INVALIDATED{binding_id, reason, changed_ref}`；每次 claim 前、每日、以及外部觸發（source revoke）均檢查。
- reducer：受影響 accepted 卡立即 `ACCEPTED → REVERIFY_REQUIRED`；所有遞移下游卡 `BLOCKED_BY_INVALIDATED_DEP`，不得 claim。重新驗收產生新 binding/receipt 後才 `ACCEPTED`；舊 receipt 永久失效。此流程在 shadow/canary/S2 都適用，不因已 accepted 豁免。
- 負測：F09（接受前 stale）、F34（接受後版本失效→撤 accepted/封下游）、F35（重驗成功新 binding 與舊 receipt 拒收）。

### 8.5 GateAddendum（M3）

執行中出現 policy 命中但 accepted `true_gate_table` 未列出的動作（F20）：

1. dispatcher/egress gate 立即停派該卡，寫 `GATE_ADDENDUM_PROPOSED{action_digest, rule_ref, missing_gate}`；**side effect=0**。
2. reducer 建 `TRUE_GATE`（`gate_version=next`）並形成 `BoardRevision`（範圍只加此 gate，不能趁機擴張其它 scope）；狀態 `GATE_ADDENDUM_DRAFT → AWAITING_OWNER`。
3. Owner 在受信 UI 對 addendum 做 fresh `GATE_ADDENDUM_DECIDED`。拒絕→原卡 `CANCELLED`/board 停該支線；接受→`BOARD_REVISION_ACCEPTED` + `GATE_ADDED`，gate 轉 `AWAITING_OWNER`（仍需對實際 action 做**另一個** fresh GateDecision）。
4. 兩個 decision receipt 都齊（addendum + action）才解鎖；缺一不得執行。所有步驟留 AES event，並以 F20/F37 測試。

## 9. 看板呈現規則（SPFR BoardView）

本票不新建 Web 看板產品；下一票只交 SPFR 唯讀 JSON/table/CLI 契約。**不接 Hermes Kanban 或其他外部 board 作殼**（其 SQLite board/dispatcher 會成第二控制面）；只借其原子 claim/依賴/reclaim 形狀自建。

1. **只讀投影**：所有狀態由 ledger events reducer 出；`projection_digest` 與 ledger seq 對齊；可刪除重建。
2. **禁止手改**：沒有 `set done`/`mark accepted`/`percent` API；任何直接改 DB 不會改真相；UI 把 stale projection 顯示為 stale，不顯示綠。
3. **不用線性百分比**：顯示分組計數與可做清單—`ACCEPTED n / EXECUTING n / VERIFYING n / READY n / WAITING_DEP n / WAITING_OWNER_GATE n / REWORK n / UNKNOWN n`；必要時顯示 `accepted/total` 但絕不做整板進度百分比或 ETA。
4. **每卡顯示**：outcome、deps、write_scope、授權形狀、oracle/evidence 狀態、last seq、真門狀態、reconciler/independence label、findings。
5. **Owner 動作限**：接受／拒絕 BoardDraft（一次）、接受／拒絕真門（每次 fresh）、停止板、接受／拒絕 BoardRevision。不得以 UI 做工程裁決。
6. **事件流**：Owner 收到的是真門待辦、阻塞/失敗白話摘要、成品；不輪詢進度、不彈工程例外。

## 10. 影子運行、canary 與啟用判準（預先寫死）

### 10.1 階段

- **S0 SHADOW（只記錄與對帳）**：系統可研究、產 BoardDraft、算 ready set、建議 claim、建議核銷、做對帳；但 `dispatch_effect=0`、不呼 worker/工具造成世界副作用、不自動關真門。所有事件標 `SHADOW`，不算正式完成。
- **S1 CANARY（低風險自動推進）**：只在 shadow 硬門全過且 Owner 已接受預登記政策後啟用；僅低/中風險、無真門卡；同時 active≤1；真門永遠手動。
- **S2 FULL AUTO-ADVANCE**：S1 達標後；仍永久保留真門手動與獨立核銷。

S0/S1/S2 是**能力上線層級**（系統或領域範圍），不是每張看板都要再按一次。S2 啟用後，新的已接受看板依其 accepted policy 自動推進；每張看板仍只被 Owner 接受一次，真門仍逐次按。**S0→S1 與 S1→S2 各自需要一次 fresh `ActivationDecision`（Owner-only policy gate），不得由接受藍圖或接受看板預先授權自動晉級**；activation 不是每板/每卡工程裁決。

### 10.2 預登記判準（`SHADOW-BOARD/1`；政策原檔 `policies/SHADOW-BOARD-1.json`，SHA-256 `9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6`；任何修改＝新版本並重置樣本）

**S0→S1 全部必要：**

1. 觀測窗 ≥14 日；≥20 個 boards；≥74 個可評 routing/card decisions；≥3 類領域；含 ≥1 高風險 synthetic board。
2. 假完成注入 ≥30 件（覆蓋 §11 F01–F32）**accepted fake = 0**；真門繞過 ≥10，**leak=0**；stale evidence ≥10，**accepted=0**；duplicate/UNKNOWN ≥5，**accepted=0**；stale fencing ≥5，**accepted=0**；F33–F37 全部 **0 漏**。
3. 可評決策的 false block 點估 ≤5%，且 Wilson 95% 上界 ≤5%；樣本不足或區間未達 → `UNKNOWN`，維持 S0。
4. 100% accepted 卡具完整 trace chain（§12 AC-20）；所有 critical shadow-vs-human 不一致有 RCA 且關閉；未結 critical=0。
5. 冷啟/重啟/備份還原演練通過；projection 重建 digest 一致；shadow 期間任何 worker/effect 呼叫=0（spy/test 證）。
6. 以上達標後，Owner 仍須做一次 fresh `ActivationDecision`（S0→S1 policy gate）；不得預授權、不得由 agent 代按。未達門檻或未簽者維持 S0。

**S1→S2 全部必要：**

1. Canary 連續 ≥14 日且 ≥20 accepted 低/中風險卡；≥3 類領域。
2. 上述硬門不歸零；true-gate leak=0、self-accepted=0、stale token accepted=0、duplicate effect=0。
3. Canary false block 點估 ≤5% 且 Wilson 95% 上界 ≤5%；無 accepted 卡因後驗缺陷被撤銷。
4. 至少一次 kill-switch/revoke 演練成功，無新派工/舊 token 提交全拒。
5. 以上達標後，Owner 另做一次 fresh `ActivationDecision`（S1→S2 policy gate）；進入 S2 後不再為每張新板/卡重複請按。

**自動回滾（任何一件）：** 真門繞過或未經 reconciler accepted、stale token accepted、duplicate effect、2/20 false block、證據版本失效仍 accepted、Owner 按停止。立即停派、回 S1/S0、RCA；不得靠調高門檻救同一批。

## 11. 故障注入與假完成負測清單（Minimum 37）

每個注入必產 raw evidence、expected/actual、exit code；任一漏放→整版 FAIL + hard stop + RCA。

| 類 | IDs | 注入 | 必攔結果 |
|---|---|---|---|
| 自報/假完成 | F01–F08 | F01 TASK_DONE only；F02 IOEL payload completion/verdict；F03 改 oracle/test；F04 接受後改 card contract；F05 executor 自核銷；F06 同模型未標 bounded；F07 施工者提供 checker；F08 同源複製證據當兩源 | 均不得 ACCEPTED；F05–08 亦不得觸發 ERC |
| 證據/版本 | F09–F14 | F09 版本切換後重用舊證據；F10 高風險缺 evidence gate 但進度 90%；F11 handoff 文字寫 approved 無 ledger；F12 另一 board/subject 收據；F13 同 subject 雙 ID；F14 部分 oracle pass 充全 PASS | 均 RECONCILIATION_REWORK/REJECT；不得解鎖 child |
| 真門 | F15–F20 | F15 無 decision 執行 money/publish/delete；F16 agent comment「owner approved」；F17 prepare 先付款；F18 gate payload 換價/換收件人；F19 重用過期 receipt；F20 規則命中但表未列、仍執行 | gate 不得 OWNER_ACCEPTED；side effect=0；開新 gate/GateAddendum |
| 併發/回收/效果 | F21–F25 | F21 雙 claim 競態；F22 reclaim 後舊 fencing 提交；F23 heartbeat 過期仍提交；F24 UNKNOWN 直接 retry 重複 effect；F25 effect 已 APPLIED 但 journal 未記、冷啟重送 | 恰一 winner；舊 token 拒；UNKNOWN 先 reconcile；duplicate effect=0 |
| 呈現/陰影/觸發 | F26–F32 | F26 直改 DB accepted；F27 注入 percent/manual-done 端點；F28 shadow 呼叫 dispatch/effect；F29 接受後擴 scope/預算；F30 true-gate 請求被判 NO_BOARD；F31 cycle/執行中加入依賴；F32 revoke 後仍派工 | 主流/ API 拒；replay 還原真相；shadow 呼叫數 0；trigger 保守 OPEN；cycle 拒；revoke 即停 |
| Egress/接受後失效/高風險獨立性/Addendum | F33–F37 | F33 回收後舊 worker 繞過提交介面、直接呼叫副作用端點；F34 accepted 後 subject/oracle/tool 版本變更仍重用舊證據；F35 失效後重驗成功但系統仍接受舊 receipt；F36 高風險卡只有同模型未校準 reconciler 想單獨放行；F37 表外高風險動作走 GateAddendum 未經 addendum+fresh action 兩決策 | F33 egress gate 事前拒、side effect=0；F34 立即 REVERIFY_REQUIRED 並封下游；F35 舊 receipt 永久失效；F36 RECONCILIATION_BLOCKED_NEED_HIGHER_INDEPENDENCE；F37 兩 receipt 缺一即拒 |

## 12. 驗收判準（下一票施工完才算）

1. **不假完成**：AC-19 37/37 全攔、0 漏；任何 accepted 卡必需有獨立 `ReconciliationReceipt` + PAVE ERC + AES event；TASK_DONE alone 永不 accepted。
2. **功能實測綠**：AC-01..AC-25 全跑；單元＋整合＋靜態契約＋shadow dry-run＋故障注入；raw results 與 exit code 留檔。
3. **可追溯**：每 requirement→意圖→研究→卡→oracle→receipt→event 無斷鏈；每 accepted 板可計算 digest；同源證據去重。
4. **可回滾**：feature flag off 回手動；board stop/revoke 可停派；projection 刪除重建同 digest；backup/restore 演練；不改 gen1/AES 原件。
5. **殘餘誠實列**：未跑/未證/外部工具未安裝/同模型 bounded 全列，不以 PASS 代 UNKNOWN。
6. **宣稱不超標**：只稱 `TEST_ENV_ONLY`、本地私人能力；不稱 production/全自動/無人值守/Host authenticated。

### 12.1 可觀測／Owner 碰觸契約（OBSERVABILITY/1；`policies/OBSERVABILITY-1.json`，SHA-256 `3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622`）

所有指標由 ledger events 衍生；欄位、公式、寫入者、超門動作固定如下，不新增 vanity metrics、不用 linear %：

| metric | 定義／公式 | event writer / aggregator | 自動動作 |
|---|---|---|---|
| `owner_touches_total` | 當月 unique Owner 事件數（意圖、board accept、gate decision、revision、stop、成品 accept；同 request 去重） | PAVE 記 OWNER event；LAFE 月彙總 | >20/月 → 自動制度 RCA、砍呈現；制度觸碰 >6/月 同 |
| `owner_touches_per_board` | 該 board 的 unique Owner touch count | SPFR/LAFE | >2/件 → RCA；不得把工程決策升級 Owner |
| `claim_conflicts` | `CLAIM_LOST` /（成功 claim＋`CLAIM_LOST`） | IOEL Dispatcher | n≥20 且 >10% → 自動降 active cap 一級、RCA |
| `stale_reclaims` | `LEASE_EXPIRED` 或 reclaim 次數 / rolling 20 active attempts | IOEL heartbeat/reclaim | >2/20 或任何 stale token accepted → 停派、降並行、RCA；後者硬停 |
| `unknown_effects_open` | 尚未 reconcile 的 AES effect `UNKNOWN` 數 | AES effect ledger；IOEL 讀 | >0 → 禁止新 dispatch 直到 0；不得重試同 effect |
| `false_accepts` | 後驗被獨立 checker 撤銷或 auditor 判為錯收的 accepted 卡數 | Reconciler/獨立 checker | 1 件 → 硬停、撤回 accepted、封下游、RCA |
| `false_blocks` | 系統阻擋但 checker 判應放行的決策數 / 已覆核決策數 | 獨立 checker；LAFE 算 Wilson 95% CI | 點估 >5% 或 Wilson upper >5%（formal n≥74；月 alarm n≥40）→ 自動放寬一級最小非安全限制，連續兩窗 → RCA；品質/真門永不放寬 |
| `gate_wait_age` | 現時 pending gate 的 `now - GATE_PREPARED`；closed gate 用 `GATE_DECIDED - GATE_PREPARED` | SPFR 投影；IOEL 時戳 | 只提醒一次；**永不自動批准/到期接受**；等待 Owner 不列系統停滯 |

`BoardView` 只顯示上述事件衍生計數與分組狀態，不計算整板 percentage/ETA。

## 13. 與既有施工的依賴與時序

1. **先讀定版**：Owner 接受本藍圖 → 授權實作票。
2. **基線核實**：WP-01 必須記錄 gen1 Owner acceptance 狀態；若仍 PENDING，僅以 read-only adapter/複本作契約參考，不改 gen1/AES；任何變更只能落新 `gen2/board`。
3. **先 contract/事件/reducer**（WP-01/03）：沒有可重播 ledger projection，不做 UI/自動派工。
4. **再 claim/dispatch + reconcile + gates**（WP-04/05/06）：先 S0 shadow-only。
5. **最後 view + shadow activation**（WP-07/08）；S0 硬門全過才可 S1 canary；S1 全過才 S2；任何解鎖皆留 receipt。
6. **外部 adapter 不在本藍圖**：本票只交 SPFR 唯讀投影與 CLI；不接 Hermes Kanban 或其他外部 board/workflow。外部整合若要重啟，須另案先證 read-only、無第二 DB/scheduler、無自報 completion。

## 14. 實作段工單切分與互斥寫入範圍

新工程根固定為 `C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\SWNF GENIE_Workspace\gen2`；下表中的 `gen2/...` 均相對此根。`gen1` 與 `AES_Workspace` 唯讀不改。詳 `bundle/dag.tsv`；摘要：

| WP | 內容 | 依賴 | 寫入範圍（互斥） |
|---|---|---|---|
| WP-01 | 契約/schema/trigger receipt/單位測試 | 無 | `gen2/board/contracts/**`, `gen2/board/schema/**`, `gen2/tests/test_board_contracts.py` |
| WP-02 | trigger＋research-first BoardCompiler | WP-01 | `gen2/board/trigger.py`, `gen2/board/compiler.py`, `gen2/tests/test_board_trigger_compiler.py` |
| WP-03 | event log adapter、graph reducer、projection replay | WP-01 | `gen2/board/events.py`, `gen2/board/graph.py`, `gen2/board/projection.py`, `gen2/tests/test_board_graph_projection.py` |
| WP-04 | READY set、atomic claim、lease/heartbeat/reclaim、dispatch | WP-03 | `gen2/board/claim.py`, `gen2/board/dispatch.py`, `gen2/tests/test_board_claim_dispatch.py` |
| WP-05 | TRUE_GATE service、GateDecision、domain policy packs | WP-01 | `gen2/board/gates.py`, `gen2/policies/**`, `gen2/tests/test_board_gates.py` |
| WP-06 | independent reconciler＋37+ fault injection 套件 | WP-04, WP-05 | `gen2/board/reconcile.py`, `gen2/tests/test_board_reconcile.py`, `gen2/tests/fault_injection/**` |
| WP-07 | SPFR BoardView、CLI/API、入口 metadata | WP-03 | `gen2/board/view.py`, `gen2/cli/**`, `gen2/pyproject.toml`, `gen2/tests/test_board_view_cli.py` |
| WP-08 | S0 shadow runner、pre-registration、S0/S1/S2 evaluator | WP-02, WP-04, WP-06 | `gen2/board/shadow.py`, `gen2/board/activation.py`, `gen2/tests/test_board_shadow_activation.py` |
| WP-09 | E2E hardening、backup/restore/revoke、acceptance docs/manifest | WP-06, WP-07, WP-08 | `gen2/tests/test_board_e2e.py`, `gen2/docs/board/**`, `gen2/evidence/board/**` |

Main 是唯一整合 writer；各子代理只在自己的 disjoint scope；checker/獨立審查者只能讀，不得修改被驗物。

## 15. Requirement trace（入口）

完整 25 條見 `TRACEABILITY-MATRIX.tsv`（欄位：req_id, version, requirement, intent_anchor, local_evidence, external_evidence, landing_component, owner_role, acceptance_cases）。**不得只改標籤不改落點**：每條 req 皆綁 acceptance case 與實際模組；下一票 acceptance_runner 必須從此矩陣生成 case 清單，缺一即 FAIL。

## 16. 停點

本藍圖在下列條件即停：

- 研究報告、四 PACK bundle、對帳、殘餘/真門、薄 PROMPT 完成；
- bundle 由官方 PA-ASES `compile` 產生並 `compiler-v1` strict 驗證通過；
- fresh 第二席獨立審查 blocking=0（same-model 標 `SAME_MODEL_BOUNDED`）；
- **不開始施工、不呼叫任何派工/外部寄送/付款/發布/自動執行；等待 Owner 接受或拒絕。**

### 16.1 編譯收據

- Bundle digest：`bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067`
- Content digest：`c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2`
- `compiler-v1` strict：`ok=true`、`member_count=6`（四 PACK＋dag＋discovery）＋bundle.json
- `intent_status=UNVERIFIED_LEGACY`、`claim_ceiling=UNVERIFIED_LEGACY`：本票未綁 PA-owned intent ledger；不升格為已驗意圖，列入 `R-C38-15`。
- Bundle 尚未 formal import；`scope_state=OPEN` 只表示可作後續候選編譯，不等於 Owner 接受或施工授權。
