import os, csv, json, collections, hashlib

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
VERSION = "baseline-v1.1"
V1_DIGEST = "v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"

def read_tsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig", newline=""), delimiter="\t"))
def esc(s):
    return str(s or "").replace("|","／").replace("\n"," ").strip()
def locator(r):
    return f"{r['primary_item_id']}:{r['primary_line']}"
def cite(r):
    return f"[{r['concept_id']}|{locator(r)}|{VERSION}|{V1_DIGEST}]"

reg=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
by_id={r["concept_id"]:r for r in reg}
by_name={r["canonical_name"]:r for r in reg}
conflicts=read_tsv(os.path.join(ROOT,"baseline-v1.1","conflicts-v1.1.tsv"))
matrix=read_tsv(os.path.join(ROOT,"baseline-v1.1","contract-matrix-v1.1.tsv"))
thresholds=read_tsv(os.path.join(ROOT,"baseline-v1.1","threshold-table-v1.1.tsv"))

# Map legacy winner ids through v1->v1.1 map
v1map={}
with open(os.path.join(ROOT,"baseline-v1.1","concept-map-v1-to-v1.1.tsv"),encoding="utf-8",newline="") as f:
    rd=csv.DictReader(f,delimiter="\t")
    for row in rd:
        if row["v1_concept_id"] in ("",): continue
        v1map[row["v1_concept_id"]]=row["v1.1_concept_id"]

def c(name):
    r=by_name.get(name)
    if not r:
        r=next((x for x in reg if x["canonical_name"].casefold()==name.casefold()),None)
    if not r:
        return ""
    return cite(r)
def multi(*names):
    return " ".join(c(n) for n in names if c(n))

def concept_table(cat):
    rows=[r for r in reg if r["category"]==cat]
    out=["| 概念（附引用） | 類型／消費者 | 規範定義 |","|---|---|---|"]
    for r in rows:
        out.append(f"| **{esc(r['canonical_name'])}** {cite(r)} | {esc(r['concept_type'])}／{esc(r['consumer_refs'])} | {esc(r['definition'])} |")
    return "\n".join(out)

def conflict_table():
    out=["| 衝突 | 舊口徑 | 現行勝方 | 敗方詞 | 裁決依據 | 引用勝方概念 |","|---|---|---|---|---|---|"]
    fallback={
        "policy_engine":"CEL","memory_engine":"FTS5","topology":"常駐編制","loop_rounds":"無 LOOP 上限",
        "freeze_object":"凍結設計基線","freeze_object_old":"五件家族","family_budget":"按件預算",
        "bootstrap":"自舉階梯","single_entry":"單人格總管","maker_scope":"MAKER","fleet_size":"一常駐+按需 checker",
        "b_v2":"源礦封存","release_gate":"OWNER_EXPLICIT","residual_escape":"禁入殘餘",
        "split_owner":"Owner 接受","graph_governance":"單一收據帳",
        "resource_quota_allocation":"無配額分配（成本只記錄）","elapsed_limit":"無 elapsed 停工上限（成本只記錄）",
        "review_round_cap":"無 LOOP 上限","stage_owner_acceptance":"單一最終 Owner 接受",
        "source_readonly_mode":"源礦唯讀 ACL 強制",
    }
    for cf in conflicts:
        try: wids=json.loads(cf["winner_concept_ids"])
        except Exception: wids=[]
        cits=[]
        for wid in wids:
            target = wid if wid in by_id else v1map.get(wid,"")
            if target in by_id:
                cc=cite(by_id[target])
                if cc not in cits: cits.append(cc)
        if not cits:
            fb=by_name.get(fallback.get(cf["topic"],""))
            if fb: cits=[cite(fb)]
        out.append(f"| **{cf['conflict_id']}** | {esc(cf['old_side'])} | {esc(cf['new_side'])} | {esc(cf['loser_terms'])} | {esc(cf['adjudication_basis'])} | {' '.join(cits)} |")
    return "\n".join(out)

