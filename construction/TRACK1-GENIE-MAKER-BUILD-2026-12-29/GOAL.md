# GOAL — 軌一主票：GENIE MAKER → SWNF GENIE 完整版 AMBP 建造

> Ticket：`TRACK1-GENIE-MAKER-BUILD-2026-12-29`｜Goal ID：`G-TRACK1-FULL-AMBP-2026-12-29`
> 宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`formal_qualification=false`｜`production_release=false`｜`public_release=false`
> Owner acceptance：`PENDING_OWNER`（本票不代簽；Gen1 `owner_acceptance=PENDING_OWNER` 併入本票接受卡一次呈請）
> 寫入邊界：只寫 `SWNF_Workspace\TRACK1-GENIE-MAKER-BUILD-2026-12-29\**` 與 `SWNF_Workspace\SHARED-RECEIPT-ACCOUNT.jsonl` append-only。軌二／軌三／基線／源礦／Gen1／AES／source 全程唯讀消費。

## 意圖錨點

軌一＝GENIE MAKER → SWNF GENIE 建造線。Gen1 薄四件＋量測（R4、55 列 45/0/10）與 L1~L3 骨架已結案接受，作證據與接口輸入；**本票蓋完整形，量測決定升格、不擋建造**。世代＝里程碑非停點；薄形是第一里程碑非範圍上限。

## 本票做什麼（全量，不切片）

1. 開工範圍對帳：原意／總規劃→本票工作→不做清單；核對軌一歸屬矩陣列；讀回 Gen1/量測 HANDOFF、軌三 baseline-v1.1（306 收養、21 衝突、pack digest `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`，不直引源礦，172,411 條 provenance-only 禁用為規格）、L1~L3 與 R-FLEET-01~06、軌二結案 SESSION 供件現況、P1/P2 狀態；凍結分母與 must-pass。
2. 編制完整版 AMBP：AMBP-1 擴至完整形（GENIE 升級版四件、MAKER 完整形、五件家族擴張、L1/L2/L3 本體與薄形遷移條款、fabric/入籍/E12 接口契約、驗收條款與案例、追溯矩陣）；含基線改版 digest 變動觸發 delta 重驗條文。
3. 照 AMBP 施工完整形：逐條追溯落地；驗收案例逐條實跑（真實入口／exit code／raw stdout sha256）；缺陷 LOOP 內 RCA 修補回歸至出口門全過。
4. 軌三啟用驗證（併入本票驗收項）：消費支援包（306 分類入口、21 衝突口徑、敗者詞彙、引用格式、只靠基線盲答）、引用閘/lint 真工單＋真違規語料＋注入對照、漂移五數首期帶分母（無真消費事件標「沒人用」不冒充「沒漂移」）、假陰性第二批（分層、不重疊、種子入帳）、衝突異法第二輪（不同方法、未決候選逐項裁決入回歸題集）、S3 軌三格對帳包（明標軌三格 PASS≠S3 過門）、保存收尾（ACL／雜湊／封存讀回／還原；異碟無授權只產可搬移封存包＋殘餘）、版本治理／provenance 升格／飛輪回流首跑 additive 小版本候選（二席複核後入帳生效，不直改現行基線）。
5. 量測升格門：真供件 shadow（軌二真件＋真工單；認證分母只計真件；誤擋≤5%／樣本≥40／繞過穿透 0／假完成 0 為 S3 enforce 判定判準）、checker 全新隱藏卷盲測（重封入帳）、MAKER 正式 AES 送審真退回率、UNKNOWN 10 列與殘餘 30 筆處置、L1~L3 T6 接手 C2 複驗與 R-FLEET 補送觸發（P1 clean 後 delta 重驗入 recheck）、S3 三軌對帳定版判定、ACC-2 enforce 備妥演練＋呈請包、soak 量測站架設首窗。
6. 第二席獨立審查 blocking 修到 0 複驗；封存＋讀回＋還原演練；HANDOFF 與接受卡（UNKNOWN 誠實揭露）。

**Owner additive 2026-12-29（併入本票，不重啟、不改範圍停點）**：GBRAIN 資料腦明文列項——以 CAME 引擎實作、承接 SWNDF 九條語意規則（命名鏈 SWNDF 概念母體→GBRAIN 產品面→CAME 技術實現，Owner 2026-12-27 定版），主張 schema（來源/法位/有效時間/信心/狀態）、多時態權威、未驗收不寫入、內部語意模型對帳協議列入 AMBP 條款 C-37..C-42 與驗收案例 ACC-37..ACC-42；不得以 Gen1 CAME 薄核修補冒充完整承接。已觸發受影響條款 delta 重驗（`MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json`、`evidence/gbrain/DELTA-REVALIDATION.json`）。回報單列 GBRAIN/CAME 承接判定。

## 不做（明確邊界）

不啟用 ACC-2 enforce；不組裝 SUNF 本體；不做 E12 解碼本體／基線重建／P1 修復；不改 AES／source／基線／軌二／軌三／Gen1 原件；不代簽 owner_acceptance；不對外發布；不花真錢；不碰憑證值。跨軌問題只產修復佇列與複驗。

## 機械分級與證明強度

依 `PRIVATE-ENOUGH-STANDARD-v3` 機械分級：本票控制面、AMBP、驗收條款、checker、gate、receipt/ledger、seal、review 皆 **S**；局部轉換／一般資料處理且 dependency closure 不觸 S 者 **M**；純非載入資訊文件且不影響決策者 **L**；unknown→S。逐任務分級見 `TASKS.tsv`。

## 停點

AMBP 編制＋施工＋軌三啟用驗證＋量測門＋S3 判定＋獨立審查過門＋封存讀回全落盤才停，停等 Owner 接受一次；`UNVERIFIED/HOLD/列殘餘` 不是合法出口；外部依賴（軌二供件量、真流量、soak 時鐘、P1/P2 狀態）作 recheck 迴圈輸入平行推進。唯一合法停等：enforce 啟用／SUNF 組裝／對外發布／真金錢／UAC／異碟授權目標。完成後即停，下一階段待 Owner 授權。
