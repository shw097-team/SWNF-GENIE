# 卡38 RCA 與修補紀錄

> 對應 `06_獨立審查報告.md` 的 v1–v3；每項記根因、修補、回歸證據。最終 blocking 0。

## 1. 修補帳

| Finding | RCA（根因） | 修補 | 回歸證據 |
|---|---|---|---|
| B1 digest 不一致 | 編制後多次重編，手動抄錄舊 digest；未把 bundle digest/content_digest 設 final gate | 重編後以 `bundle/bundle.json` 為唯一來源更新 AMBP §16.1 與 `04` G-C38-01，並出 `DELIVERY-MANIFEST.json`；v3 人工複算 | `bundle.json`=`bf005dee…`、content `c882ba9a…`；`compiler-v1-receipt.json` ok；06 §4 |
| B2 activation 自相矛盾 | 把「Owner 接受一次」錯誤延伸到 capability activation policy gate | 所有 stage 晉級改為 fresh `ActivationDecision`；G-C38-01 只接受藍圖；不再有預授權自動晉級字樣 | `02` §10.1/10.2、`01` §4.6、`04` §2；v2/v3 RESOLVED |
| B3 egress 未擋回收 worker | 只在 submission 驗 fencing，漏掉 worker 直接呼叫 side effect 的窗口 | 增 egress gate：副作用前以 AES/LAFE effect executor 原子驗 active lease/epoch/token；先寫 `EFFECT_INTENT`+idempotency；F33+AC-10 | `02` §7.3；`ACCEPTANCE` AC-10；v2/v3 RESOLVED |
| B4 假跨 DB 交易 | 把 `issue_ticket`/`issue_grant` 各自 `BEGIN IMMEDIATE` 誤當可包在外層交易；禁改 AES 下無落點 | 改冪等兩步：ticket→grant，grant 的 active-lease 唯一衝突為勝負權威；grant 後缺 event 可由 recovery 補寫但不得先派工；不盜寫 AES 表 | `02` §7.2.2；`AC-09`；v2/v3 RESOLVED |
| B5 接受後證據失效缺口 | 只定義進 accepted 前 evidence，未做版本監測/失效撤回/下游阻斷 | 新增 `EvidenceBinding`、`EVIDENCE_BOUND/INVALIDATED/REVERIFY_REQUIRED`、`REVERIFY_REQUIRED` 狀態與下游 `BLOCKED_BY_INVALIDATED_DEP`；F34/F35 | `02` §8.4、§6；AC-14；v2/v3 RESOLVED |
| B6 Hermes 第二控制面 | 想把 Hermes 當「殼」，忽略其本身就帶 SQLite board + dispatcher + done，與不新增 scheduler/DB 衝突 | 全部改為**不導入、不接 adapter**；只借原子 claim/dependency/reclaim 形狀；外部工具直接導入保持 0 | `01` §4.4、`02` §9/§13、`04` R-C38-05、`05`、EXTERNAL §3；bundle SBB/AC-22；v2/v3 RESOLVED |
| B7 Board→AES 映射缺失 | 只寫抽象 claim 協議，未指定 mission/plan/task/lane/activation 與 `issue_ticket` 無 task_id 的選卡問題 | 新增 §7.2.1 單卡 BDU：deterministic mission/plan/activation、`task_id=card_id`、unique lane；IOEL 單一發票者；active cap 重建；錯卡 abort；TRUE_GATE 無 BDU；AC-09 更新 | `02` §7.2.1、TRACE BR-09、AC-09、PACK03/04；v3 RESOLVED |
| M1 shadow 判準不可雜湊 | 判準只寫在敘述，未成機讀原檔/未進 bundle | 建 `policies/SHADOW-BOARD-1.json`（SHA `92990438…`），PACK03/04 嵌 digest/數值 | 政策檔啟用；AC-17；v2/v3 RESOLVED |
| M2 高風險獨立性 | 「同模型不得單獨放行」無欄位/門檻/測試 | CardContract 加 `independence_requirement`；ReconciliationReceipt 加 `independence_level/calibration_id/calibration_status/allowed_risk_ceiling`；高風險 same-model 拒（F36） | AC-06/08、`02` §7.4；v2/v3 RESOLVED |
| M3 GateAddendum 不完整 | 只說開新卡，缺事件/狀態/BoardRevision/雙決策 | 補 §8.5：`GATE_ADDENDUM_PROPOSED`→BoardRevision→Owner addendum decision→gate action fresh decision；F20/F37 | AC-13、TRACE BR-12、events；v2/v3 RESOLVED |
| M4 trigger unknown 漏口 | 只對 risk-relevant unknown 保守，其他决策 fact unknown 可掉 NO_BOARD | BT/1 改任一決策 fact UNKNOWN→OPEN_BOARD；NO_BOARD 僅全部 facts 已知為否 | `02` §3、BR-01、AC-01；v2/v3 RESOLVED |
| M5 source hash drift | 研究期間 AES 並行更新 `CURRENT-STATUS.json`，未重取 manifest | 重取 34 檔 SHA，manifest 加 `resnapshot_utc`、`changed_since_initial_snapshot`；本文只引最終快照 | `LOCAL-SOURCE-MANIFEST.json` 34/34 重算一致；01 §5; v2/v3 RESOLVED |
| M6 observability 不足 | 只有「量四數」概念，無欄位/公式/寫入者/門檻/超門動作 | 建 `policies/OBSERVABILITY-1.json`（SHA `3b8ed209…`）；AMBP §12.1 固定 8 指標定義/角色/門檻/動作 | AC-25、TRACE BR-24、PACK03；v2/v3 RESOLVED |
| N1 32/37 不一致 | 批量改 37 漏欄位/段落 | 全量掃描統一 37（AMBP/04/05/TSV/PACK04） | `rg 32` 0 命中；v3 RESOLVED |
| N2 例/AC 漏 independence | 主表已加欄位但例與 AC 未同步 | 補最小例 `"independence_requirement":"AUTO_ORACLE"`；AC-06 改必填/負測 | v3 RESOLVED |
| N3 事件 enum 漏 | §8.5 引入事件但 §6.2 未列 | 加 `BOARD_REVISION_ACCEPTED`, `GATE_ADDED` | v3 RESOLVED |
| N4 AC-01 未同步規則 | 舊文字「缺 facts 且涉風險」 | 改任一決策 fact UNKNOWN→OPEN_BOARD；負控同步 | v3 RESOLVED |
| m1 event 名不一致 | TRACE/來源名誤用 `COMPLETION_ACCEPTED` | 全改 `RECONCILIATION_ACCEPTED` | v2/v3 RESOLVED |
| m2 薄 PROMPT 範圍/平行不精確 | 只說寫 board，漏 pyproject；忽略 DAG depends_on | 改「只准寫 dag.tsv 各 WP 精確 write_scope（WP-07 專寫 pyproject/cli）」；改依 depends_on 分波平行 | v2/v3 RESOLVED |
| m3 對帳/路徑/計數/狀態 | 對帳自稱「先獨立成稿」無時間戳；repo metadata 計數、版本前綴、TASKS 未更新、discovery conflict empty | 03 改 SAME_SESSION_BOUNDED；13→15 metadata/13 release；修 v1.0；加 ENV-01 conflict 進 bundle；更新 TASKS | discovery conflicts=1；v2/v3 大部分，TASKS final 於本輪更新 |