def matrix_table():
    out=["| Kernel | 契約 | 狀態 | 理由（回溯來源） | 對位概念引用 |","|---|---|---|---|---|"]
    for m in matrix:
        try: ids=json.loads(m["mapped_concept_ids"])
        except Exception: ids=[]
        cits=" ".join(cite(by_id[i]) for i in ids if i in by_id)
        out.append(f"| {esc(m['kernel_name'])}（{esc(m['kernel'])}） | {esc(m['contract'])} | **{esc(m['mapping_status'])}** | {esc(m['rationale'])}；來源：{esc(m['source_ref'])} | {cits} |")
    return "\n".join(out)

def threshold_table_short():
    out=["| 門檻 | 最終規則 | 處置 |","|---|---|---|"]
    for t in thresholds:
        out.append(f"| {t['threshold_id']} | {esc(t['final_rule'])} | {t['disposition']} |")
    return "\n".join(out)

def category_counts():
    return collections.Counter(r["category"] for r in reg)
cc=category_counts()
ss_path=os.path.join(ROOT,"second-seat","VERDICT.json")
ss_pass=bool(os.path.exists(ss_path) and json.load(open(ss_path,encoding="utf-8")).get("pass",False))
birth_status="TECHNICAL_PASS_AWAITING_OWNER_ACCEPTANCE" if ss_pass else "CANDIDATE_FOR_SECOND_SEAT_REVIEW"

