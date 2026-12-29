# Board Kernel 架構（AMBP v1.0 L2 切片）

> 宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜本票不啟用 S1/S2、不做真派工。

## 1. 模組落點（全部在 gen2/，gen1/AES/research 唯讀）

| 面 | 模組 | 職責 |
|---|---|---|
| 契約 | `board/contracts/common.py`, `models.py`, `schema_validate.py`, `baseline.py`, `observability.py` | Canonical JSON/digest、CardContract v1、BoardManifest、ResearchBundle、GateDecision、EvidenceBinding、ReconciliationReceipt、ActivationDecision、BoardEvent 驗證、九維基線契約與結構化退回、OBSERVABILITY/1 聚合 |
| Schema | `board/schema/*.schema.json`（10 份） | 版本化 JSON Schema |
| Adapter | `board/contracts/adapters/gen1_adapter.py`, `aes_adapter.py` | gen1 PAVE/IOEL/SPFR 唯讀邊界；AES BDU 單卡映射、reconcile record 格式、S0 shadow port 與測試用 in-process AES-equivalent port |
| 觸發／編譯 | `board/trigger.py`, `board/compiler.py` | BT/1 十條純函式＋receipt＋NO_BOARD 抽核；research-first R0–R7、真門抽取、編譯期風險分級、九維基線退回（零 dispatch） |
| 事件／圖 | `board/events.py`, `board/graph.py`, `board/projection.py` | append-only 事件鏈、狀態機 reducer、READY set、投影刪除重建同 digest、手改投影偵測 |
| 領取／派工 | `board/claim.py`, `board/dispatch.py` | 兩步 claim（ticket→grant 單一勝負）、BDU 映射、lease epoch/fencing/heartbeat/reclaim/revoke、active cap、egress gate（副作用前雙重閘、idempotency、UNKNOWN reconcile-first） |
| 真門／證據 | `board/gates.py`, `policies/**` | TRUE_GATE 不可 claim、gate prepare 零副作用、fail-closed trusted-entry、payload-bound/單次消費、GateAddendum 兩決策、EvidenceBinding 版本失效、core six 政策包 |
| 核銷 | `board/reconcile.py` | 非施工者 fresh reconciler、independence/risk gating、deterministic oracle raw run、負控、同源去重、PAVE ERC 呼叫、trace chain |
| 呈現 | `board/view.py`, `cli/board_cli.py` | 唯讀 SPFR BoardView、分組計數、無線性百分比/ETA、Owner 動作限、CLI/table/JSON |
| Shadow／啟用 | `board/shadow.py`, `board/activation.py` | S0 shadow runner（零 dispatch/effect）、stop/revoke 演練、SHADOW-BOARD/1 pinned evaluator、Wilson CI、fresh ActivationDecision、S1/S2 flag 預設 off |

## 2. 真相與投影

- canonical 事件落 `EventStore`（JSONL hash chain，`scope=SHADOW` 為 shadow namespace）。依 AMBP §6.1 正式版本由 AES append-only ledger 承接；本票 S0 只寫 shadow namespace，不寫 AES。
- `BoardProjection` 只由事件重算（`derived=true`, `authoritative=false`）；刪除重建 digest 一致；手改投影檔無效且被 `verify_projection` 判 stale/tampered。
- 無第二 task DB/runtime/scheduler/ledger（AST 掃描確認無 sqlite3/外部控制面套件 import）。

## 3. 真門 fail-closed

- `GateService` 永遠需要 trusted-entry verifier；預設 `FailClosedVerifier` 全部拒絕。文字、comment、環境變數皆不能批准。
- 測試用 `SyntheticTestVerifier` 只接受帶 `test_only=true`、`trusted_entry=SYNTHETIC_TEST_ENTRY` 的 receipt，且回傳 receipt 明確標 `test_only=true`；不是正式憑證。
- 決策綁 `action_digest`（payload digest）、gate_version、board_id；nonce 單次消費；重放/過期/改價/改收件人全拒；REJECT/EXPIRED 永不自動接受。
- `true_gate_table` 未列或未知風險 → fail-closed 開 GateAddendum；需 addendum fresh decision + 另一份 fresh action decision 才解鎖。

## 4. S0 shadow 與 activation

- S0：只記錄 BoardDraft/建議 claim/建議核銷/對帳；`dispatch_effect=0`、worker/effect calls=0、不自動關真門；stop/revoke 演練通過。
- `SHADOW-BOARD/1` digest 釘死 `9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6`；樣本不足/區間未達 → `UNKNOWN` 留 S0；門檻修改需新版本並重置樣本（舊 sample digest 不符 → `SAMPLE_RESET_REQUIRED`）。
- S1/S2 程式碼可測，但全域 `FEATURE_FLAGS` 全部 false；S0→S1/S1→S2 需 fresh Owner `ActivationDecision`，預設 verifier fail-closed，agent 無憑證可產生。