## 2. 最終回歸／自檢

1. `pa_ases_cli.py compile` 後 `compiler-v1`：`ok=true`、6 members exact、`bundle_digest=bf005dee…`、`content_digest=c882ba9a…`；`scope_state=OPEN`；`intent_status=UNVERIFIED_LEGACY`（已列 R-C38-15）。
2. TRACE ↔ ACCEPTANCE ↔ bundle-sources：25 req / 25 AC；無未知或未引用 AC；DAG 9 WP 無環、依賴皆存在、write_scope 無重疊。
3. 政策檔 SHA：`SHADOW-BOARD-1.json=92990438…fdc6`、`OBSERVABILITY-1.json=3b8ed209…7622`；與 AMBP/PACK 一致。
4. 本地 manifest：34/34 hash 重算一致；`CURRENT-STATUS.json` drift 已標。
5. CKRS `report-audit`：missing_dimensions=[]、errors=[]（見 `ckrs-run/report-audit.json`）。
6. `06` v3：BLOCKING=0，ACCEPT。

## 3. 尚未證（不造假）

見 `04_殘餘與真門清單.md` 的 R-C38-01..16；尤其：未有實作/故障注入真跑、外部工具未安裝、預印本未重現、同模型審查 bounded、domain policy 細節待各領域補、gen1 Owner acceptance 仍 pending。
