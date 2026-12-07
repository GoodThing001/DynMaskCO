$ErrorActionPreference = 'Stop'
$surveyRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$docPath = Join-Path $surveyRoot 'MASKCO静态冷链路由研究总报告_20261022.docx'
$qaRoot = Join-Path $surveyRoot 'qa_render'
[System.IO.Directory]::CreateDirectory($qaRoot) | Out-Null
$pdfPath = Join-Path $qaRoot 'report.pdf'
$wordApp = $null
$reportDoc = $null
try {
    $wordApp = New-Object -ComObject Word.Application
    $wordApp.Visible = $false
    $wordApp.DisplayAlerts = 0
    $reportDoc = $wordApp.Documents.Open($docPath, $false, $false)
    $reportDoc.Fields.Update() | Out-Null
    foreach ($toc in $reportDoc.TablesOfContents) { $toc.Update() }
    $reportDoc.Repaginate()
    foreach ($toc in $reportDoc.TablesOfContents) { $toc.UpdatePageNumbers() }
    $reportDoc.Save()
    $reportDoc.ExportAsFixedFormat($pdfPath, 17)
    $pageCount = $reportDoc.ComputeStatistics(2)
    [pscustomobject]@{ pages=$pageCount; renderer='Microsoft Word'; docx=$docPath; pdf=$pdfPath; toc_count=$reportDoc.TablesOfContents.Count } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $qaRoot 'render_info.json') -Encoding utf8
    Write-Output "Word render complete: $pageCount pages"
}
finally {
    if ($null -ne $reportDoc) { $reportDoc.Close($false) }
    if ($null -ne $wordApp) { $wordApp.Quit() }
}
