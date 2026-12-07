param([string]$Version='v01')
$ErrorActionPreference='Stop'
$taskDir=$PSScriptRoot
$outDir=Join-Path $taskDir ('versions/' + $Version)
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$pptApp=New-Object -ComObject PowerPoint.Application
$deck=$null
try {
  $deck=$pptApp.Presentations.Open((Join-Path $taskDir 'source/MASKCO_静态冷链模型汇报_统一前瞻实验_20261121.pptx'),$true,$false,$false)
  $null=$deck.Slides.InsertFromFile((Join-Path $taskDir 'build/appendix.pptx'),20)
  for($i=21;$i -le $deck.Slides.Count;$i++) {
    $slide=$deck.Slides.Item($i)
    foreach($coords in @(@(0,0,960,15),@(0,525,960,15),@(0,0,24,540),@(936,0,24,540))) {
      $bar=$slide.Shapes.AddShape(1,$coords[0],$coords[1],$coords[2],$coords[3])
      $bar.Fill.ForeColor.RGB=0x523E29
      $bar.Line.Visible=0
      $bar.ZOrder(1)
    }
    $head=$slide.Shapes.AddShape(1,24,15,912,45)
    $head.Fill.Visible=0
    $head.Line.ForeColor.RGB=0x523E29
    $head.Line.Weight=0.5
    $head.ZOrder(1)
    $page=$slide.Shapes.AddTextbox(1,898,504,27,15)
    $page.Name='Page number'
    $page.TextFrame.MarginLeft=0
    $page.TextFrame.MarginRight=0
    $page.TextFrame.TextRange.Font.Name='Times New Roman'
    $page.TextFrame.TextRange.Font.Size=10
    $page.TextFrame.TextRange.Font.Color.RGB=0x523E29
    $page.TextFrame.TextRange.ParagraphFormat.Alignment=3
    $null=$page.TextFrame.TextRange.InsertSlideNumber()
  }
  for($i=1;$i -le 20;$i++) {
    foreach($shape in $deck.Slides.Item($i).Shapes) {
      if($shape.HasTable -eq -1) {
        for($r=1;$r -le $shape.Table.Rows.Count;$r++) {
          for($c=1;$c -le $shape.Table.Columns.Count;$c++) {
            $cellRange=$shape.Table.Cell($r,$c).Shape.TextFrame.TextRange
            if($i -eq 15 -and $c -eq 1) {
              if($r -eq 3){$cellRange.Text="插位保护 SLOT`r（最短可行绕行保护位）"}
              if($r -eq 4){$cellRange.Text="MaskCO–OrderSplit`r（完整方法）"}
            }
            if($i -eq 10) {
              $null=$cellRange.Replace('FER–LARES, ITSC 2026；作者库','FER–LARES；作者数据仓库')
              $null=$cellRange.Replace('FER－LARES, ITSC 2026；作者库','FER–LARES；作者数据仓库')
              if($cellRange.Text.Contains('ITSC 2026')){$cellRange.Text='FER–LARES；作者数据仓库'}
              $null=$cellRange.Replace('GH block2 大规模数据测试','GH block2 区块压力测试')
            }
          }
        }
      }
      if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1) {
        $tr=$shape.TextFrame.TextRange
        $null=$tr.Replace('2026年11月21日','2026年12月3日')
        $null=$tr.Replace('模型设计与统一前瞻实验','模型设计、补充实验与相关方法')
        if($i -eq 9 -and $shape.Top -lt 80) { $null=$tr.Replace('整体框架：冻结预测、经济重构与分车形成搜索闭环','搜索实现：顺序分车与候选重插共享热图') }
        if($i -eq 15) {
          $null=$tr.Replace('基础距离重构','插位保护 SLOT')
          $null=$tr.Replace('最短可行插位保护距离重构','完整方法 ORDER_SPLIT')
        }
        if($i -eq 2 -and $tr.Text.Contains('International Journal')) {
          $tr.Text='品质衰减参数参考 IJPE（2020），DOI：10.1016/j.ijpe.2020.107849。主实验车厢恒温 275 K，约 1.85 ℃。'
          $tr.Font.Size=13.5
          $shape.Top=485
          $shape.Height=28
        }
        if($i -eq 10){$null=$tr.Replace('所有实验均为100客户','本批62例均为100客户')}
        if($shape.Top -lt 65 -and $tr.Text.Length -gt 12) {
          switch($i) {
            10 {$tr.Text='原统一批次：训练、前瞻迁移与压力测试'}
            11 {$null=$tr.Replace('统一评价','原统一评价')}
            12 {$null=$tr.Replace('三来源主结果','原三来源主结果')}
            13 {$null=$tr.Replace('前瞻结果','原前瞻结果')}
            14 {$null=$tr.Replace('逐城市表现','原前瞻逐城市表现')}
            15 {$tr.Text='原开发消融：基础掩码与完整框架比较'}
            16 {$null=$tr.Replace('同规则','原批次同规则')}
            17 {$null=$tr.Replace('十种子轨迹','原十种子轨迹')}
          }
        }
        if($i -eq 18 -and $tr.Text.Contains('这里研究的是固定配送方案')) {
          $tr.Text='固定车队重新计价；九种冷链情景的独立重新求解与可行性分析见补充实验章节。'
          $tr.Font.Size=16
        }
        if($i -eq 20) {$null=$tr.Replace('研究结论：完整方法的竞争力与机制证据','原前瞻批次：完整方法与学习增量')}
        if($i -gt 1 -and $shape.Top -gt 490 -and $shape.Left -gt 880 -and $tr.Text.Trim() -match '^\d{1,2}$') {$tr.Text=[string]$i}
      }
    }
  }
  $slide15=$deck.Slides.Item(15)
  $legendCover=$slide15.Shapes.AddShape(1,548,281,250,16)
  $legendCover.Fill.ForeColor.RGB=0xFFFFFF
  $legendCover.Line.Visible=0
  $legendNames=@('插位保护','同规则距离','完整方法')
  $legendColors=@(0x7CA1B7,0xB8A68F,0x856C32)
  for($j=0;$j -lt 3;$j++) {
    $mark=$slide15.Shapes.AddShape(1,(551+83*$j),286,7,5)
    $mark.Fill.ForeColor.RGB=$legendColors[$j]
    $mark.Line.Visible=0
    $label=$slide15.Shapes.AddTextbox(1,(561+83*$j),280,72,16)
    $label.TextFrame.TextRange.Text=$legendNames[$j]
    $label.TextFrame.TextRange.Font.Name='华文楷体'
    $label.TextFrame.TextRange.Font.Size=8.5
  }
  $output=Join-Path $outDir ('MASKCO_静态冷链完整汇报_20261203_'+$Version+'.pptx')
  $deck.SaveAs($output,24)
  $deck.Export((Join-Path $outDir 'pages'),'PNG',1600,900)
  $deck.SaveAs((Join-Path $outDir ('MASKCO_静态冷链完整汇报_20261203_'+$Version+'.pdf')),32)
  Write-Output ('Output=' + $output)
  Write-Output ('Slides=' + $deck.Slides.Count)
} finally {
  if($null -ne $deck){$deck.Close()}
  if($pptApp.Presentations.Count -eq 0){$pptApp.Quit()}
}
