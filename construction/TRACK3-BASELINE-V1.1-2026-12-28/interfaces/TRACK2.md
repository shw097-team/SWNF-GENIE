# 軌二接口：概念 ID＋digest／敗者詞彙清單／禁用範圍

## 引用口徑
- 引用基線概念：`C11-xxxxxxxxxxxx`＋locator＋`baseline-v1.1`＋digest；不得以源礦 id 充當現行概念 ID。
- 同一 concept 的 alias 只用於查表；工單、規格、負測 oracle 使用 canonical name。
- 每次交件附 `subject_digest` 與所引 concept_id 清單。

## 敗者詞彙清單（負測 oracle）
- 來源：`baseline-v1.1/conflicts-v1.1.tsv` 的 `loser_terms`＋24 條 SUPERSEDED_BY 敗者；不得以收養態出現。
- 負測要求：命中等於 FAIL；不得因文件是舊稿而放行。

## 抽查未過門前禁用範圍
- 任何尚未通過 v1.1 checker／第二席複核／Owner 接受的概念，不得進軌二規格或 SUNF 組裝清單。
- 未過門概念只能列 `PROVENANCE_ONLY` 或 `UNKNOWN`，不得寫成介面、門檻、行為或 oracle。
- v1.1 本身尚未 Owner 接受；軌二只能作 shadow 引用與負測準備，不得宣稱 enforce 授權。
