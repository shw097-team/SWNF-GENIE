# 軌一接口：契約釘版引用與 delta 重驗觸發

## 引用口徑
- 五件契約名以 v1.1 正名：PAVE、IOEL、CAME、SPFR、LAFE；每個引用帶 concept_id、locator、`baseline-v1.1` 與版本 digest。
- 契約釘版原始指紋仍以 Gen1 pinned sha256 為 provenance；不得將 PAVE/IOEL/CAME/SPFR/LAFE 的設計口徑改為未入 v1.1 的舊稿。
- 工單／AMBP 引用不得出現源礦路徑或討論稿路徑作規範；provenance 查證另走 `PROVENANCE_CHANNEL + TRACE-ID`。

## Delta 重驗觸發（任一即重驗）
1. 大版本：接口、門檻表、帳本語意或 claim ceiling 變動。
2. 小版本：與該契約相關的概念新增、刪除、翻轉或 consumer 對位變動；附刪除清單時必重驗。
3. 回歸：21 條衝突題任一失敗或新增衝突。
4. 漂移五數任一非零且持續兩週，或引用閘注入失敗。
5. 殘餘到期／補償失效／REOPENED 觸及該契約 scope。

## 消費者
軌一 AMBP／實作／驗收；輸出為 `delta_revalidation_required=true/false + reason + subject_digest`。
