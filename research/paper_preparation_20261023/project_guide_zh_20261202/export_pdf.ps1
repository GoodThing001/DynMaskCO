param([string]$DocumentPath)
$ErrorActionPreference = 'Stop'
$resolvedDocument = (Resolve-Path -LiteralPath $DocumentPath).Path
$pdfPath = [IO.Path]::ChangeExtension($resolvedDocument, '.pdf')
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
$document = $null
try {
    $document = $word.Documents.Open($resolvedDocument)
    $document.Fields.Update() | Out-Null
    $document.Repaginate()
    $pages = $document.ComputeStatistics(2)
    $document.Save()
    $document.ExportAsFixedFormat($pdfPath, 17)
    Write-Output "Pages=$pages"
    Write-Output $pdfPath
}
finally {
    if ($null -ne $document) { $document.Close(0) }
    $word.Quit()
    [Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
