import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(
  path.join(process.argv[2], '@oai/artifact-tool/dist/artifact_tool.mjs')));
const data = JSON.parse(await fs.readFile(path.join(here, '../single_table_20261210/table_data.json'), 'utf8'));
const book = Workbook.create();
const sheet = book.worksheets.add('主流方法性能对比');
const labels = ['模型／代码', '实验配置', '期刊／会议（年份）或软件出处', '等级'];
const metrics = [
  ['净效益 U ↑', 16, '#,##0.00'],
  ['严格可行率 ↑', 13, '0.0%'],
  ['V2 − 该法 U', 16, '+#,##0.00;-#,##0.00;0.00'],
  ['V2 胜／平／负', 14, '@'],
  ['实际用时 s ↓', 13, '0.00'],
];
const width = labels.length + data.columns.length * metrics.length;
const rows = data.rows.length;
const range = (r,c,h=1,w=1) => sheet.getRangeByIndexes(r,c,h,w);
const font = (r, detail={}) => Object.assign(r.format.font, {name:'Times New Roman',size:11,color:'#000000',...detail});
const ink = '#000000';
const line = (r, edge, style='thin') => { r.format.borders = {[edge]:{style,color:ink}}; };

function merged(r, value) {
  r.merge();
  r.values = [[value]];
  return r;
}

function note(cell, plainText) {
  const address = cell.address.split('!').at(-1);
  book.notes.add({id:`${sheet.name}:${address}`,target:{cell:{sheetId:sheet.sheetId,
    sheetName:sheet.name,address}},authorId:'',createdAt:'',body:{plainText}});
}

sheet.showGridLines = false;
const title = merged(range(0,0,1,9), '严格冷链车辆路径优化的外部方法对比');
font(title,{bold:true,size:15});
title.format.rowHeight = 24;
const scope = merged(range(1,0,1,9), `固定 60 秒，同机单核。22 个配置，141 个实例情景，${data.completed} 条完整结果。`);
font(scope,{size:10});
scope.format.rowHeight = 22;
const body = range(4,0,rows,width);
body.values = data.rows;
font(body);
body.format.verticalAlignment = 'center';
body.format.rowHeight = 28;
font(range(4,0,1,width),{bold:true});
for (let i=0;i<labels.length;i++) {
  const head=merged(range(2,i,2),labels[i]);
  Object.assign(head.format,{horizontalAlignment:'center',verticalAlignment:'center',wrapText:true});
  font(head,{bold:true});
  range(2,i,rows+2).format.columnWidth=[23,31,42,18][i];
  range(4,i,rows).format.wrapText=true;
}
for (let i=0;i<data.columns.length;i++) {
  const left=labels.length+i*metrics.length;
  const head=merged(range(2,left,1,metrics.length),data.columns[i]);
  Object.assign(head.format,{horizontalAlignment:'center',verticalAlignment:'center',rowHeight:22});
  font(head,{bold:true});
  for (const [j,[label, colWidth, format]] of metrics.entries()) {
    const header=range(3,left+j);
    header.values=[[label]];
    Object.assign(header.format,{horizontalAlignment:'center',verticalAlignment:'center',rowHeight:24,wrapText:true});
    font(header,{bold:true,size:10});
    range(2,left+j,rows+2).format.columnWidth=colWidth;
    const values=range(4,left+j,rows);
    values.setNumberFormat(format);
    values.format.horizontalAlignment=j===3?'center':'right';
  }
  for (const [j,entry] of data.notes.entries()) note(range(4+j,left),entry.groups[i]);
}
line(range(2,0,1,width),'top','medium');
line(range(3,0,1,width),'bottom');
line(range(4+rows-1,0,1,width),'bottom','medium');
for (const [row,col] of data.highlights) font(range(4+row,col),{bold:true});

const ccf='https://www.ccf.org.cn/Academic_Evaluation/By_category/2026-03-31/870181.shtml';
const sjr='https://www.scimagojr.com/journalrank.php?category=1803';
for (const [i,{link}] of data.notes.entries()) {
  if (link) note(range(4+i,2),link);
  const grade=data.rows[i][3];
  const citation=grade==='SJR Q2'?'https://www.scimagojr.com/journalsearch.php?clean=0&q=21101278441&tip=sid':
    grade==='CCF B · SJR Q1'?`${ccf}\n${sjr}`:grade.startsWith('CCF')?ccf:grade==='SJR Q1'?sjr:null;
  if (citation) note(range(4+i,3),citation);
}
const notes=[
  '配对差和胜平负使用共同可行例，±0.01 U 内记平。可行率分母包含 Solomon 的 9 个已证不可行实例。净效益按各法可行例平均。',
  '整组可行率相同时，最高净效益加粗。首解、经济损失、货损、制冷、里程、车辆和最低到货品质见净效益单元格批注。',
  '实际用时为非证书实例的墙钟均值，含回传开销。中大规模构造模型沿用冻结权重并按整条线路分块。道路组使用有向时间和原车数上限。',
  'XLTW 三档共享母例前缀。独立 500 客组使用另外 30 个母例。等级沿用原表的 CCF 2026 第七版及 SJR 2025 口径。',
];
for (const [i,value] of notes.entries()) {
  const item=merged(range(4+rows+i,0,1,9),value);
  Object.assign(item.format,{rowHeight:24,verticalAlignment:'center',wrapText:true});
  font(item,{size:10});
}
sheet.freezePanes.freezeRows(4);
sheet.freezePanes.freezeColumns(4);
book.recalculate();
const review=await book.render({sheetName:sheet.name,range:'A1:N11',scale:1.1,format:'png'});
await fs.writeFile(path.join(here,'review/table.png'),new Uint8Array(await review.arrayBuffer()));
const inspection=await book.inspect({kind:'table',range:`${sheet.name}!A3:N7`,tableMaxRows:5,tableMaxCols:14,maxChars:3500});
await fs.writeFile(path.join(here,'review/table.ndjson'),inspection.ndjson);
await (await SpreadsheetFile.exportXlsx(book)).save(path.join(here,'DynMaskCO-CC/03_对照表与数据/DynMaskCO-CC全方法全数据集对照.xlsx'));
