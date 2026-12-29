# baseline-v1.1 版本治理

> `claim_ceiling=TEST_ENV_ONLY`｜`baseline_version=baseline-v1.1`｜來源基線 `baseline-v1@sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`
> 本文件為治理本體；實作介面見 `CHANGE-CLASSIFICATION.tsv`、`FLYWHEEL-INTERFACE.md`、`DISCUSSION-DRAFT-NO-STANDING.md`。

## 1. 不可變與 additive

1. 每個基線版本是**整包不可變**：版本目錄、概念登記表、敘述基線、接口／門檻／帳本語意、追溯矩陣一起以 `BASELINE-MANIFEST.json` 與 `pack_digest` 封存。
2. 舊版只留不改；修正一律新增版本；回滾＝指向舊版 digest，不重寫舊 bytes。
3. 任何工單必須帶 `baseline_version`、`version_digest`、`concept_id`、`locator`、`claim_ceiling=TEST_ENV_ONLY`；不帶者視為漂移（見 `drift/`）。
4. 「凍結」分三對象且不可混用：源礦封存、提取升級基線、SUNF 本體（本票只交付第二者，且只到 `baseline-v1.1`）。

## 2. 變更分級

| 級別 | 變更面 | 版本格式 | 必要程序 | 進場條件 |
|---|---|---|---|---|
| **大版本（Major）** | 五契約／kernel 接口、門檻表、帳本語意、claim ceiling、不可變／帳本欄位 | `baseline-vN.0` | 提案→diff→AMBP／獨立審查→Owner 接受一次→封存讀回 | 舊版仍可回滾；接口變更需對帳表 |
| **小版本（Minor）** | 概念新增／刪除／處置翻轉、consumer 對位、conflict 新增／反轉 | `baseline-v1.x` | checker 獨立抽查過門＋共用收據 append；**附概念刪除清單** | 誤處置率 ≤5%；舊概念 ID 有映射；不得靜默消失 |
| **修訂版（Patch）** | 錯字、標點、定位格式、無語意變更的說明 | `baseline-v1.x.y` | 定位驗證＋diff 證明 semantic_empty＋receipt | 不改定義、不改 consumer、不改門檻；不得把錯字通道用於實質變更 |

### 概念進退同權
- 新增概念要 consumer＋定位＋定義＋抽樣；刪除概念要刪除清單、舊 ID→新狀態映射、理由碼與影響面。
- 退役／合併不得讓舊 ID 斷鏈：`concept-map-v1-to-v1.1.tsv` 保留每條 v1 ID 的處置與目標（若存在）。
- 概念翻轉（例如 PROVENANCE_ONLY→ADOPT_UPGRADED）屬小版本，不得走修訂版。

## 3. 批次改版與緊急修訂

1. **月度批次**：常態每月合併一批小版本；批次前跑全表規則掃描、D 三查、回歸題集、消費者抽樣、盲答可用性。
2. **緊急修訂通道**：只限意圖矛盾、錯誤規格會造成不可逆／安全問題、或 Owner 明文要求；由 Owner 直接指示啟動；仍需獨立 checker 過門、共用收據 append、封存讀回。
3. 緊急通道不得用來擴權、繞過帳本、改 claim ceiling 或把未過門概念升為規格。
4. 批次與緊急版都保留前版；不得原地覆寫。

## 4. 討論稿與法位

- 討論稿**無施工位**：不得作為規格、工單引用、驗收 oracle；只能在 provenance 通道作定案／被推翻的語意溯源（見 `DISCUSSION-DRAFT-NO-STANDING.md`）。
- 定案句與被推翻句的摘錄存放於 `state/deep-extraction.tsv`；只有進入 v1.1 概念登記且過 checker 的語意才可被基線正文引用。
- 哲學／倫理材料只作語意溯源，不轉工程權重；勢場梯度／吸引子若被壓成閘門／扣分，登錄為語意轉換（`semantic-conversions-v1.1.tsv`）。

## 5. 飛輪回流接口

飛輪只承認受保護事件，不由模型自述：

1. 使用回饋（工單執行、checker finding、RCA、殘餘到期）→ 寫入事件收據。
2. 事件分流：概念升降級提案（新概念／合併／退役／翻轉）→ 小版本流程；接口／門檻／帳本變更 → 大版本 AMBP 流程；錯字定位 → 修訂版流程。
3. 每次回流必須帶 `source_event_id`、`subject_digest`、`proposed_change`、`consumer`、`rollback_ref`。
4. 殘餘到期或補償失效 → 既有入口先重開，停在受影響 scope；不得直接改基線。
5. 飛輪不可自行改 claim ceiling，也不可把 popularity／model self-score 升格為證據。

## 6. 宣稱邊界與版本標籤

- 所有 v1.1 本地宣稱 `TEST_ENV_ONLY`、`host_authenticity_verified=false`、`production_release=false`；`private_deliverable_accepted` 只由 Owner 接受後成立。
- 對外發布、public main/tag、package release 另過發布門；v1.1 只推本地 bare remote。
