import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const dependency = path.join(process.argv[2], '@oai/artifact-tool/dist/artifact_tool.mjs');
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(dependency));
const data = JSON.parse(await fs.readFile(path.join(here, 'table_data.json'), 'utf8'));
const workbook = Workbook.create();
const sheet = workbook.worksheets.add('主流方法性能对比');
const columns = ['模型／代码', '实验配置', '期刊／会议（年份）或软件出处', '等级'];
const metrics = [
  ['净效益 U ↑', 15, '#,##0.00'],
  ['严格可行率 ↑', 13, '0.0%'],
  ['V2 − 该法 U', 15, '+#,##0.00;-#,##0.00;0.00'],
  ['V2 胜／平／负', 13, '@'],
  ['实际用时 s ↓', 12, '0.00'],
];
const first = 2;
const rowCount = data.rows.length;
const width = columns.length + data.columns.length * metrics.length;
const fill = ['#DDE9F3', '#E5EEF1'];
const range = (r, c, h = 1, w = 1) => sheet.getRangeByIndexes(r,c,h,w);
const font = (r, style = {}) => Object.assign(r.format.font,
  {name:'Microsoft YaHei',size:10,color:'#233B50',...style});

function merge(r, value) {
  r.merge();
  r.values = [[value]];
  return r;
}
function note(cell, text) {
  const address = cell.address.split('!').at(-1);
  workbook.notes.add({id:`${sheet.name}:${address}`,target:{cell:{
    sheetId:sheet.sheetId,sheetName:sheet.name,address
  }}, authorId:'',createdAt:'',body:{plainText:text}});
}

sheet.showGridLines = false;
const title = merge(range(0,0,1,9), '严格冷链车辆路径优化 · 外部方法性能对比');
title.format.rowHeight = 32;
font(title,{size:15,bold:true});
const caption = merge(range(1,0,1,9),
  `22 个方法配置  /  141 个原始实例情景  /  单核同机 60 秒  /  收据 ${data.completed.toLocaleString()} / ${data.expected.toLocaleString()}`);
caption.format.rowHeight = 25;
font(caption,{color:'#336B87'});
const body = range(first+2,0,rowCount,width);
body.values = data.rows;
body.format.rowHeight = 34;
body.format.verticalAlignment = 'center';
font(body);

for (let j=0;j<rowCount;j++) {
  const row=range(first+2+j,0,1,width);
  if (j===0 || j%2===0) row.format.fill=j===0?'#E4EFE8':'#F5F8FA';
  if (j===0) font(row,{bold:true,color:'#28553F'});
}
for (let i=0;i<columns.length;i++) {
  const header=merge(range(first,i,2),columns[i]);
  Object.assign(header.format,{fill:'#233B50',horizontalAlignment:'center',verticalAlignment:'center',wrapText:true});
  range(first,i,rowCount+2).format.columnWidth=[22,29,40,17][i];
  range(first+2,i,rowCount).format.wrapText=true;
  font(header,{bold:true,color:'#FFFFFF'});
}

for (let i=0;i<data.columns.length;i++) {
  const left=columns.length+i*metrics.length;
  const title=merge(range(first,left,1,metrics.length),data.columns[i]);
  Object.assign(title.format,{fill:fill[i%fill.length],horizontalAlignment:'center',verticalAlignment:'center',rowHeight:25});
  font(title,{bold:true});
  for (const [j,[name,colWidth,format]] of metrics.entries()) {
    const header=range(first+1,left+j);
    header.values=[[name]];
    Object.assign(header.format,{fill:fill[i%fill.length],horizontalAlignment:'center',verticalAlignment:'center',
                                 rowHeight:30,wrapText:true});
    range(first,left+j,rowCount+2).format.columnWidth=colWidth;
    const values=range(first+2,left+j,rowCount);
    values.setNumberFormat(format);
    values.format.horizontalAlignment=j===3?'center':'right';
    font(header,{bold:true,size:9});
  }
  for (const [j,row] of data.rows.entries()) {
    const value=row[left+2];
    if (typeof value==='number' && value<-.01) font(range(first+2+j,left+2),{color:'#A0332C'});
    note(range(first+2+j,left),data.notes[j].groups[i]);
  }
}
for (const [j,i] of data.highlights) {
  const cell=range(first+2+j,i);
  cell.format.fill='#D1E8D9';
  font(cell,{bold:true,color:'#255544'});
}

const rankingLink='https://www.ccf.org.cn/Academic_Evaluation/By_category/2026-03-31/870181.shtml';
const gradeLinks = {
  'SJR Q2':'https://www.scimagojr.com/journalsearch.php?clean=0&q=21101278441&tip=sid',
  'CCF B · SJR Q1':`${rankingLink}\nhttps://www.scimagojr.com/journalrank.php?category=1803`,
};
for (const [i,{link}] of data.notes.entries()) {
  if (link) {
    const source=range(first+2+i,2);
    note(source,link);
    font(source,{color:'#205E83'});
  }
  const grade=data.rows[i][3];
  const source=gradeLinks[grade] ?? (grade.startsWith('CCF')?rankingLink:
    grade==='SJR Q1'?'https://www.scimagojr.com/journalrank.php?category=1803':null);
  if (source) note(range(first+2+i,3),source);
}

const lines=[
  '差额为共同可行实例上 V2 减该行方法的平均净效益。胜平负以 V2 为视角，±0.01 U 内记平。净效益批注包含首解、实测经济损失差距、货损、制冷、里程、车辆和最低到货品质。',
  '严格可行率按全部登记实例计算，含 Solomon 的 9 个已证不可行实例。净效益按可行例取均值。实际用时按非证书实例取墙钟均值。绿色仅在整组可行率相同时标示最高净效益。',
  '八个旧构造模型在新增中大规模样本沿用冻结权重，按整条线路以约百客为目标分块。道路适配保留有向行驶时间和原车数，原始整车队经同一评价器复核。',
  '搜索终值以 60 秒内完成可行性核验的最好解为准，墙钟用时包含回传开销。XLTW 三档使用同批母例的前缀，独立 500 客列使用另外 30 个母例。',
  'CCF 使用 2026 第七版，SJR 使用 2025 分区。软件使用官方出处。发表渠道和等级来源位于对应单元格批注。',
];
for (const [j,line] of lines.entries()) {
  const r=merge(range(first+rowCount+2+j,0,1,9),line);
  Object.assign(r.format,{rowHeight:24,verticalAlignment:'center',wrapText:true});
  font(r,{size:9,color:'#43596A'});
}

sheet.freezePanes.freezeRows(first+2);
sheet.freezePanes.freezeColumns(1);
const complete = data.completed===data.expected;
const file = path.join(here,complete?'MASKCO全方法全数据集对照.xlsx':'MASKCO全方法全数据集对照_实验进行中.xlsx');
await (await SpreadsheetFile.exportXlsx(workbook)).save(file);
if (process.argv.includes('--preview')) {
  const preview=await workbook.render({sheetName:sheet.name,range:'A1:N11',scale:1.0,format:'png'});
  await fs.writeFile(path.join(here,'sheet_preview.png'),new Uint8Array(await preview.arrayBuffer()));
}
console.log(file);
