@echo off
setlocal
set "SWNF_SCHEDULER_TASK=SWNF-CARD5-W-CARD18-PROPOSAL-DAILY"
"C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1221-1159-0_26.1221.1159.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe" -B "C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\CARD5-GUARDRAIL-BINDING-2026-12-29\harness\watcher_runner.py" --watcher W-CARD18-PROPOSAL-DAILY --trigger-source scheduled --scheduler-task SWNF-CARD5-W-CARD18-PROPOSAL-DAILY >> "C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\CARD5-GUARDRAIL-BINDING-2026-12-29\state\scheduler-runs\SWNF-CARD5-W-CARD18-PROPOSAL-DAILY.log" 2>&1
exit /b %ERRORLEVEL%
