$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
if ((Test-Path -LiteralPath (Join-Path $taskRoot 'launcher.json')) -or (Test-Path -LiteralPath (Join-Path $taskRoot 'controller_started.json'))) {
    throw 'Controller already started; observe its existing identity.'
}
$taskProcess = Start-Process -FilePath 'D:\AA_Py\A_Anaconda\python.exe' -ArgumentList @('-B','-X','utf8',(Join-Path $taskRoot 'dispatch.py')) -WorkingDirectory $taskRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $taskRoot 'dispatch.stdout.log') -RedirectStandardError (Join-Path $taskRoot 'dispatch.stderr.log') -PassThru
$receipt = [ordered]@{
    pid = $taskProcess.Id
    process_started_utc = $taskProcess.StartTime.ToUniversalTime().ToString('o')
    controller = (Join-Path $taskRoot 'dispatch.py')
    launched_utc = [DateTime]::UtcNow.ToString('o')
    kind = 'detached_local_campaign_controller'
}
$receipt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $taskRoot 'launcher.json') -Encoding utf8
$receipt | ConvertTo-Json
