# 蒸餾清單凍結（卡M-19段三，卡M-22照卡M-21 §8修補）

凍結格式每件八欄：來源／授權／釘版／抽什麼／落點／上下文成本／拔除成本／狗食驗證票。
八欄語意判準（自家規則不打折）：授權欄只認授權名稱（官方 playbook／專有／公開綜述不是授權）；
釘版欄只認版號或 commit（日期釘版／概念釘版不是釘版）；UNVERIFIED 欄該件自動降「概念參考不進包」，
只退該件不拖整包（容錯）。標不進包者不給落點概念，落點句墓碑；釘版核實後走新呈請新指紋才准入清單。
第二席核銷收據（明標 bounded）與 SkillSpector 進包前掃描收據入包前必備，缺收據該件停在清單不落包：
現況兩收據皆缺，照帳 UNVERIFIED，直接整合件停在清單、宣稱降格，不假稱已掃描。
整包外來技能不採；作者自述效能數字不作宣稱依據。

## 格式層引用與直接整合（非常駐）

| 來源 | 授權 | 釘版 | 抽什麼 | 落點 | 上下文成本 | 拔除成本 | 狗食驗證票 |
|---|---|---|---|---|---|---|---|
| Agent Skills 標準格式 | 開放標準（格式層引用） | 版號 UNVERIFIED 照帳不承重 | SKILL.md frontmatter 格式層 | 包內 skill 格式（版號核實前不標直接整合） | 約100 tokens/skill | 低 | 卡M-22 |
| SkillSpector | Apache-2.0 | v2.14.0；禁用 OSV 惡意舊版 | 外來 skill 進場掃描；分數不作安全宣稱 | 蒸餾程序進包前掃描（工具本體不入包；掃描收據缺，停在清單） | 0 常駐 | 低 | 卡M-22 |
| Promptfoo | MIT | 0.128.0；禁用 latest | 改版回歸探測可選執行面 | probes/ 可選執行面（不入包依賴） | 0 常駐 | 低 | 卡M-22 |

## 抽取改寫（授權＋釘版雙過才給落點）

| 來源 | 授權 | 釘版 | 抽什麼 | 落點 | 上下文成本 | 拔除成本 | 狗食驗證票 |
|---|---|---|---|---|---|---|---|
| FDEOps | MIT | v5.11.1（skill 數衝突照帳） | who-decides、audit、what-breaks 證據欄 | 歸責模型、RCA 形狀 | 0（概念） | 低 | 卡M-22 |
| Spec Kit | MIT | v1.5.1 | constitution 分層、converge 差集 | AGENTS vNext 分層、差集一行 | 0 | 低 | 卡M-22 |
| gstack | MIT | v1.116.2.0（常駐 token 衝突 UNVERIFIED 不承重） | 只抽提問／拆解／範圍凍結語意；整包不採 | 規劃席職能卡 | 0 | 低 | 卡M-22 |
| Matt Pocock skills | MIT | commit a4351dd | 只抽 to-spec／to-tickets／handoff 形狀 | templates/HANDOFF | 0 | 低 | 卡M-22 |
| pm-skills product-on-purpose | Apache-2.0（CC BY-NC-SA 版文字避開） | v2.36.1 | 需求／痛點概念欄位 | 原意一頁模板 | 0 | 低 | 卡M-22 |

## 概念參考不進包（無落點；舊落點句墓碑）

| 來源 | 不進包理由 |
|---|---|
| Anthropic FDE playbook | 授權欄「官方 playbook」不是授權名稱；日期不是釘版 |
| Palantir Echo/Delta | 專有組織方法不是授權；概念釘版不是釘版 |
| OpenSpec | 釘版兩說 UNVERIFIED；核實後走新呈請新指紋 |
| rpraharaj | 無 release 版號 UNVERIFIED |
| context file 研究 | 公開研究綜述不是授權；日期不是釘版 |
| handoff receipt 多源收斂 | 公開草案不是授權名稱；日期不是釘版 |
| AgentSmith | MIT 但只有日期、無版號/commit 釘版；整包不採（宿主錯位） |

## 整包不採（墓碑，不得復活，復活走新呈請新指紋）

gstack、Matt Pocock skills、FDEOps、rpraharaj、pm-skills、AgentSmith 整包不採：
常駐上下文成本換重疊器官、雙帳、宿主錯位。砍單其餘 13 件照卡M-18 §2。
SBB 狀態：Agent Skills Active（格式層）、SkillSpector 與 Promptfoo Selected、
概念抽取件 Named、chief-ticket-checks delta Active（shadow）。

- prompt-writing（卡M-26 蒸餾自有文字，卡M-27 補列）：素材 superpowers／grill-me／Codex 四段／Anthropic 最小高訊號／prompt-master／prompt-generator／mattpocock to-spec 皆概念參考、不直裝、不複製原文，版號授權 UNVERIFIED 降概念參考照帳；SkillSpector 掃描收據待補為明標 baseline 例外（純文字無 script、重掃觸發=內容 hash 變更、到期=檢視錨 5 件真件或 30 天），非永久豁免、非已掃宣稱。
