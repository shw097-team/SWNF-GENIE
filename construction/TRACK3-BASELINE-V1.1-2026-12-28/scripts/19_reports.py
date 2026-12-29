import os, json, hashlib, datetime, time

ROOT=r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1ROOT=r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28"
def load(rel, root=ROOT):
    return json.load(open(os.path.join(root,rel),encoding="utf-8"))

ver=load("baseline-v1.1/VERSION.json")
seal=load("seal/seal-receipt.json")
rb=load("seal/readback-receipt.json")
rr=load("seal/restore-drill-receipt.json")
ss=load("second-seat/VERDICT.json")
sem=load("evidence/semantic-audit.json")
cur=load("evidence/curation-summary.json")
chk=load("evidence/checker-v11.json")
csearch=load("evidence/conflict-search.json")
drift=load("evidence/drift-enforcement.json")
cost=load("evidence/cost-ledger.json")
res=load("evidence/residual-ledger-v1.1.json")
acl=load("evidence/source-acl.json")
blind=load("evidence/blind-answer.json")
ds=load("evidence/d-selfchecks-v11.json")
rule=load("evidence/rule-scan.json")
shared=load("state/shared-receipt-append.json")
traced=load("evidence/traceability-coverage.json")
align=load("evidence/consumer-alignment.json")
now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")

pack=ver["version_digest"]
manifest_sha=ver["manifest_sha256"]
seal_digest=seal["seal_digest"]
anchor=shared.get("segment_anchor_digest","")
status=f"TECHNICAL_PASS_AWAITING_OWNER_ACCEPTANCE" if ss.get("pass") else "BLOCKED_SECOND_SEAT"
strata=sem["strata"]
eff=cur.get("v11_effective_adopted",0)
alias_n=cur.get("v11_aliases",0)
mapc=cur.get("v11_map_action_counts",{})
keep_n=mapc.get("KEEP_ADOPT",0)
merge_n=mapc.get("MERGE_INTO",0)
downgrade_n=mapc.get("DOWNGRADE_TO_PROVENANCE_ONLY",0)
prov_other_n=mapc.get("RETAIN_AS_PROVENANCE_ONLY",0)
drift_total=drift.get("injections_total","UNKNOWN")
drift_passed=drift.get("injections_passed","UNKNOWN")
trace_n=traced.get("concepts_in_body",eff)
ca_n=align.get("consumer_semantic_alignment_sample",{}).get("n",0)
ca_al=align.get("consumer_semantic_alignment_sample",{}).get("aligned",0)
ka_n=align.get("kernel_mapping_sample",{}).get("n",0)
ka_al=align.get("kernel_mapping_sample",{}).get("aligned",0)

def pct(x):
    return "UNKNOWN" if x is None else f"{x*100:.2f}%"

strat_lines=[]
names={"core_lexicon_full":"CORE_LEXICON 全查","conflict_winners_full":"衝突勝者全查",
       "other_adopt_upgraded_stratified":"其餘 ADOPT_UPGRADED 分層抽",
       "provenance_false_negative_enriched":"PROVENANCE_ONLY 假陰性（加權抽樣）"}
for k,label in names.items():
    s=strata[k]
    strat_lines.append(f"| {label} | {s['n']} | {s['effective_n']} | {s['misdisposition']} | {pct(s['rate'])} | {s['verdict']} |")
strat_table="\n".join(strat_lines)
filep=sem["file_disposition_stratum"]; loser=sem["loser_negative_tests"]

res_lines=[]
for e in res["entries"]:
    ff=e.get("four_fields",{})
    res_lines.append(f"| {e['residual_id']} | {e['level']} | {e['status']} | {ff.get('impact_ceiling','')} | {ff.get('event_and_deadline','')} | {ff.get('owner_ticket','')} | {ff.get('compensation','')} |")
res_table="\n".join(res_lines)

