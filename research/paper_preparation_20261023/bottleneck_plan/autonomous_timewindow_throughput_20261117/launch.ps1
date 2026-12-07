$ErrorActionPreference = 'Stop'
$campaignRoot = $PSScriptRoot
$preflight = Get-Content -LiteralPath (Join-Path $campaignRoot 'preflight.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$authorization = Get-Content -LiteralPath (Join-Path $campaignRoot 'authorization.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($preflight.status -ne 'PASS' -or $authorization.status -ne 'AUTHORIZED_BY_AUTONOMOUS_RESEARCH_REQUEST') { throw 'Admission incomplete' }
if ([DateTimeOffset]::UtcNow -ge [DateTimeOffset]::Parse($authorization.preparation_deadline_utc)) { throw 'Preparation deadline reached' }
if ((Test-Path -LiteralPath (Join-Path $campaignRoot 'launcher.json')) -or (Test-Path -LiteralPath (Join-Path $campaignRoot 'controller_started.json'))) { throw 'Observe existing controller only' }
$python = 'D:\AA_Py\A_Anaconda\python.exe'
$arguments = @('-B', '-X', 'utf8', (Join-Path $campaignRoot 'dispatch.py'))
$controller = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $campaignRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $campaignRoot 'controller.stdout.log') -RedirectStandardError (Join-Path $campaignRoot 'controller.stderr.log') -PassThru
$receipt = [ordered]@{
    status = 'LAUNCHED'
    pid = $controller.Id
    process_started_utc = $controller.StartTime.ToUniversalTime().ToString('o')
    recorded_utc = [DateTimeOffset]::UtcNow.ToString('o')
    executable = $python
    controller = 'dispatch.py'
    deadline_utc = $authorization.deadline_utc
}
$receipt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $campaignRoot 'launcher.json') -Encoding UTF8
$receipt | ConvertTo-Json
