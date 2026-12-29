# 分批序與時程重估

> 假設 Owner 於 2026-12-31 前接受；若延後，全部日期順延，1/12 自動觸發呈請。
> 無配額、無 LOOP 上限；時程是規劃估計，不構成停工配額。
> 無固定房數上限（Owner 21:06）：排程只以寫入衝突／真門窗／審查塞車為準，不寫死席位或房數假設。

| 批 | 內容 | 列數 | 窗口 | 入口 | 出口 |
|---|---|---:|---|---|---|
| BATCH-0 | 分母對帳，不施工（本票） | 0 | 2026-12-29（本票） | CARD21 closeout＋baseline v1 | 73 frozen; orphan 0; second seat blocking=0 |
| BATCH-1 | 地基（16）＋封閉生成/fuzz（2）＋37 核銷（withdrawn 已外計，不計入 55 列） | 55 | 2027-01-02..2027-01-05（Owner 12/31 前接受） | Owner accepts delta/research; prereg 1/15 rows | call-surface receipt; 37 writeoff closure; CG/FZ green; no open blocker |
| BATCH-2 | VT-11..15 驗收形狀（不重研設計） | 5 | 2027-01-06..2027-01-07 | BATCH-1 foundation receipts | 5/5 verified; fault injection red→green; five-level scale frozen; three-state closure |
| BATCH-3 | 其餘 13 列實質主體（宿主／policy amendments／EDL/評估） | 13 | 2027-01-08..2027-01-24 | BATCH-1/2 and 1/12 gate | real task receipts; no HOLD/UNKNOWN as legal exit; true gates untouched |
| BATCH-4 | 真門批（enforce/SUNF 組裝/發布/真錢/憑證）—本批 0 列；另次 Owner 授權 | 0 | TBD_AFTER_OWNER_GATE | Owner gate authorization | separate gate receipts; not part of current 1/31 denominator |

## 時程重估

- **可望在 2027-01-24 完成**：66 active 的 37 核銷＋16 地基＋13 主體、5 VT、2 封閉/fuzz，共 73；1/31 前約 1 週緩衝。
- **1/15 12 列**：9 列在批1、3 列（C21-MK-035/036/037）在批3；批3 於 1/08 起跑，1/12 查核時 12/12 已進施工批，不觸發呈請。若 Owner 接受晚於 12/31，1/12 仍未進批者自動呈請。
- **但 full factory 不在現有 1/31 分母內**：reverse gaps RGP-01..18（領域 GENIE 工廠、OPC 自動營運 runtime、語音入口、真 connector、真門等）需 Owner 接受後另建下一批佇列，不能承諾 1/31 完成全工廠。
- **真門批（BATCH-4）目前 0 列**：enforce/SUNF 組裝/發布/真錢/憑證不在本票或此 73 分母內，須另次授權。
- **估算口徑**：以人工交接與真實驗證收據計，不以 token 或輪數計；任何逾期依殘餘 trigger 自動升級，不靠 Owner 逐項裁決。
