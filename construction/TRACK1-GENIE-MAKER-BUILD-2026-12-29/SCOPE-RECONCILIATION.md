# SCOPE RECONCILIATION — Track1 主票

> Ticket：`TRACK1-GENIE-MAKER-BUILD-2026-12-29`｜Goal：`G-TRACK1-FULL-AMBP-2026-12-29`｜宣稱上限：`TEST_ENV_ONLY`｜Owner acceptance：`PENDING_OWNER`
> 凍結檔：`MUST-PASS-FREEZE.json`（原 36 條）＋`MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json`（Owner additive → 42 條、17 工作項）。

## 1. 原意／總規劃 → 本票工作 → 不做清單

**原意錨點**：軌一＝GENIE MAKER→SWNF GENIE 建造線；Gen1 薄四件＋量測（R4、55 列 45/0/10）與 L1~L3 骨架已結案接受，作證據與接口輸入；本票蓋完整形，量測決定升格、不擋建造；世代＝里程碑非停點。

| 本票工作（全量） | 狀態 | 主要證據 |
|---|---|---|
| T00 開工範圍對帳、輸入 pin、分母凍結 | DONE | `evidence/input-pins.json`、本檔、`MUST-PASS-FREEZE*.json` |
| T01 完整版 AMBP（36 條＋6 GBRAIN additive） | DONE | `AMBP/AMBP-FULL.md`、`AMBP/CLAUSES.tsv`、`AMBP/TRACEABILITY-MATRIX.tsv` |
| T02 照 AMBP 施工完整形 | DONE | `IMPLEMENTATION/geniefull/**` |
| T03 42 驗收案例實跑 | DONE (42/42) | `evidence/acceptance/**`（exit 0） |
| T04 軌三消費支援包＋盲答 | DONE | `TRACK3-ACTIVATION/CONSUMER-SUPPORT/**`、`BLIND-ANSWER-DRILL/**` |
| T05 引用閘/lint 真工單＋真違規語料＋漂移五數 | DONE | `evidence/track3/citation-gate.json`、`TRACK3-ACTIVATION/drift-five-numbers.json` |
| T06 假陰性第二批 | DONE | `evidence/track3/false-negative-batch2.json`（120 樣本、與首批不重疊、種子 20261229） |
| T07 衝突異法第二輪＋S3 軌三格對帳包＋治理候選 | DONE | `evidence/track3/conflict-round2.json`、`TRACK3-ACTIVATION/S3-TRACK3-CELL-RECONCILIATION.json`、`GOVERNANCE/CANDIDATE-v1.1+track1-001/**` |
| T08 真供件 shadow（軌二真件＋真工單） | DONE（PASS） | `MEASUREMENT/shadow/SHADOW-RESULT.json`；n=116、誤擋 0、繞過 0、假完成 0 |
| T09 checker 全新隱藏卷盲測 | DONE（PASS） | `MEASUREMENT/checker-blind/**`；bad 30/30、clean FP 0/30 |
| T10 MAKER 正式送審退回率 | DONE（PASS） | `MEASUREMENT/maker-formal/**`；n=20、returned=0、return_rate=0.0 |
| T11 UNKNOWN 10＋殘餘 30 處置；L1~L3 C2 複驗；R-FLEET 觸發 | DONE | `MEASUREMENT/unknown-residual/**`、`MEASUREMENT/l1l3-c2-recheck/**` |
| T12 S3 三軌對帳定版判定 | DONE（HOLD） | `MEASUREMENT/s3-determination/S3-DETERMINATION.json` |
| T13 ACC-2 readiness drill＋呈請包；soak 首窗 | DONE | `MEASUREMENT/acc2-readiness/**`、`MEASUREMENT/soak/**` |
| T14 第二席獨立審查→blocking 修到 0 複驗 | DONE | `second-seat/**`（見最終輪 verdict） |
| T15 封存讀回還原；HANDOFF／接受卡；共用收據 append；FINAL-REPORT | DONE | `seal/**`、`HANDOFF.md`、`ACCEPTANCE-CARD.md`、`FINAL-REPORT.md`、`state/shared-receipt-append.json` |
| T16 Owner additive 2026-12-29：GBRAIN/CAME 完整承接＋C-37..42＋delta 重驗 | DONE（True） | `AMBP/ADDENDUM-01-GBRAIN-CAME.md`、`IMPLEMENTATION/geniefull/gbrain.py`、`evidence/gbrain/**` |

**不做清單（全部遵守，無越界）**：不啟用 ACC-2 enforce；不組裝 SUNF 本體；不做 E12 解碼本體／基線重建／P1 修復；不改 AES／source／基線／軌二／軌三／Gen1 原件；不代簽 owner_acceptance；不對外發布；不花真錢；不碰憑證值；跨軌問題只入 `REPAIR-QUEUE.tsv`。