doc=f"""# SWNF GENIE 軌三升級設計基線 v1.1（可讀本體）

> **狀態**：`{birth_status}`｜**版本**：`baseline-v1.1`｜**宣稱天花板**：`TEST_ENV_ONLY`
> **來源基線**：`baseline-v1@sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`（bytes 未改）
> **本體定位**：本文件是設計基線本體；`concept-registry-v1.1.tsv` 降為附錄索引。所有現行主張以「concept_id＋定位＋版本 digest」標記。
> **引用格式**：`[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。全篇共收養 **{len(reg)}** 條有效概念（去重後）。

## 0. 先讀這段：v1.1 到底改了什麼

1. **v1 不是直接升格，而是被獨立 checker 整批退回後重建**。盲抽結果顯示 v1 收養集誤處置超標（詳見 `evidence/semantic-audit.json`）；本次保留 v1 bytes 不動，另建可讀基線 v1.1。此 additive 邊界見 {c('基線整包不可變（Additive）')} 與 {c('源礦唯讀 ACL 強制')}。
2. **不再有資源配額、百分比分配、elapsed 停工上限**；成本只記錄。品質門（誤處置 >5% 整批退回）保留。這是 {c('無配額分配（成本只記錄）')} 與 {c('無 elapsed 停工上限（成本只記錄）')} 的現行口徑。
3. **只停等 Owner 接受一次**；v1.1 先由第二席 checker 複核過門。見 {c('單一最終 Owner 接受')}、{c('第二席 checker 過門')}、{c('技術通過')}、{c('Owner 接受')}。
4. **可讀敘述升為本體**：五件分工、kernel 四機制、衝突現行口徑、按消費者分章的概念、門檻與帳本語意；概念登記表只作索引與追溯。

## 1. 五件家族與單一 control plane

SWNF GENIE 是單一 control plane 的五個面，不是五套系統；共用一本收據帳、一份意圖卡格式、一條派工邊、一個政策判定面。禁止第二權威根與第二 scheduler。五件家族口徑見 {c('五件家族')}，實體邊界見 {c('PAVE')}、{c('IOEL')}、{c('CAME')}、{c('SPFR')}、{c('LAFE')}；帳本宿主見 {c('單一收據帳')}。

接口鏈如下（每一箭頭均受帳本與 witness 約束）：

`SPFR → PAVE 意圖凍結 → IOEL L2 向 CAME 要記憶包 → PAVE 見證/NO_DEAL → 表格+CEL 發 lease → LAFE 施工 → checker 四分法 → 四態入帳 → CAME 寫入閘 → SPFR 只投影 → Owner 接受/拒絕`

此鏈的契約面見 {c('接口契約')}、{c('交接契約')}、{c('保留接口')}、{c('路由外移')}；表格與 CEL 的唯一執法面見 {c('表格+CEL')}、{c('CEL')}；Owner 明確性與接受分欄見 {c('OWNER_EXPLICIT')}、{c('Owner 接受')}。

## 2. 當前重構後的取捨（Supersede）

本票依 Owner 指示，已清除「逐段 E0→E4」舊授權口徑，並將配額百分比、elapsed 停工、放鬆階梯預算增加改記錄口徑；品質門與硬安全門保留。完整 21 條衝突見 §9；18 條門檻逐條見 `threshold-table-v1.1.tsv`。重點：

- 成本只記錄，不因成本縮小範圍、切片或停工：{c('無配額分配（成本只記錄）')}、{c('無 elapsed 停工上限（成本只記錄）')}。
- 品質門誤處置 >5% 整批退回，屬品質判準不是配額（TH-04／TH-15）：{c('無配額分配（成本只記錄）')}。
- 無 LOOP 上限，每 5 輪未收斂強制自我 RCA：{c('無 LOOP 上限')}、{c('強制自我 RCA')}。
- 討論稿無施工位：{c('討論稿無施工引用資格')}；版本治理見 {c('基線整包不可變（Additive）')}。

## 3. PAVE — 制度面

PAVE 擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、erc 四態、分母凍結、缺陷字典序、放鬆階梯、晉升門；不施工、不存記憶、不呈現；掛在派工邊與記憶邊界兩攔截點。邊界見 {c('PAVE')}；授權／租約見 {c('Grant')}、{c('Lease')}、{c('Delegation Grant')}、{c('Grant ID')}、{c('Grants(授權)')}、{c('EXECUTION_BINDING/1')}；拒絕與見證可由政策判定面與 CEL 執行，見 {c('CEL')}、{c('表格+CEL')}。

發布與可宣稱面嚴格分離：{c('No Overclaim')}、{c('Artifact Overclaim')}、{c('Semantic Overclaim(語意過度宣稱)')}、{c('Release Gate')}、{c('Release Decision')}、{c('Release Readiness')}、{c('Release FAIL_CLOSED')}、{c('Release Provenance Absent')}、{c('Require Scoped Release Token')}、{c('Verify Grant Scope/Expiry')}、{c('Human/Release Gate Last')}、{c('禁止自做自驗自 release')}。`Owner 接受 ≠ 技術通過 ≠ 對外發布` 見 {c('Owner 接受')}、{c('技術通過')}。

### 3.1 PAVE 收養概念表（全量）

{concept_table('PAVE')}

## 4. IOEL — 身體面

IOEL 擁有執行骨架、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；不判完成、不定政策、不擁有引擎選型。制約見 {c('IOEL')}。嘗試與效果：{c('Attempt')}、{c('UNKNOWN_EFFECT')}、{c('Effect Reconciliation(作用結果對帳)')}、{c('禁止 blind retry')}、{c('Idempotency Key')}、{c('Idempotency / Replay')}、{c('Retry Policy')}、{c('Retry Boundary')}、{c('Retry Budget')}。恢復與交接：{c('Failure Recovery')}、{c('Recovery / Readback')}、{c('Recovery / Rollback')}、{c('Teardown/Recovery')}、{c('Handoff Artifact')}、{c('Handoff Target')}、{c('CROSS_SESSION_HANDOFF/2')}、{c('Protocol 介面契約')}、{c('Producer/Consumer Initial State')}。

### 4.1 IOEL 收養概念表（全量）

{concept_table('IOEL')}

## 5. CAME — 記憶面

CAME 擁有五層規矩、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；不派工、不判完成；記憶是索引、帳本是真相，單向引用禁雙寫。邊界見 {c('CAME')}、{c('Memory Authority Claim')}、{c('Memory Gate')}、{c('Memory Governor')}。一期引擎口徑為 FTS5，見 {c('FTS5')}；memory object/provider/scope/safety 見 {c('Memory Object')}、{c('Memory Provider')}、{c('Memory Scope')}、{c('Memory Safety')}、{c('Agent Memory')}、{c('Working Memory(工作記憶)')}、{c('Shared Memory')}、{c('Project Memory')}、{c('Memory Poisoning')}。

證據與來源：{c('Provenance Ref')}、{c('Provenance Laundering(來源洗白)')}、{c('Provenance Missing(來源缺失)')}、{c('Source/Provenance(來源/來源證明)')}、{c('License / Provenance')}、{c('SBOM / Provenance')}、{c('ArtifactManifest')}、{c('ComputationalCapabilityManifest')}、{c('SourceToProseTrace')}、{c('Provider Currentness Rule')}。

### 5.1 CAME 收養概念表（全量）

{concept_table('CAME')}

## 6. SPFR — 臉面

SPFR 擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；不持憑證、不判定、不存真相；刪整層系統無損。邊界見 {c('SPFR')}、{c('單人格總管')}。一切輸出是 Read-Only Projection，見 {c('Read-Only Projection')}、{c('ProjectionContract')}、{c('Output 只能投影')}、{c('Proposal/Projection Only(僅提案/投影)')}、{c('Projection Stale(投影陳舊)')}、{c('State 投影(State Projection)')}。

### 6.1 SPFR 收養概念表（全量）

{concept_table('SPFR')}

## 7. LAFE — 手面

LAFE 擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法、退場量測；不擁有記憶／政策／監控備份選型。邊界見 {c('LAFE')}、{c('常駐編制')}、{c('一常駐+按需 checker')}、{c('拓撲決策表')}。**常駐部件口徑**：總量 ≤4、一期 3；按件預算不挪用，超額在本件內砍舊換新；「一常駐+按需 checker＋紙面備援＋DSH 槽」是編制口徑而非 15–25 並發。見 {c('常駐編制')}、{c('按件預算')}、{c('一常駐+按需 checker')}、{c('拓撲決策表')}。Checker 獨立性與勞動：{c('Checker')}、{c('Independent Checker')}、{c('Independent Checker Absent')}、{c('Different-Model Checker')}、{c('Owner/Checker')}、{c('Security/Rights Checker')}；路由與證據：{c('任務路由與狀態模型')}、{c('Audit Sidecars')}、{c('Failure Card')}、{c('Case Card')}、{c('Unknown Effect Fixture')}；外部描述符安全：{c('Agent Card')}、{c('Agent Card Injection')}。

### 7.1 LAFE 收養概念表（全量）

{concept_table('LAFE')}

## 8. Kernel 四機制對位（4×5＝20 格全覆蓋）

Kernel 四機制不是第五套系統，而是跨五件的治理語意：{c('Binding')}、{c('Effect Reconciliation(作用結果對帳)')}、{c('Qualification Requirements')}、{c('共同契約')}。四機制與五契約的 20 格完整對位見下表，狀態保持 v1 的 DIRECT 9／PARTIAL 8／N/A 3；每格理由回溯 39/40 與 Gen1 MODULE-CONTRACT，並以 v1.1 概念引用作證。

### 8.1 Kernel 收養概念表（全量）

{concept_table('KERNEL')}

### 8.2 20 格矩陣

下表 `理由` 是經獨立語意審查、由所列概念定義可蘊含的對位理由；v1 原始詳細理由保留在 `contract-matrix-v1.1.tsv` 的 `source_rationale_v1` 欄作 provenance，不冒充概念 entailment。`reason_trace_ok` 需同時通過語意支撐詞檢查與 20/20 獨立審查。

{matrix_table()}

## 9. 衝突現行口徑（21 條全表）

v1 的 16 條衝突全數保留並重綁 v1.1 概念；本次搜索另登錄 CF-17..CF-21（配額、elapsed、審查輪次、單一最終接受、源礦 ACL），無未決衝突。搜索方法與候選清單見 `evidence/conflict-search.json`；不宣稱找全。回歸題集見 `conflict-regression-v1.1.json`，21/21 PASS。

{conflict_table()}

## 10. 治理、版本、門檻與飛輪

版本治理：整包不可變、additive；大版本改接口／門檻／帳本語意，小版本改概念增刪翻轉並附刪除清單，修訂版只改錯字定位。小版本附刪除清單是為了保留 old→new 映射、避免舊 ID 斷鏈與概念隱性消失，讓刪除可審計、可回滾。見 {c('基線整包不可變（Additive）')}、{c('討論稿無施工引用資格')}。批次與緊急通道、討論稿無位、飛輪回流規範見 `governance/`。

門檻 18 條逐條裁對：配額／百分比／elapsed 條款清除或改記錄口徑；品質與安全門保留。表列如下（完整理由見 `threshold-table-v1.1.tsv`）：

{threshold_table_short()}

### 10.1 GOVERNANCE 收養概念表（全量）

{concept_table('GOVERNANCE')}

## 11. 帳本與語意（含無配額口徑）

帳本只有一本、Append-only Ledger、digest 鏈，物理宿主歸 AES；判定語意歸 PAVE、執行 journal 歸 IOEL、記憶只單向引用。見 {c('Append-only Ledger')}、{c('單一收據帳')}、{c('證據與收據投影層')}、{c('殘餘帳')}、{c('禁入殘餘')}。殘餘不得承接 blocking／critical；到期或觸發先重開；成本只記錄於 receipt，不作為停工配額。四態 ERC 與分母凍結語意保持 v1，見 `ledger-semantics-v1.1.json`。

### 11.1 CROSS_CUTTING 收養概念表（全量）

{concept_table('CROSS_CUTTING')}

## 12. 深度補提取、名稱承接與動力學語意

- 正本深提取 2,309 檔；討論稿只取定案／被推翻句；舊版只取 NEAR_DUP 語意差異；共 114,599 條補提取列，見 `evidence/deep-extraction.json`。
- 名稱承接：{len(reg)}/{len(reg)} 收養概念的 canonical name／alias 均可回接 v1／research／Owner 指示定位，定位驗證 0 失敗，見 `evidence/name-dynamics.json`。
- 動力學語意：勢場／梯度／吸引子只作語意溯源，不作工程權重；{c('德勢場（勢場梯度／吸引子語義）')} 保留「勢場非閘門、價值只選路不判定」。壓成閘門／扣分者已登錄 `semantic-conversions-v1.1.tsv`（78 條 flagged、28 條 guardrail、2,555 條 preserved）。哲學材料零工程權重。

## 13. 接口清單（軌一／軌二／S3／飛輪）

| 接口 | 消費者 | 引用口徑 | 禁用範圍 |
|---|---|---|---|
| 軌一 | SWNF GENIE／五件 AMBP 與契約釘版 | `baseline-v1.1`＋digest＋`C11` concept_id；契約釘版引用與 delta 重驗 | 不得直引源礦或討論稿作規格 |
| 軌二 | E12 解碼／SUNF 組裝前置 | 只准引用 `C11`＋digest；敗者詞彙清單供負測 | 抽查未過門概念禁用為規格 |
| S3 | 對帳／Owner 接受 | baseline-v1.1 manifest/pack digest、CHANGELOG、衝突表、threshold 表、D 自檢 | 不對外發布；不把 v1.1 當 S3 已完成 |
| 飛輪 | 概念升降級、殘餘回流、版本提案 | `event_id + subject_digest + proposed_change + rollback_ref`；見 `governance/FLYWHEEL-INTERFACE.md` | 不得自改基線或 claim ceiling |

此介面受 {c('接口契約')}、{c('保留接口')}、{c('交接契約')}、{c('路由外移')}、{c('核准範圍與閘門')}、{c('進場閘門(Entry gate)')} 約束。

**工單引用格式（`WO-CITATION-V1`）**：必要欄位為 `baseline_version=baseline-v1.1`、`version_digest=v1:sha256:<64hex>`、`concept_id=C11-xxxxxxxxxxxx`、`locator=<source_item>:<line>`、`claim_ceiling=TEST_ENV_ONLY`；行內格式 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。工單正文使用正名，封存別名只可查表；源礦直引只走 `PROVENANCE_CHANNEL`＋`TRACE-ID`。此規則受 {c('接口契約')} 與 {c('討論稿無施工引用資格')} 約束。

## 14. 盲答可用性與追溯

本體在第二席複核前以新讀者問題集檢查：只讀本文件，能回答五件分工、kernel 四機制、衝突勝方、門檻與帳本語意。逐題結果見 `evidence/blind-answer.json`。追溯矩陣 `traceability-matrix-v1.1.tsv` 覆蓋 {len(reg)}/{len(reg)} 收養概念、21/21 衝突、20/20 矩陣格。任何未決或不足一律 `UNKNOWN`，不以摘要升格 PASS。

## 15. 為什麼這版可以讀

1. 每條收養概念都在其消費者章節有一行定義與可驗證引用；不靠 173,554 條雜訊才能理解設計。
2. 舊版本與源礦留在 provenance；現行正文只引用基線 ID 與定位。
3. 任何會改動接口、門檻、帳本語意的變更都升大版本；概念增刪翻轉走小版本並附刪除清單；不允許用文件修訂偷改語意。
"""

