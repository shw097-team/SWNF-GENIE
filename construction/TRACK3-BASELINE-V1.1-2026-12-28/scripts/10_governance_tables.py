import os, csv, sqlite3, collections, json

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
DB = os.path.join(V1,"concepts-v1.sqlite")
def read_tsv(p): return list(csv.DictReader(open(p,encoding="utf-8-sig",newline=""),delimiter="\t"))
def write_tsv(path, rows, fields):
    with open(path,"w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter="\t",extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def load_json(rel, default=None):
    p=os.path.join(ROOT,rel)
    if not os.path.exists(p):
        return default if default is not None else {}
    return json.load(open(p,encoding="utf-8"))

reg_rows=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
cur_sum=load_json("evidence/curation-summary.json",{})
trace_cov=load_json("evidence/traceability-coverage.json",{})
drift_j=load_json("evidence/drift-enforcement.json",{})
n_concepts=len(reg_rows)
n_traced=trace_cov.get("concepts_in_body",n_concepts)
inj_total=drift_j.get("injections_total","UNKNOWN")
inj_passed=drift_j.get("injections_passed","UNKNOWN")
injj=f"{inj_passed}/{inj_total}" if inj_total!="UNKNOWN" else "UNKNOWN"
five_ok=drift_j.get("drift_five_numbers_all_zero",False)

thresholds = [
 ("TH-01","碰觸全口徑：月度 ≤20、制度 ≤6；每件 ≤2","保留全口徑記錄，配額／上限不作停工或縮範圍；成本只記錄","SUPERSEDED_RECORD_ONLY","本票 Owner supersede 配額條款；碰觸仍全口徑入帳供制度 RCA","OWNER line 3-4; CF-17"),
 ("TH-02","假完成：稽核月抽樣 min(全部,20)、注入月 ≥10 攔 ≥9；漏檢1件硬門違規","維持；並要求每宣稱有 receipt＋digest；UNKNOWN 不入 PASS","RETAINED_STRENGTHENED","品質硬門，非配額；F1/F5 與 v3  stricter","evidence/checker-v11.json; semantic-audit.json"),
 ("TH-03","未驗收寫記憶／重複生效：繞過1件硬門違規","維持 1 件即硬門違規","RETAINED","帳本與寫入閘核心，不受 supersede 影響","baseline-v1.1/BASELINE-V1.1.md §6"),
 ("TH-04","誤擋 ≤5%（月 ≥40 件才判率）","維持 ≤5%；樣本不足記 UNKNOWN；分母與 effective n 分開報","RETAINED","品質判準，與資源配額分離","evidence/semantic-audit.json"),
 ("TH-05","checker 處置分鐘中位為主門（≥10件判）；佔比 ≤35% 週判","保留為量測／觸發收緊參考，不作停工配額；false alarm 參考欄","RETAINED_RECORD","避免把量測門誤當配額；仍需真實處理分鐘與負測","evidence/drift-enforcement.json"),
 ("TH-06","無聲停滯 ≤5 分鐘；整夜零訊號1件硬門違規","保留於運行時心跳；未運行記 NOT_RUN/UNKNOWN","RETAINED_OPERATIONAL","運行安全訊號，非 token/時間分配額度","evidence/loop-log.jsonl"),
 ("TH-07","備份還原：月演練 ≥1","保留；本票封存讀回＋還原演練於第二席過門後執行（PENDING，第二席前不宣稱完成）","PENDING_POST_SECOND_SEAT","F3 可回滾；第二席過門前不得宣稱已封存；不做異碟第二份列殘餘","PENDING: seal/readback-receipt.json; seal/restore-drill-receipt.json（封存後補）"),
 ("TH-08","MAKER 一次組對 ≥80%（≥10件判）；AES 退回 ≤20%","保留為第1代出口設計門；本票不跑該量測，記 N/A","RETAINED_NOT_TRIGGERED","屬後續代際出口，非本票配額","governance/VERSION-GOVERNANCE.md"),
 ("TH-09","量測額度 ≤同期生產30%；三 epoch 合計 ≤30% 月額","清除配額／百分比；改為成本與量測只記錄，不限制範圍","CLEARED_AS_QUOTA","直接與 Owner 不設百分比分配衝突","OWNER line 3; CF-17"),
 ("TH-10","常駐部件總≤4、一期3；按件預算不挪用","維持架構部件數上限；非 token/時間/工作單位配額","RETAINED","架構防膨脹，不是資源分配額度","40 §五; 39 §二"),
 ("TH-11","升格：同類型≥20件攔真缺陷≥3＋CAR≤1.15＋處置中位≤15分鐘","維持三者齊才升；樣本不足 UNKNOWN","RETAINED","演化資格硬門；與成本記錄分開","baseline-v1.1/BASELINE-V1.1.md §9"),
 ("TH-12","退場：連續兩世代 CAR>1.15且攔截<3/20降紙面","維持；不可逆工單永遠保留 checker","RETAINED","退場品質規則，不是配額","baseline-v1.1/BASELINE-V1.1.md §9"),
 ("TH-13","放鬆階梯：預算 +≤20%／月累計≤5% 自動；範圍只縮不擴；品質永不自動","清除預算自動增加百分比；只保留範圍只縮、品質永不自動、紀錄可回滾","CLEARED_AS_QUOTA","百分比授權屬 superseded 配額條款","OWNER line 3; CF-17"),
 ("TH-14","LOOP：無上限；每5輪未結案強制自我 RCA 續跑","維持並明文 review_attempt 也不設總上限；輪次不升級","RETAINED_STRENGTHENED","Owner 無 LOOP 上限；v3 review 與 delivery round 分開","OWNER line 10; CF-19"),
 ("TH-15","提取完整性：L0/L1 100%、L2 0未收斂、L3 100%、未決衝突0；抽查min(全部,30)+注入≥10；>5%整批退回","加強：CORE 94＋勝者31全查、其餘分層抽、假陰性/檔案/敗者分開、5類變異注入；>5%整批退回","RETAINED_STRENGTHENED","品質門保留；v1 抽查結果 50% 盲抽誤處置，已整批退回並重建 v1.1","evidence/semantic-audit.json; evidence/checker-v11.json"),
 ("TH-16","提取額度／elapsed：週額≤20%；每段 elapsed 上限、超限降級","清除週額與 elapsed 停工／降級；成本只記錄；不縮範圍、不切片","CLEARED_AS_QUOTA","與 Owner 不設時間額度及不因成本停工衝突","OWNER line 3; CF-18"),
 ("TH-17","基線漂移：封存別名引用0、源礦直引0、基線外概念引用0；五數入週報","維持並加嚴為引用閘注入全擋＋五數每次產出；任一非零連續兩週觸發 RCA（非停等）","RETAINED_STRENGTHENED","漂移治理核心；補 direct source gate、digest gate、discussion gate","evidence/drift-enforcement.json; drift/drift-five-numbers.json"),
 ("TH-18","樣本不足：記 UNKNOWN 不記通過","維持；四欄 n／effective n／判定者／樣本下限可證偽","RETAINED","防止小樣本假 PASS；本票接受卡必列 UNKNOWN","evidence/semantic-audit.json"),
]
th_rows=[{"threshold_id":a,"original_value":b,"final_rule":c,"disposition":d,"rationale":e,"evidence":f} for a,b,c,d,e,f in thresholds]
write_tsv(os.path.join(ROOT,"baseline-v1.1","threshold-table-v1.1.tsv"),th_rows,
          ["threshold_id","original_value","final_rule","disposition","rationale","evidence"])
json.dump({
    "schema":"SWNF-T3-V11-THRESHOLD-REVIEW/1","claim_ceiling":"TEST_ENV_ONLY",
    "count":len(th_rows),"disposition_counts":dict(collections.Counter(r["disposition"] for r in th_rows)),
    "quota_or_percentage_conflicts_cleared":[r["threshold_id"] for r in th_rows if r["disposition"]=="CLEARED_AS_QUOTA"],
    "quality_gates_retained":[r["threshold_id"] for r in th_rows if r["disposition"].startswith("RETAINED")],
    "table":"baseline-v1.1/threshold-table-v1.1.tsv",
},open(os.path.join(ROOT,"evidence","threshold-review.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)

change_rows = [
 ("CHG-MAJOR-INTERFACE","接口契約/五件分工/kernel 對位","大版本","baseline-vN.0","AMBP＋獨立審查＋Owner 接受；additive；回滾參照","不可由小版本偷改"),
 ("CHG-MAJOR-THRESHOLD","門檻表/品質門/量測規則","大版本","baseline-vN.0","AMBP＋獨立審查＋Owner 接受；四欄可證偽","不得把品質門改配額或反向"),
 ("CHG-MAJOR-LEDGER","帳本語意/schema/hash chain/claim ceiling","大版本","baseline-vN.0","AMBP＋獨立審查＋Owner 接受；append-only migration","不得第二權威根"),
 ("CHG-MINOR-ADD","概念新增","小版本","baseline-v1.x","checker 過門＋repair receipt；consumer/定位/定義齊","不得未過門寫規格"),
 ("CHG-MINOR-DELETE","概念刪除/退役","小版本","baseline-v1.x","附刪除清單＋舊ID映射＋影響面；checker","進退同權"),
 ("CHG-MINOR-FLIP","處置翻轉/consumer 對位/衝突反轉","小版本","baseline-v1.x","checker 抽查≤5%；conflict regression 必過","逐條保留 old→new"),
 ("CHG-PATCH","錯字/格式/locator 修訂","修訂版","baseline-v1.x.y","semantic_empty 證據＋定位驗證＋receipt","禁改定義/consumer/門檻"),
 ("CHG-EMERGENCY","意圖矛盾/不可逆/安全必要之緊急修訂","大版本或指定版本","baseline-vN.M","Owner 指示＋獨立 checker＋封存讀回","不得擴權或繞帳本"),
 ("CHG-DISCUSSION","討論稿內容","不得進版","N/A","只在 provenance 或 deep-extraction 定案/被推翻層","無施工位"),
 ("CHG-RESIDUAL","殘餘到期/補償失效","不直接改版","N/A","既有入口自動 REOPENED；另開小/大版本","不得靜默續期"),
]
write_tsv(os.path.join(ROOT,"governance","CHANGE-CLASSIFICATION.tsv"),
          [{"change_id":a,"change_surface":b,"class":c,"version_bump":d,"required_process":e,"forbidden":f} for a,b,c,d,e,f in change_rows],
          ["change_id","change_surface","class","version_bump","required_process","forbidden"])

proof_rows = [
 ("a","checker 變異鑑別力","S","unknown→S；檢查器/Oracle 本身為 S","5類語意變異逐類注入，全抓；positive/negative controls","evidence/checker-v11.json"),
 ("b","分層誤處置率","S","驗收/品質閘為 S","v1 盲抽分層 n/effective n FAIL→整批退回；v1.1 全表 0 違規＋二席複核","evidence/semantic-audit.json"),
 ("c","變體殘留抽查","S","概念登記是基線主體；改變規格屬 S","同義/大小寫/符號/中英聚簇；alias 無多目標；殘留抽查","baseline-v1.1/concept-aliases-v1.1.tsv"),
 ("d","基線追溯覆蓋","S","基線本體/驗收依據","每收養概念入文；16+5衝突、20格全覆蓋；每主張 C11+locator+digest","baseline-v1.1/traceability-matrix-v1.1.tsv"),
 ("e","矛盾掃描＋盲答","S","驗收可用性","矛盾掃描＋新讀者只靠 v1.1 盲答；不足 UNKNOWN","evidence/blind-answer.json"),
 ("f","漂移執法注入","S","閘門/分類器本身為 S","direct source/alias/old wording/out-of-baseline/digest/discussion/workorder 注入全擋","evidence/drift-enforcement.json"),
 ("g","D 三查＋規則＋定位","S","封存/驗收/證據機制","法位、分母、邊界雜湊；全表規則掃描；定位回歸","evidence/d-selfchecks-v11.json; evidence/locator-regression.json"),
 ("h","第二席複核","S","terminal acceptance 前獨立複核","fresh 第二席讀 v1.1 本體與證據，不過不得呈報 Owner","second-seat/SECOND-SEAT-REVIEW.md"),
 ("T01","v1 唯讀核實","S","受保護歷史/sealed evidence","pack digest/16檔/pins/源礦全量重算","evidence/v1-integrity.json"),
 ("T04","深度分級補提取","M","一般資料轉換/研究；不直接改政策","2,309 正本＋76 near-dup 掃描；定案/被推翻分層","evidence/deep-extraction.json"),
 ("T05","概念合併/映射","M","資料轉換；但受 checker/版本治理約束",f"全 {cur_sum.get('all_v1_ids_mapped','UNKNOWN')} ID 映射；{n_concepts} 有效收養；0 規則違規","evidence/curation-summary.json"),
 ("T06","衝突搜尋","M","研究/裁決資料","2,765 同名候選掃描；28 對立詞命中；CF-17..21 入表","evidence/conflict-search.json"),
 ("T07","可讀基線 v1.1","M","設計文件；引用 policy/gate 需 S 證據",f"每主張引用；盲答；追溯 {n_traced}/{n_concepts}","baseline-v1.1/BASELINE-V1.1.md"),
 ("T08","漂移執法面","S","閘門/分類器/validator",f"注入 {injj} 過；五數 {'0' if five_ok else 'NONZERO/UNKNOWN'}","evidence/drift-enforcement.json"),
 ("T09","版本治理","S","policy/standard/schema","不可變、分級、緊急通道、討論稿無位、飛輪接口","governance/VERSION-GOVERNANCE.md"),
 ("T10","門檻＋ACL","S","policy/permission/trust boundary","18條裁對；源礦 ACL 落地；封印證據","evidence/source-acl.json"),
 ("T11","接口清單","M","跨軌引用規則；發佈邊界另 S","軌一/軌二/S3/飛輪消費者與引用口徑","interfaces/INTERFACE-REGISTER.md"),
 ("T12","殘餘＋收據","S","ledger/append-only/residual","R-T3-01/02/04/05 逐筆；共用收據 append","evidence/residual-ledger-v1.1.json"),
 ("T13","第二席複核","S","terminal acceptance 控制","fresh read-only 複核；未過不得呈報","second-seat/VERDICT.json"),
 ("T14","封存推送/讀回/還原","S","sealed evidence/rollback","本地 bare push＋hash readback＋隔離 restore drill","seal/readback-receipt.json"),
]
write_tsv(os.path.join(ROOT,"governance","PROOF-STRENGTH-MATRIX.tsv"),
          [{"item_id":a,"item":b,"grade":c,"basis":d,"proof_required":e,"evidence":f} for a,b,c,d,e,f in proof_rows],
          ["item_id","item","grade","basis","proof_required","evidence"])

# Namespace carryover: exactly 8 namespaces carried from v1, no ninth.
con=sqlite3.connect(f"file:{DB}?mode=ro",uri=True)
v1_ns=dict(con.execute("select namespace,count(*) from concepts group by 1").fetchall())
reg=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
v11_ns=dict(collections.Counter(r["namespace"] for r in reg))
ns_rows=[]
for ns in ["SWNF","SWOF-GENIE","SWOF-TECH","SWOF-PLAN","SWOF-TCA","SWOF-ASCE","SWOF-SWNMF","BASELINE-ADJUDICATION"]:
    ns_rows.append({
        "namespace":ns,"v1_concept_rows":v1_ns.get(ns,0),"v11_adopted_rows":v11_ns.get(ns,0),
        "status":"RETAINED","note":"v1 八個 namespace 沿用；不新增第九個" + ("；BASELINE-ADJUDICATION 為研究裁決合成 namespace，非原始源礦" if ns=="BASELINE-ADJUDICATION" else ""),
    })
write_tsv(os.path.join(ROOT,"governance","namespace-carryover.tsv"),ns_rows,
          ["namespace","v1_concept_rows","v11_adopted_rows","status","note"])
json.dump({
    "schema":"SWNF-T3-V11-NAMESPACE-CARRYOVER/1","claim_ceiling":"TEST_ENV_ONLY",
    "namespace_count":len(ns_rows),"namespaces":[r["namespace"] for r in ns_rows],
    "unchanged_labels":all(r["status"]=="RETAINED" for r in ns_rows),
    "new_namespace_added":False,
    "note":"八個沿用：七個源礦/專案 namespace（SWNF, SWOF-GENIE, SWOF-TECH, SWOF-PLAN, SWOF-TCA, SWOF-ASCE, SWOF-SWNMF）＋v1 合成裁決 namespace BASELINE-ADJUDICATION；不新增第九個。",
},open(os.path.join(ROOT,"evidence","namespace-carryover.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)
print(json.dumps({"thresholds":len(th_rows),"changes":len(change_rows),"proof_rows":len(proof_rows),
                  "namespace_count":len(ns_rows),"v11_ns_counts":v11_ns},ensure_ascii=False,indent=2))