unknowns=[
    "token cost = UNKNOWN（無 per-module token 儀器；只報牆鐘）",
    "off-disk second copy 未做（R-T3-05B；無已授權異碟可寫根，明示取捨，不宣稱封存完備）",
    f"PROVENANCE_ONLY {prov_other_n:,} 條未逐條人工語義審查（非規範；R-T3-04 narrowed）",
    "v1.1 尚未經 Owner 接受；目前只到 technical pass + second-seat pass + seal readback",
    "無 host attestation / formal qualification / production release；宣稱上限 TEST_ENV_ONLY",
]
unknown_md="\n".join(f"- {u}" for u in unknowns)

readme=f"""# TRACK3-BASELINE-V1.1-2026-12-28

SWNF GENIE 軌三續推：baseline-v1 獨立語意驗證 → 可讀設計基線 v1.1 → 漂移執法 → 版本治理。

## 先讀
- **驗收／停點**：`ACCEPTANCE-CARD.md`（含 UNKNOWN，`decision_requested=ACCEPT|REJECT`）
- **白話總結**：`FINAL-REPORT.md`
- **交接**：`HANDOFF.md`（S3 段：v1 凍結登記表 vs v1.1 語意基線分欄）
- **設計基線本體**：`baseline-v1.1/BASELINE-V1.1.md`
- **第二席複核**：`second-seat/SECOND-SEAT-REVIEW.md`、`second-seat/VERDICT.json`
- **封存讀回**：`seal/seal-receipt.json`、`seal/readback-receipt.json`、`seal/restore-drill-receipt.json`

## 主要目錄
- `baseline-v1.1/`：可讀基線本體、{eff} 條收養概念 registry、alias、v1→v1.1 全 ID 映射、21 衝突、20 格矩陣、18 門檻、追溯矩陣、帳本/接口語意、版本 manifest
- `evidence/`：v1 完整性、checker 變異、分層語意審計、深度提取、curation、衝突搜尋、漂移注入、D 三查、全表規則掃描、ACL、盲答、成本、殘餘等
- `drift/`：術語／別名 lint 政策、引用閘、工單引用格式、漂移五數
- `governance/`：版本治理、變更分級、飛輪回流、證明強度 S/M/L、namespace 沿用
- `interfaces/`：軌一、軌二、S3、飛輪接口
- `second-seat/`：獨立第二席複核
- `seal/`：staging、本地 bare remote、讀回、還原演練

## 關鍵 digest
- `baseline-v1.1 pack_digest`：`{pack}`
- `manifest_sha256`：`{manifest_sha}`
- `seal_digest`：`{seal_digest}`
- `commit`：`{seal['commit']}`｜`tag`：`{seal['tag']}`
- shared receipt segment anchor：`{anchor}`
"""
with open(os.path.join(ROOT,"README.md"),"w",encoding="utf-8") as f: f.write(readme)

