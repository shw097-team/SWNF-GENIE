# GENIE MAKER 擴編第一段（2026-12-29）

> 狀態：研究＋AMBP 編制完成，**待 Owner 接受**；不施工。宣稱上限 `TEST_ENV_ONLY`。

## 先讀

1. `FINAL-REPORT.md` — 白話結論與核銷摘要
2. `research/ckrs-run/research-report.md` — CKRS 研究定版報告（strict audit ok）
3. `baseline/NINE-DIM-BASELINE-v1.md` — 九維基線 v1（9/9 維、50 條）
4. `delta/AMBP-DELTA-v0.1.md` — delta AMBP D-01..D-18
5. `ledger/DENOMINATOR-FREEZE.json` — 分母候選凍結 73
6. `review/SECOND-SEAT-REVIEW.md` — 第二席 blocking=0（same-model bounded）

## 主要結構

- `baseline/`：基線、claim ledger、衝突裁決、AMBP 勘誤、封存舊礦、Muse 附錄、再核銷
- `ledger/`：分母、逐列裁決、孤兒、fix_shape、相依圖、分批序、1/15 預登記、反向缺口
- `delta/`：AMBP delta、基線參閱對照表、外部輪子選型
- `evidence/`：全量重核銷、reference gate、5% 抽核、evidence-span、卡44 manifest check
- `lanes/`：10 lanes 1,938 claims + research-index
- `review/`：preliminary audit（歷史 4 blocking）與 round-2 independent review（blocking=0）
- `research/ckrs-run/`：CKRS brief/JIT/search/report-audit/manifest/ledger-summary；`evidence/CKRS-MANIFEST-VERIFY.json`

## 誠實限制

R-01 Muse 報告本體未檢得；R-07 卡44 interface manifest v1.0.0 已落盤並吸收（CLOSED_CONSUMED）；R-08 Owner 20:33/21:03/21:06 磁碟收據未檢得；R-09 合卡判準表本體未落盤；R-03 U1 web 未配置。全部掛 trigger，詳 `RESIDUAL-REGISTER.tsv`。
