import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(path.join(
  process.argv[2], '@oai/artifact-tool/dist/artifact_tool.mjs')));
const contents = JSON.parse(await fs.readFile(path.join(here, 'table_data.json'), 'utf8'));
const workbook = Workbook.create();
const colors = ['#DAE9F6', '#DDEDE8', '#E9E4F4', '#F7EDD9', '#DBE8ED', '#F3E4E6'];

function font(range, options = {}) {
  Object.assign(range.format.font, { name: 'Microsoft YaHei', size: 10, color: '#183047', ...options });
}

function block(sheet, row, col, height, width) {
  return sheet.getRangeByIndexes(row, col, height, width);
}

function numericColumns(sheet, headers, row, height, offset = 0) {
  if (!height) return;
  for (const [i,label] of headers.entries()) {
    const col = block(sheet,row,i+offset,height,1);
    if (/^种子$|^车辆数$|^客数$|物理核|完成$|^胜$|^平$|^负$|共同可行/.test(label)) {
      col.setNumberFormat('0');
    } else if (/率$|品质$/.test(label)) {
      col.setNumberFormat('0.00%');
    } else if (/ s/.test(label)) {
      col.setNumberFormat('0.000');
    } else {
      col.setNumberFormat('#,##0.00');
    }
  }
}

for (const [index, tab] of contents.sheets.entries()) {
  const sheet = workbook.worksheets.add(tab.name);
  const grouped = !!tab.groups;
  const width = grouped ? 2 + tab.groups.length * tab.headers.length : tab.headers.length;
  const title = block(sheet, 0, 0, 1, Math.min(8,width));
  title.merge();
  title.values = [[tab.name]];
  title.format.fill = '#193650';
  title.format.rowHeight = 31;
  font(title,{size:15,bold:true,color:'#FFFFFF'});
  const note = block(sheet,1,0,1,Math.min(8,width));
  note.merge();
  note.values = [[`严格静态冷链 · 固定60秒 · 本轮已归并端点 ${contents.completed}/${contents.expected}。空白表示该面板缺少对照结果。`]];
  note.format.fill = '#EDF3F8';
  note.format.rowHeight = 31;
  note.format.wrapText = true;
  font(note);

  if (grouped) {
    for (const [i,label] of ['方法 / 模型','比较身份'].entries()) {
      const titleCol=block(sheet,3,i,2,1);
      titleCol.merge();
      titleCol.values=[[label]];
      titleCol.format.fill='#244967';
      titleCol.format.verticalAlignment='center';
      font(titleCol,{bold:true,color:'#FFFFFF'});
      block(sheet,3,i,tab.rows.length+2,1).format.columnWidth=i ? 20 : 27;
    }
    for (const [i,group] of tab.groups.entries()) {
      const left=2+i*tab.headers.length;
      const label=block(sheet,3,left,1,tab.headers.length);
      label.merge();
      label.values=[[group]];
      label.format.fill=colors[i % colors.length];
      label.format.horizontalAlignment='center';
      font(label,{bold:true});
      const sub=block(sheet,4,left,1,tab.headers.length);
      sub.values=[tab.headers];
      sub.format.fill=colors[i % colors.length];
      sub.format.wrapText=true;
      sub.format.columnWidth=17;
      font(sub,{bold:true});
      numericColumns(sheet,tab.headers,5,tab.rows.length,left);
    }
    const body=block(sheet,5,0,tab.rows.length,width);
    body.values=tab.rows;
    body.format.rowHeight=24;
    font(body);
    for(let j=1;j<tab.rows.length;j+=2) block(sheet,5+j,0,1,width).format.fill='#F3F6F8';
    const ours=block(sheet,5,0,1,width);
    ours.format.fill='#E4F1E9';
    font(ours,{bold:true});
    for(let i=0;i<tab.groups.length;i++) {
      const left=2+i*tab.headers.length;
      const scheduled=tab.rows.map((r,j)=>({i:j,u:r[left],fr:r[left+1],progress:r[left+tab.headers.length-1]}))
        .filter(r=>/^\d+\/\d+$/.test(r.progress));
      const complete=scheduled.length>0 && scheduled.every(r=>{
        const [finished,planned]=r.progress.split('/');
        return finished===planned;
      });
      const scored=scheduled.filter(r=>typeof r.u==='number');
      if(complete && scored.length && new Set(scheduled.map(r=>r.fr)).size===1) {
        const best=Math.max(...scored.map(r=>r.u));
        for(const r of scored.filter(r=>Math.abs(r.u-best)<0.005)) {
          const cell=block(sheet,5+r.i,left,1,1);
          cell.format.fill='#CAE7D8';
          font(cell,{bold:true,color:'#13543F'});
        }
      }
    }
    sheet.freezePanes.freezeRows(5);
  } else {
    const body=block(sheet,3,0,tab.rows.length+1,width);
    body.values=[tab.headers,...tab.rows];
    font(body);
    body.format.rowHeight=24;
    body.format.columnWidth=18;
    if(tab.rows.length) {
      const table=sheet.tables.add(body.address.split('!').at(-1),true,`Results${index+1}`);
      table.style='TableStyleMedium2';
    }
    const header=block(sheet,3,0,1,width);
    header.format.fill='#244967';
    header.format.rowHeight=32;
    header.format.wrapText=true;
    font(header,{bold:true,color:'#FFFFFF'});
    block(sheet,3,0,tab.rows.length+1,1).format.columnWidth=29;
    if(tab.name==='方法覆盖') block(sheet,3,4,tab.rows.length+1,1).format.columnWidth=44;
    if(tab.name==='逐次运行') block(sheet,3,4,tab.rows.length+1,1).format.columnWidth=26;
    numericColumns(sheet,tab.headers,4,tab.rows.length);
    sheet.freezePanes.freezeRows(4);
  }
}

const output=await SpreadsheetFile.exportXlsx(workbook);
await output.save(path.join(here,'MASKCO全数据集外部对比.xlsx'));
if(process.argv.includes('--preview')) {
  const preview=await workbook.render({sheetName:'主流方法性能对比',range:'A1:H14',scale:1,format:'png'});
  await fs.writeFile(path.join(here,'preview.png'),new Uint8Array(await preview.arrayBuffer()));
}