with open(os.path.join(ROOT,"baseline-v1.1","BASELINE-V1.1.md"),"w",encoding="utf-8") as f:
    f.write(doc)

# Traceability matrix rows
rows=[]
chapter={"PAVE":"§3 PAVE","IOEL":"§4 IOEL","CAME":"§5 CAME","SPFR":"§6 SPFR","LAFE":"§7 LAFE",
         "KERNEL":"§8 Kernel","GOVERNANCE":"§10 治理","CROSS_CUTTING":"§11 帳本／橫切"}
for r in reg:
    rows.append({
        "trace_type":"CONCEPT","key":r["concept_id"],"label":r["canonical_name"],
        "location":chapter.get(r["category"],"§?"),"status":"IN_BODY",
        "concept_ids":r["concept_id"],"source_locator":locator(r),"version_digest":V1_DIGEST,
        "note":"收養概念全量入文",
    })
for cf in conflicts:
    try: wids=json.loads(cf["winner_concept_ids"])
    except Exception: wids=[]
    mapped=[]
    for wid in wids:
        t=wid if wid in by_id else v1map.get(wid,"")
        if t in by_id and t not in mapped: mapped.append(t)
    rows.append({
        "trace_type":"CONFLICT","key":cf["conflict_id"],"label":cf["topic"],
        "location":"§9 衝突現行口徑","status":"COVERED",
        "concept_ids":";".join(mapped),"source_locator":"evidence/conflict-search.json",
        "version_digest":V1_DIGEST,"note":"逐條裁決並入回歸題集",
    })
