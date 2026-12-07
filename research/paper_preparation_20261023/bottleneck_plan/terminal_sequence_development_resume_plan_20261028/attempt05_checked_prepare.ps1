param(
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$Workspace,
    [Parameter(Mandatory=$true)][string]$Adapt,
    [Parameter(Mandatory=$true)][string]$Tests
)
$ErrorActionPreference = 'Stop'
if (-not [System.IO.Path]::IsPathRooted($Workspace)) { throw 'Absolute workspace required' }
$taskWorkspace = [System.IO.Path]::GetFullPath($Workspace)
$taskLogs = Join-Path $taskWorkspace 'regression'
New-Item -ItemType Directory -Path $taskLogs -Force | Out-Null
& $Python -B $Adapt --workspace $taskWorkspace *> (Join-Path $taskLogs 'adapt.log')
$taskAdaptExit = $LASTEXITCODE
[System.IO.File]::WriteAllText((Join-Path $taskLogs 'adapt.exit'), [string]$taskAdaptExit)
if ($taskAdaptExit -ne 0) { exit $taskAdaptExit }
& $Python -B $Tests $taskLogs *> (Join-Path $taskLogs 'test.log')
$taskTestExit = $LASTEXITCODE
[System.IO.File]::WriteAllText((Join-Path $taskLogs 'test.exit'), [string]$taskTestExit)
exit $taskTestExit
