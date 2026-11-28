<#
.SYNOPSIS
A task of the Windows Task Scheduler that writes the digest of the day when the server is not running.

.DESCRIPTION
Runs `orbit digest --write` every morning at 08:00 (later, if the computer was asleep) and at logon,
without a console window. The task belongs to the current user: nothing runs when nobody is logged on.
Nothing is registered until this script is run by hand (ADR 0012).

  powershell -ExecutionPolicy Bypass -File bin\digest-task.ps1 -WhatIf   show what would be done
  powershell -ExecutionPolicy Bypass -File bin\digest-task.ps1           register the task
  powershell -ExecutionPolicy Bypass -File bin\digest-task.ps1 -At 07:30 another time of day
  powershell -ExecutionPolicy Bypass -File bin\digest-task.ps1 -Remove   take it away
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$At = '08:00',
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'

$name = 'Orbit digest'
$project = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $project 'backend'
# pythonw: no console window; the .exe launcher of the package is blocked by Smart App Control.
$pythonw = Join-Path $backend '.venv\Scripts\pythonw.exe'

if ($Remove) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        if ($PSCmdlet.ShouldProcess($name, 'Unregister the scheduled task')) {
            Unregister-ScheduledTask -TaskName $name -Confirm:$false
            Write-Output "removed: $name"
        }
    } else {
        Write-Output "there is no task '$name'"
    }
    return
}

if (-not (Test-Path $pythonw)) {
    throw "no $pythonw - run 'uv sync' in $backend first"
}
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pythonw -Argument '-m orbit digest --write' -WorkingDirectory $backend
$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At $At),
    (New-ScheduledTaskTrigger -AtLogOn -User $user)
)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

if ($PSCmdlet.ShouldProcess($name, "Register: $pythonw -m orbit digest --write, daily at $At and at logon")) {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Settings $settings `
        -Principal $principal -Description 'Writes the digest of the day into the Obsidian vault (orbit, ADR 0012)' -Force | Out-Null
    Write-Output "registered: $name (daily at $At and at logon)"
}
