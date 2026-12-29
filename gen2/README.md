# GEN2 — 總管看板能力 Board Kernel（AMBP v1.0 L2 切片）

> 狀態：`DELIVERED_FOR_OWNER_ACCEPTANCE`｜宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`
> 不啟用 S1/S2、不做真派工、不花真錢、不對外發布、不改 gen1/AES/research 原件。

## 這是什麼

依 `research/2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md`（bundle_digest `bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067`、content_digest `c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2`）在 `SWNF GENIE_Workspace/gen2` 完成的 Board Kernel 薄切片：機械觸發、研究先行 BoardDraft、事件/reducer/projection、READY/claim/lease/fencing、TRUE_GATE 與 core6 政策、GateAddendum、EvidenceBinding、獨立核銷＋PAVE ERC、37 故障注入、唯讀 SPFR view/CLI、S0 shadow、pre-registered activation evaluator。

## 入口

- `GOAL.md`／`PLAN.md`／`TASKS.tsv`／`TASK-LIST.md`／`LOOP-LOG.md`
- `docs/board/ARCHITECTURE.md` — 模組地圖與真相/真門/activation 設計
- `OWNERSHIP-AND-TRUTH.md` — 歸屬登記與真相聲明
- `INTERFACE-MANIFEST.json` — 版本化介面契約 manifest（附檔雜湊，供卡54 MAKER 擴編消費）
- `MERGE-BACK-TRIGGERS.md` — 併回觸發清單
- `RESIDUALS.tsv` — 殘餘（UNVERIFIED/bounded）
- `EXIT-REPORT.md` — 白話結論、實測結果、exit code、SHA-256、下一真門
- `MANIFEST.json`／`MANIFEST.sha256` — 全檔雜湊清單
- `evidence/board/**` — raw receipts（prework、baseline、pytest、fault_injection、acceptance、shadow、restore、negative_control、checker、manifest）

## 重跑

於 `gen2` 目錄（Python 3.12 stdlib + pytest，無外部套件）：

```powershell
$py = '<bundled python 3.12>'
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONDONTWRITEBYTECODE = '1'; $env:PYTHONUTF8 = '1'
& $py -B tools\prework.py
& $py -B -m pytest -q -p no:cacheprovider tests
& $py -B tests\fault_injection\run_fault_injection.py --out evidence\board\fault_injection\fault-injection.json
& $py -B tests\acceptance_runner.py --negative-control missing-ac --out-dir evidence\board\negative_control\missing-ac-run --no-require-negative-control
& $py -B tests\acceptance_runner.py --negative-control disable-guard --disable-guard F01 --out-dir evidence\board\negative_control\disable-guard-run --no-require-negative-control
& $py -B tests\acceptance_runner.py --out-dir evidence\board\acceptance
& $py -B tools\generate_evidence.py
& $py -B tools\build_deliverables.py
```

## 宣稱上限與邊界

- 只宣稱 `TEST_ENV_ONLY`、本地私人能力；`host_authenticity_verified=false`。
- 真門 fail-closed：無受信入口 GateDecision 一律拒收；測試 synthetic principal 標 `TEST_ONLY` 且程式上無法關閉真實 gate。
- S1/S2 程式可測但 flag 預設 off；啟用需用戶另一次 fresh `ActivationDecision`（agent 無法產生）。
- 呈現只交 CLI/table/JSON；無 Web UI、無線性百分比、無 ETA。
