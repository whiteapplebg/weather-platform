# Run from an elevated PowerShell prompt on the target server only.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = (Resolve-Path (Join-Path $root '.venv-offline\Scripts\python.exe')).Path
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument '-B frontend\proxy_server.py --offline'
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\LOCAL SERVICE' -LogonType ServiceAccount
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'WeatherPlatform-Offline' -Action $action -Trigger $trigger -Principal $principal -Settings $settings
