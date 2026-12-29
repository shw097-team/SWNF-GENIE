# Peeking Protection

1. 判準全文與門檻於 Owner 採用時凍結；`state/criterion-pin.json` 綁定 criterion digest。
2. 每次評估先驗 digest；任何門檻／公式／分段欄位變更即 `CRITERION_DIGEST_MISMATCH`，所有啟用路徑 fail-closed。
3. 數據觀察不得成為修改門檻的輸入；若必須修訂，只能另立新 criterion revision 並重新走治理批次，舊 revision 證據不混用。
4. 實作含 peeking drill：嘗試在觀察後改 z/n 門檻 → 被 executor 拒絕並留下決策事件。