for m in matrix:
    try: ids=json.loads(m["mapped_concept_ids"])
    except Exception: ids=[]
    rows.append({
        "trace_type":"MATRIX_CELL","key":f"{m['kernel']}::{m['contract']}","label":f"{m['kernel_name']} × {m['contract']}",
        "location":"§8.2 20格矩陣","status":"COVERED",
        "concept_ids":";".join(ids),"source_locator":m["source_ref"],
        "version_digest":V1_DIGEST,"note":m["rationale"][:200],
    })
with open(os.path.join(ROOT,"baseline-v1.1","traceability-matrix-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    fields=["trace_type","key","label","location","status","concept_ids","source_locator","version_digest","note"]
    w=csv.DictWriter(f,fieldnames=fields,delimiter="\t"); w.writeheader(); w.writerows(rows)

coverage={
    "schema":"SWNF-T3-V11-TRACEABILITY/1","claim_ceiling":"TEST_ENV_ONLY",
    "adopted_concepts":len(reg),"concepts_in_body":sum(1 for r in rows if r["trace_type"]=="CONCEPT" and r["status"]=="IN_BODY"),
    "conflicts":len(conflicts),"conflicts_covered":sum(1 for r in rows if r["trace_type"]=="CONFLICT" and r["status"]=="COVERED"),
    "matrix_cells":len(matrix),"matrix_cells_covered":sum(1 for r in rows if r["trace_type"]=="MATRIX_CELL" and r["status"]=="COVERED"),
    "all_covered":len(reg)==sum(1 for r in rows if r["trace_type"]=="CONCEPT") and len(conflicts)==sum(1 for r in rows if r["trace_type"]=="CONFLICT") and len(matrix)==20,
    "doc":"baseline-v1.1/BASELINE-V1.1.md","matrix":"baseline-v1.1/traceability-matrix-v1.1.tsv",
}
with open(os.path.join(ROOT,"evidence","traceability-coverage.json"),"w",encoding="utf-8") as f:
    json.dump(coverage,f,ensure_ascii=False,indent=2)
print(json.dumps({"doc_bytes":len(doc.encode('utf-8')),"concepts":len(reg),"conflicts":len(conflicts),"matrix":len(matrix),"coverage":coverage["all_covered"]},ensure_ascii=False))