final=f"""# FINAL REPORT — SWNF GENIE 軌三 baseline-v1.1

> 生成：{now}｜`claim_ceiling=TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`production_release=false`
> **狀態**：`{status}`｜第二席 checker：`{"PASS" if ss.get("pass") else "FAIL"}`｜封存讀回＋還原：`{rb.get("ok") and rr.get("ok")}`｜Owner acceptance：`PENDING_OWNER`
> `baseline-v1.1 pack_digest={pack}`｜`seal_digest={seal_digest}`｜`commit={seal['commit']}`

## 一、白話結論

1. **範圍對帳**：本票完成 Owner 工作 1–10 全量，沒有切片；原「逐段 E0→E4 授權」與配額／百分比／elapsed 停工條款已 supersede，沒有用 token／時間／工作單位額度縮範圍；誤處置 >5% 整批退回仍屬品質判準，保留。證據：`SCOPE-RECONCILIATION.md`、`baseline-v1.1/threshold-table-v1.1.tsv`。
2. **v1 獨立檢查結論：v1 收養批整批退回，不是直接升格**。盲抽 CORE_LEXICON 全查、勝者全查、其餘分層抽，overall 151/302 effective = 50.00% 誤處置（門檻 5%）；另有檔案處置 0/110、敗者負測 0/40 通過。v1 bytes 未改，只在 v1.1 重建。
3. **v1.1 有效收養概念數 {eff}**：由 v1 1,098 條收養／勝出 ID 中，{keep_n} 條保留正本、{merge_n} 條 MERGE_INTO、{downgrade_n} 條降回 PROVENANCE_ONLY；另補進 1 條德勢場語意概念、3 條 PROVENANCE_ONLY 假陰性、3 條真源錨定替代概念、7 條本次 Owner 政策概念。共 {alias_n} 真別名；全 173,554 v1 concept_id 均有映射、舊 ID 不斷鏈。
4. **可讀基線本體**：`baseline-v1.1/BASELINE-V1.1.md`；收養概念按 PAVE/IOEL/CAME/SPFR/LAFE 分章，kernel/governance/cross-cutting 另章；每主張帶 concept_id+locator+版本 digest；21 衝突與 20 格矩陣全覆蓋。
5. **第二席 checker**：`{"PASS" if ss.get("pass") else "FAIL"}`（{ss.get("concepts_reviewed","?")} 收養概念複核、misdisposition={ss.get("misdisposition_found","?")}）；報告 `second-seat/SECOND-SEAT-REVIEW.md`。
6. **封存**：本地 bare remote 推送＋tag＋讀回＋還原演練完成；`readback_ok={rb.get("ok")}`、`restore_ok={rr.get("ok")}`、RTO={seal.get("rto_seconds")}s；未對外發布。

## 二、checker 變異鑑別力

- 5 類已知語意變異注入（consumer swap、loser variant、definition mismatch、synonym duplicate、old wording）全抓：`{chk.get("all_semantic_mutations_caught")}`。
- 證據：`evidence/checker-v11.json`；v1.1 registry 規則違規 0。

## 三、分層誤處置率（v1 盲抽；分層不混母體）

| 層 | n | effective n | 誤處置 | 率 | 判定 |
|---|---:|---:|---:|---:|---|
{strat_table}

補充：v1 全量 1,098 收養集獨立分類席結果 KEEP 293／MERGE 78／DROP 727（誤處置 805/1098=73.32%）。檔案處置抽樣 n={filep['n']}、effective n={filep['effective_n']}、誤處置 {filep['misdisposition']}、{pct(filep['rate'])}、{filep['verdict']}。敗者負測 conflicts={loser['conflicts_n']}＋loser concepts={loser['loser_concepts_n']}，misdisposition={loser['misdisposition']}、{loser['verdict']}。v1.1 規則全表掃描違規 0，第二席另複核 {eff} 條。

## 四、變體合併與對位

- 合併前：v1 收養／勝出 1,098 條（CORE 94＋勝者 31＋其餘 973）。
- 合併後：v1.1 有效收養 {eff} 條；alias {alias_n} 條；無 norm 名稱重複、無 alias 多目標、無 alias 撞正本。
- v1→v1.1 映射：173,554 條全表；KEEP_ADOPT {keep_n}、MERGE_INTO {merge_n}、DOWNGRADE_TO_PROVENANCE_ONLY {downgrade_n}、其餘 PROVENANCE／舊狀態原樣保留。
- 消費者對位：5 契約 mapped 5/5、kernel 4/4；角色所屬 mapped 概念 {ca_al}/{ca_n} 經獨立語意審查（review 隱藏 declared consumers）、kernel 連結 {ka_al}/{ka_n} 經獨立語意審查；20 格理由回溯 20/20；全部 {eff} 有 closed-loop path。證據：`evidence/consumer-alignment.json`。

## 五、衝突搜尋與回歸

- 方法：10 組主題查詢＋全量同名跨 namespace 2,765 候選掃描；28 個對立詞命中逐項判為上下文差異；另登錄 5 條真正新衝突（配額、elapsed、審查輪次、單一最終接受、源礦 ACL）。
- 結果：21 條全 RESOLVED、未決 0；回歸 21/21 PASS；**不宣稱找全**。證據：`evidence/conflict-search.json`、`baseline-v1.1/conflicts-v1.1.tsv`。

## 六、深度提取與動力學語意

- 正本 2,309 檔＋76 個 NEAR_DUP 掃描；114,599 條補提取（定案／被推翻／規範／舊版差異）；76 個 near-dup 中只有 33 條語意差異列。
- 勢場／梯度／吸引子：2,555 preserved、78 壓成閘門／扣分／權重之語意轉換 flagged、28 guardrail；全部登錄 `baseline-v1.1/semantic-conversions-v1.1.tsv`，哲學材料零工程權重。
- 名稱承接／定位驗證：{eff}/{eff} 通過，0 失敗。

## 七、可讀基線、漂移執法、版本治理

- 基線本體：`baseline-v1.1/BASELINE-V1.1.md`（{trace_n}/{eff} 概念入文；21/21 衝突；20/20 矩陣；fresh 盲答 14/14、無 UNKNOWN）。
- 漂移執法：bad injections 全擋、good controls 放行（{drift_passed}/{drift_total}）；baseline 正文 lint 0；漂移五數全 0；工單引用格式 `drift/WORK-ORDER-CITATION-FORMAT.md`。
- 版本治理：`governance/VERSION-GOVERNANCE.md`；大／小／修訂三級、批次與緊急通道、討論稿無位、飛輪接口。
- 門檻 18 條：`CLEARED_AS_QUOTA` TH-09/TH-13/TH-16；其餘保留／加嚴；`baseline-v1.1/threshold-table-v1.1.tsv`。
- Namespace：8 個沿用、未新增第九個；`governance/namespace-carryover.tsv`。
- 源礦 ACL：寫入／追加／刪除 Deny、讀取保留；write probes 全拒、讀正常；5,985 hashes 0 mismatch、tree digest 不變；`evidence/source-acl.json`。

## 八、殘餘逐筆處置

| 殘餘 | 級 | 狀態 | 影響上限 | 事件／期限 | 工單 | 補償 |
|---|---|---|---|---|---|---|
{res_table}

另 v1 舊帳同步：R-T3-01 CLOSED（v1 checker＋v1.1 二席）、R-T3-02 PROPOSED、R-T3-04 narrowed PROPOSED、R-T3-05 CLOSED（ACL 落地）；R-T3-03/06 維持 CLOSED。見 `evidence/residual-ledger.json`。

## 九、成本

- 牆鐘：**{cost['wall_clock_seconds']} 秒（{cost['wall_clock_human']}）**，起點 2026-12-28T23:44:15+08:00。
- Token：**UNKNOWN**（無 per-module token 儀器，不偽造）。
- 配額／百分比／reserve 消耗：0；實際花費：0；沒因成本縮範圍、切片或停工。

## 十、UNKNOWN 與停點

{unknown_md}

**停點**：v1.1 完成＋第二席複核過門＋封存讀回完成，停等 Owner 接受一次。`ACCEPTANCE-CARD.md` 已揭露全部 UNKNOWN；Owner 未 ACCEPT 前 `private_deliverable_accepted=false`。

## 十一、這次放掉的東西最壞會怎樣

最壞是：v1.1 仍有極少未被人眼逐條讀到的語意，或 {prov_other_n:,} 條 PROVENANCE_ONLY 日後被誤升格，讓後續在 TEST_ENV_ONLY 內沿錯概念多走一版；同時源礦沒有異碟副本，若單碟損壞只剩本地封存讀回。因為 v1 bytes 未改、所有概念有映射、ACL 與封存已落地、無對外發布／花費／不可逆效果，發現後可 additive 修版並回滾，最壞是多一輪返工與重審，不會污染源礦或外洩。
"""
with open(os.path.join(ROOT,"FINAL-REPORT.md"),"w",encoding="utf-8") as f: f.write(final)

