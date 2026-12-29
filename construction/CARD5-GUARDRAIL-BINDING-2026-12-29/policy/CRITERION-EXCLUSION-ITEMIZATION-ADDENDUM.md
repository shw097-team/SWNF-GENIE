# 排除件逐件入帳口徑補充

最終判準 bytes 不改（criterion digest `sha256:1726e63d…` 不變）。

- 判準內 `every_excluded_item_itemized=true` 的適用口徑是「所有已觀測的具體排除件逐件入帳」：191 件，皆有唯一 `exclusion_id`、class、reason、observed_source。
- 另有 6 筆類別級排除（ACC-2 production、Gen2、SUNF assembly、external publication、real money、off-disk target）沒有具體 item 可列，逐筆以 class + reason 入帳，`itemized=false`，`exclusion_id=CLASS_ONLY_NO_ITEM_OBSERVED`。
- 因此 `every_row_itemized` 字面值為 `false`，但 `all_rows_accounted_for=true`、`concrete_rows_itemized=true`、與凍結 116 重疊 0。不得把 6 筆 class-only 冒稱具體件，也不得把它們從排除帳漏掉。
