param([string[]]$Files)
$ErrorActionPreference='Stop'
$wordModelDoc=$null
try {
  $wordModelDoc=New-Object -ComObject Word.Application
  $wordModelDoc.Visible=$false
  $wordModelDoc.DisplayAlerts=0
  foreach($inputDoc in $Files) {
    $resolvedDoc=(Resolve-Path -LiteralPath $inputDoc).Path
    $docModel=$wordModelDoc.Documents.Open($resolvedDoc,$false,$false)
    try {
      foreach($tocModel in $docModel.TablesOfContents) { $tocModel.Update() }
      $docModel.Fields.Update() | Out-Null
      $docModel.Repaginate()
      $docModel.Save()
      $pdfModel=[System.IO.Path]::ChangeExtension($resolvedDoc,'.pdf')
      $docModel.ExportAsFixedFormat($pdfModel,17)
      Write-Output ('EXPORTED '+$pdfModel+' PAGES '+$docModel.ComputeStatistics(2))
    } finally { $docModel.Close(0); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($docModel) }
  }
} finally {
  if($wordModelDoc) { $wordModelDoc.Quit(); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wordModelDoc) }
}