card_md=f"""# ACCEPTANCE CARD — baseline-v1.1（Owner 只決定 ACCEPT／REJECT）

> `claim_ceiling=TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`private_deliverable_accepted` 目前 false｜`decision_requested=ACCEPT|REJECT`
> 技術狀態：`{status}`｜第二席 checker：`{"PASS" if ss.get("pass") else "FAIL"}`｜封存讀回：`{rb.get("ok")}`｜還原演練：`{rr.get("ok")}`

## 1. request_and_options
請決定是否接受 **baseline-v1.1 可讀設計基線**（`baseline-v1.1/BASELINE-V1.1.md`；{eff} 有效收養概念；v1 bytes 未改）作為下一階段可引用的設計基線。選項：**ACCEPT**（接受此本地私人交付）／**REJECT**（退回，系統在授權內自動 RCA／修補；不要求你選工程方案）。

## 2. worst_credible_outcome_and_impact_ceiling
最壞可信後果：少數未被人眼逐條讀出的語意錯誤，或 {prov_other_n:,} 條 PROVENANCE_ONLY 日後被誤升格，導致後續設計在 `TEST_ENV_ONLY` 內沿錯概念多走一版；源礦若單碟損壞且無異碟副本，需靠本地封存／其他備份重建。**上限**：只影響本地 SWNF 設計基線與 {eff} 條概念／5 件接口文件；影響資產＝本地檔案；金額＝0；對外發布＝0；不可逆效果＝0；無憑證變更；無源礦內容改寫（5,985 hashes 0 mismatch）。

## 3. reversibility_and_containment
- baseline-v1 與既有收據 bytes 未改，pack digest 重算相符；v1.1 additive，保留舊版可回滾。
- 封存已推本地 bare＋tag＋讀回＋隔離還原演練（`{seal['commit']}`；readback/restore ok）。
- 源礦唯讀 ACL 已落地（寫入／刪除 Deny、讀取保留）；未做異碟第二份，已列 R-T3-05B，不宣稱封存完備。
- 無對外網路、無花費、無憑證存取、無 AMBP／E12／SUNF 組裝。

## 4. accept_consequence
接受後：v1.1 成目前可引用設計基線，後續軌一／軌二／S3 只能以 `C11` concept_id＋locator＋版本 digest 引用；不得直引源礦或討論稿；Owner 接受不授權對外發布、Gen2、S3、SUNF 組裝或花費。

## 5. reject_consequence
拒絕後：baseline-v1.1 不生效，本票自動轉 RCA／修補流程；可 additive 修訂再送一次。v1 仍保持凍結歷史，不會被改寫；不會丟失已封存的證據，但後續接口引用須繼續等待。

## 6. evidence_digest_and_appendix
- `baseline-v1.1 pack_digest`：`{pack}`
- `manifest_sha256`：`{manifest_sha}`
- `seal_digest`：`{seal_digest}`
- `commit`／`tag`：`{seal['commit']}`／`{seal['tag']}`
- shared receipt anchor：`{anchor}`
- 附件：`FINAL-REPORT.md`、`second-seat/SECOND-SEAT-REVIEW.md`、`evidence/semantic-audit.json`、`evidence/source-acl.json`、`evidence/residual-ledger-v1.1.json`

## 7. expiry_reopen_owner
- `deadline_absolute`：`2027-03-28T23:59:59+08:00`（或更早事件觸發）。
- 重開條件：R-T3-05B 異碟未做、R-T3-02 token UNKNOWN、R-T3-04 provenance 升格、任何 must-pass 失效、封存 digest 不符、或 Owner 要求新版本。
- 負責工單：T3-V11-ACCEPT-01；Owner=user；acceptor=Owner。

## 8. recommended_default_and_unknowns
- 安全預設：**ACCEPT**（技術 pass、二席 pass、讀回＋還原 pass；不涉對外或不可逆）。
- **UNKNOWN 清單（逐條揭露）**：
{unknown_md}

**Owner 回覆格式**：`ACCEPT` 或 `REJECT`（可附條件）。收到前不設 `private_deliverable_accepted=true`。
"""
with open(os.path.join(ROOT,"ACCEPTANCE-CARD.md"),"w",encoding="utf-8") as f: f.write(card_md)
card_json={
    "schema":"SWNF-T3-V11-ACCEPTANCE-CARD/1","claim_ceiling":"TEST_ENV_ONLY",
    "generated_at_local":now,"status":status,"decision_requested":"ACCEPT|REJECT",
    "private_deliverable_accepted":False,"owner_acceptance":"PENDING_OWNER",
    "pack_digest":pack,"manifest_sha256":manifest_sha,"seal_digest":seal_digest,
    "shared_receipt_anchor":anchor,"unknowns":unknowns,
}
with open(os.path.join(ROOT,"evidence","acceptance-card.json"),"w",encoding="utf-8") as f:
    json.dump(card_json,f,ensure_ascii=False,indent=2)

