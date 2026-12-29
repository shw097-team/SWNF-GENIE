# 討論稿無法位明文

1. 討論稿（檔名或路徑含「討論」）不具施工引用資格、不作規格、不作 oracle、不作 acceptance 證據。
2. 討論稿只可用於兩件事：抽出**定案句**與**被推翻句**，並回指到現行基線概念與來源定位；或走 `PROVENANCE_CHANNEL` 查證。
3. 任何工單出現討論稿路徑作規範引用，引用閘直接退件（`DISCUSSION_DRAFT_NOT_NORMATIVE`／`DIRECT_SOURCE_MINE_BLOCKED`）。
4. 從討論稿得到的主張若未進入 `concept-registry-v1.1.tsv` 且未通過 checker，只能是 `UNKNOWN` 或 provenance；不得寫入現行規格。
5. 深度補提取中，討論稿只取定案／被推翻層；原始報告位於 `state/deep-extraction.tsv`，各列帶 `tier=DISCUSSION_FINAL_OR_OVERTURNED` 與 polarity。
