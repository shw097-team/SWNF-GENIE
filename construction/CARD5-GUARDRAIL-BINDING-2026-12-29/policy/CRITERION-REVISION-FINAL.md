# 卡5 Full-Enforce 最終判準（Owner 2026-12-29 17:38 採用）

- Criterion ID：`CARD5-FULL-ENFORCE-GATE-FINAL-2026-12-29`
- Criterion revision：`CARD5-GATE-v2.0-FINAL-2026-12-29T17:38+08`
- Criterion digest：`sha256:1726e63dadeba6e75823f75317bda81d24a0575775cb4c6f33a9b4bfeee16507`
- Owner 採用全文：
  > clean真件≥300零誤擋＋每段n≥73零誤擋（Wilson雙側95%上界<5%，z=1.96公式凍結，n=73上界4.999%）＋soak 72h期間clean≥30/護欄零觸發/到期重判＋假壞件分段注入漏放0＋啟用前第二席原始重算
- 生效路徑：`SHARED-RECEIPT-ACCOUNT.jsonl` 單一治理批次入帳點；append 後 readback + hash chain 驗證。
- 分母：clean 真件 ≥ 300、確認誤擋 0；116 現值不足，維持不啟用。
- 分段：workorder_type / source / rule 三元組凍結；每段 n ≥ 73、誤擋 0；n=73 零誤擋 Wilson 雙側 95% 上界（z=1.96）=0.049993753 < 0.05；新來源自動建段且預設 SHADOW。
- Soak：72h 到期且期間 clean ≥ 30、護欄零觸發、到期重判通過。
- 假壞件：分段注入覆蓋完整、漏放 0。
- 啟用前：第二席 fresh-context 從原始收據重算 blocking 0。
- Peeking 防護：判準 digest 釘死；任何門檻變更 → `CRITERION_DIGEST_MISMATCH` fail-closed；不得看數據改門檻。
- 追溯口徑：自 2026-12-29T09:38:00Z 起所有 Card5 full-enforce 評估適用最終判準；舊 candidate／舊門檻結果不得作為最終判準證明；分母成員不因判準版本改變而重吵，但 full-enforce 證據 epoch 重新起算。