handoff=f"""# HANDOFF — SWNF GENIE 軌三 baseline-v1.1

> 狀態：`{status}`｜`claim_ceiling=TEST_ENV_ONLY`｜Owner acceptance `PENDING_OWNER`
> 本 SESSION＝v1 checker＋v1.1 maker；v1.1 已由獨立第二席 checker {"PASS" if ss.get("pass") else "FAIL"}；封存讀回／還原 {"PASS" if rb.get("ok") and rr.get("ok") else "FAIL"}。

## S3 對帳段（v1 凍結登記表 vs v1.1 語意基線分欄）

| 欄位 | v1 凍結登記表（歷史／唯讀） | v1.1 語意基線（本票現行候選） |
|---|---|---|
| baseline version | `baseline-v1`（FROZEN；OWNER_ACCEPTED） | `baseline-v1.1`（`{status}`） |
| pack digest | `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` | `{pack}` |
| manifest sha256 | `522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041` | `{manifest_sha}` |
| concepts | 173,554 rows；v1 處置標籤凍結不改（1,067 adopt＋31 conflict winners＋...） | {eff} 有效收養；v1→v1.1 全 173,554 ID 映射；{keep_n} keep＋{merge_n} merge＋{downgrade_n} downgrade |
| conflicts | 16（v1 判決） | 21（16 保留＋CF-17..21 新登錄；未決 0） |
| contract matrix | DIRECT 9／PARTIAL 8／N/A 3 | 同狀態，20 格全部重綁 v1.1 概念與來源理由 |
| thresholds | 18（歷史） | 18 逐條裁對；TH-09/13/16 CLEARED_AS_QUOTA；品質門保留 |
| owner_acceptance | ACCEPTED（v1 歷史） | **PENDING_OWNER**（接受卡已揭露 UNKNOWN） |
| v1 bytes changed | false | false（前後 pack digest 重算相同） |

## 交付與證據
- 基線本體：`baseline-v1.1/BASELINE-V1.1.md`
- 收養概念／映射：`baseline-v1.1/concept-registry-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- 第二席：`second-seat/SECOND-SEAT-REVIEW.md`、`second-seat/VERDICT.json`
- 封存：`seal/seal-receipt.json`、`seal/readback-receipt.json`、`seal/restore-drill-receipt.json`
- 殘餘：`evidence/residual-ledger-v1.1.json`；舊帳已同步 `TRACK3-EXTRACTION-BASELINE-2026-12-28/evidence/residual-ledger.json`
- 共用收據：`state/shared-receipt-append.json`（anchor `{anchor}`）

## 停點
本目錄工作完成、第二席過門、封存讀回完成；**停等 Owner 接受一次**。Owner 未 ACCEPT 前不得開始 Gen2／S3／SUNF 組裝或對外發布。
"""
with open(os.path.join(ROOT,"HANDOFF.md"),"w",encoding="utf-8") as f: f.write(handoff)

