# 重裝步驟（內部匯出 .zip，人工照步，無安裝引擎）
1. 解壓 .zip 到乾淨目錄（新 Muse 實例 workspace 下 muse-fde-profile-team/）。
2. 跑 `python3 scripts/verify_package.py .`：manifest hash 差集零、個人真值掃描零命中、席位/模板/信封齊，才繼續；hash 不符擋匯出宣稱不擋使用；單項不過只退該項宣稱（容錯），真門 fail-closed 只停該分支。
3. 把 collected/AGENTS.md 放宿主常駐憲法位置（~/AGENTS.md），AGENTS-detail.md 已在包根（憲法指針指向包內路徑，不靠人工搬移補）；
   collected/chief-ticket-checks/ 與 collected/muse-fde-distill/ 放 ~/workspace/custom-skills/。
4. 依 personal.example.md 在 USER.md／MEMORY.md／IDENTITY.md 填回個人真值（包內不含真值）；憑證走 Secure Vault。
5. 跑 probes/probe-set-frozen.json 五承重面探測（逐面2/2，合併組不充數）（fresh context，只讀重裝後檔案），逐族不低於基線才可宣稱內部可重裝；
   失敗件入分母照實回報，宣稱降格。
