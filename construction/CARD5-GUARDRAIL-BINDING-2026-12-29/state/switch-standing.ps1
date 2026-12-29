$ErrorActionPreference='Stop'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 3) -RepetitionDuration (New-TimeSpan -Days 3650)
Set-ScheduledTask -TaskName 'SWNF-CARD5-W-SOAK-C5-3H' -Trigger $trigger | Out-Null
Export-ScheduledTask -TaskName 'SWNF-CARD5-W-SOAK-C5-3H' | Out-File -Encoding utf8 'C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\CARD5-GUARDRAIL-BINDING-2026-12-29\monitoring\scheduler-evidence\SWNF-CARD5-W-SOAK-C5-3H.standing.xml'
$trigger = New-ScheduledTaskTrigger -Daily -At '03:05'
Set-ScheduledTask -TaskName 'SWNF-CARD5-W-CARD18-PROPOSAL-DAILY' -Trigger $trigger | Out-Null
Export-ScheduledTask -TaskName 'SWNF-CARD5-W-CARD18-PROPOSAL-DAILY' | Out-File -Encoding utf8 'C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\CARD5-GUARDRAIL-BINDING-2026-12-29\monitoring\scheduler-evidence\SWNF-CARD5-W-CARD18-PROPOSAL-DAILY.standing.xml'
$trigger = New-ScheduledTaskTrigger -Daily -At '03:35'
Set-ScheduledTask -TaskName 'SWNF-CARD5-W-EXPIRY-DAILY' -Trigger $trigger | Out-Null
Export-ScheduledTask -TaskName 'SWNF-CARD5-W-EXPIRY-DAILY' | Out-File -Encoding utf8 'C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\CARD5-GUARDRAIL-BINDING-2026-12-29\monitoring\scheduler-evidence\SWNF-CARD5-W-EXPIRY-DAILY.standing.xml'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
Set-ScheduledTask -TaskName 'SWNF-CARD5-W-DEADMAN' -Trigger $trigger | Out-Null
Export-ScheduledTask -TaskName 'SWNF-CARD5-W-DEADMAN' | Out-File -Encoding utf8 'C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\CARD5-GUARDRAIL-BINDING-2026-12-29\monitoring\scheduler-evidence\SWNF-CARD5-W-DEADMAN.standing.xml'
Write-Output 'STANDING_SET'