# Append additive note to old track3 HANDOFF (preserve original prefix)
old_handoff_path=os.path.join(V1ROOT,"HANDOFF.md")
old=open(old_handoff_path,encoding="utf-8").read()
marker="## Additive 註記 — baseline-v1.1 續推（2026-12-28）"
if marker in old:
    old=old.split(marker)[0].rstrip()+"\n\n"
add=f"""{marker}

> 本段只追加；baseline-v1 bytes 與既有收據 bytes 未改。新基線目錄：`..\\TRACK3-BASELINE-V1.1-2026-12-28`。

### S3 分欄：v1 凍結登記表 vs v1.1 語意基線

| 欄位 | v1 凍結登記表（唯讀歷史） | v1.1 語意基線（候選，待 Owner 接受） |
|---|---|---|
| version | `baseline-v1` FROZEN／OWNER_ACCEPTED | `baseline-v1.1` `{status}` |
| pack digest | `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` | `{pack}` |
| manifest sha256 | `522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041` | `{manifest_sha}` |
| concepts | 173,554 rows，v1 處置標籤凍結 | {eff} 有效收養；全 173,554 v1 ID 映射；{keep_n} keep／{merge_n} merge／{downgrade_n} downgrade |
| conflicts | 16 RESOLVED | 21 RESOLVED（16 保留＋CF-17..21） |
| owner acceptance | ACCEPTED | PENDING_OWNER |

### 殘餘同步
- R-T3-01：CLOSED（v1 checker＋v1.1 第二席複核）
- R-T3-02：PROPOSED（token cost UNKNOWN；牆鐘已報）
- R-T3-04：PROPOSED narrowed（v1.1 {eff} 已審；{prov_other_n:,} PROVENANCE_ONLY 非規範未逐條人工）
- R-T3-05：CLOSED（源礦唯讀 ACL 落地）；新增 R-T3-05B（異碟第二份未做，明示取捨）
- R-T3-03／R-T3-06：維持 CLOSED

### 驗收狀態
第二席 checker：{"PASS" if ss.get("pass") else "FAIL"}；封存讀回／還原：{"PASS" if rb.get("ok") and rr.get("ok") else "FAIL"}；anchor：`{anchor}`。停等 Owner 接受一次（見新目錄 `ACCEPTANCE-CARD.md`，含 UNKNOWN 清單）。本段不進入 S3 對帳，也不宣稱 S3 已完成。
"""
with open(old_handoff_path,"w",encoding="utf-8") as f: f.write(old+add)

# Delivery index
reports={}
for fn in ["README.md","FINAL-REPORT.md","ACCEPTANCE-CARD.md","HANDOFF.md"]:
    p=os.path.join(ROOT,fn); h=hashlib.sha256(open(p,"rb").read()).hexdigest(); reports[fn]={"sha256":h,"bytes":os.path.getsize(p)}
with open(os.path.join(ROOT,"evidence","delivery-index.json"),"w",encoding="utf-8") as f:
    json.dump({"schema":"SWNF-T3-V11-DELIVERY-INDEX/1","claim_ceiling":"TEST_ENV_ONLY","generated_at_local":now,
               "reports":reports,"pack_digest":pack,"seal_digest":seal_digest,"shared_receipt_anchor":anchor,
               "status":status},f,ensure_ascii=False,indent=2)
print(json.dumps({"reports":list(reports),"status":status,"pack":pack,"seal":seal_digest,"anchor":anchor},ensure_ascii=False,indent=2))