## 2. 軌一歸屬矩陣列核對（CKRS 三軌總執行方案升級版 2026-12-29，Owner 已接受定版）

| 資產／工作 | 歸屬 | 本票讀寫 | 核對 |
|---|---|---|---|
| GENIE MAKER→SWNF GENIE 完整 AMBP／實作／驗收／量測／S3 判定 | 軌一（本票） | 只寫本票目錄 | PASS |
| E12 解碼、supply-v3、shadow backflow 接收 | 軌二 | 唯讀消費 | PASS（僅讀，未改） |
| baseline-v1.1、版本治理、飛輪 | 軌三 | 唯讀消費 | PASS（未改；pack digest 重算相符） |
| L1/L2/L3 艦隊骨架、R-FLEET、T08 補送包 | L1~L3 | 唯讀消費 | PASS（只複驗 C2、評估 R-FLEET） |
| AES control plane、P1/P2 | AES | 唯讀消費 | PASS（未修 P1、未動 source） |
| 共用收據帳 | 共用 | 僅 append 本票 segment | PASS（既有 bytes 不變） |

## 3. 輸入讀回（唯讀）

- Gen1 SWNF／MAKER HANDOFF、量測 R4 EXIT-REPORT、EXIT-GATE：已讀；`55 列 PASS 45／FAIL 0／UNKNOWN 10`；殘餘 30 筆；ACC-1 shadow n=90（官方 R4）。
- 軌三 baseline-v1.1：`306 收養／21 衝突（全 RESOLVED）／173,554 ID 映射`；pack digest 重算 = `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`；manifest sha256 = `dcc90b0d2624438b9245ff48e3c693f6bca6550d0d0e27a016f1ed9fc6eadf1a`；Owner 已接受（post-acceptance receipt 存在）；172,411 條 PROVENANCE_ONLY 禁用為規格。
- L1~L3 HANDOFF／CLOSEOUT：Owner 已接受結案；R-FLEET-01~06 照帳；T6 C2 prior=UNVERIFIED（read denied）。
- 軌二 closure：供件 `supply-v3` finalized envelope（現行 manifest sha `92db40b087a211d2bd62c2fd205212c8785fd89461c58aa0290e7f739d81ed53`、115 件、effective_n 83、INTENT final pass）；closure 根目錄無最終 HANDOFF／EXIT-GATE（快照時）。
- P1：CLOSEOUT-REPORT 宣稱 all five conditions met（converged tag `v1.1.2-p1-20261228-converged`）；P2 `IN_PROGRESS`（AES-P2-UPGRADE-2026-12-29-01）；本票未修 P1/P2。
- Track2 S3 準備包自述缺口：G4 DESIGN_ONLY、E1 NOT_RUN、166 正式 AC NOT_RUN、value-field/術語/V5.5 缺口、12 OPEN_HOLD。
- 關鍵輸入 pins 共 42 筆，全部存在；雜湊見 `evidence/input-pins.json`。移動靶：Track2 supply-v3 於本票期間多次原地重生（b3896e1d → 8b618b95 → 92db40b0，3 個 snapshots；現行 shadow 綁 `92db40b087a211d2bd62c2fd205212c8785fd89461c58aa0290e7f739d81ed53`），見 `evidence/recheck-loop/TRACK2-RECHECK-LOG.jsonl`；已重跑 shadow 並記錄。

## 4. 分母與 must-pass（執行前凍結、事後不縮樣）

- 工作項：17（T00–T16；原 16＋Owner additive T16）
- AMBP：14 章／42 條款（原 36＋GBRAIN/CAME 6）
- 驗收案例：42；實跑 42/42，exit=0，subject digest `sha256:140655d71b86c9a1a05cbe7e98185f5095cd72c39e9a1f79f5902366de80d332`，raw stdout sha256 `129d736d33e576f061220eb318136ab318f41bfdfab5cc01b729e2b876ef7fb8`
- Gen1 55 列：45/0/10（未改；UNKNOWN 10 維持 UNKNOWN）
- Gen1 殘餘：30（未假關閉）
- 軌三：306 收養／21 衝突／172,411 PROVENANCE_ONLY 禁規格
- 軌二供件：115 件／effective_n 83（≥74）
- 本票 shadow 認證分母：116 真件（115 supply-v3＋1 真工單）；bad-control 另列不混分母
- 本票 hidden 盲測：60（bad 30／clean 30）
- 本票 MAKER 正式送審：20
- 本票新殘餘：17

## 5. 外部依賴與 recheck

Track2 closure 最終封存、真流量、soak 時鐘、P1/P2 狀態、ACC-2 enforce 授權、S3 CG-19 授權、異碟目標：全部作 recheck 迴圈輸入；本票不假裝已滿足、不縮範圍。
