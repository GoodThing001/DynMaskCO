param([Parameter(Mandatory=$true)][string]$InputPath,[Parameter(Mandatory=$true)][string]$OutputDir)
$ErrorActionPreference = 'Stop'
$deckPath = (Resolve-Path -LiteralPath $InputPath).Path
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$renderDir = (Resolve-Path -LiteralPath $OutputDir).Path
$pptApp = New-Object -ComObject PowerPoint.Application
$deck = $null
try {
  $deck = $pptApp.Presentations.Open($deckPath, $true, $false, $false)
  $deck.Export($renderDir, 'PNG', 1600, 900)
  $deck.SaveAs((Join-Path $renderDir 'deck.pdf'), 32)
  Write-Output ('Slides=' + $deck.Slides.Count)
} finally {
  if ($null -ne $deck) { $deck.Close() }
  if ($pptApp.Presentations.Count -eq 0) { $pptApp.Quit() }
}
