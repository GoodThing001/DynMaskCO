import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const api = path.join(process.argv[2], '@oai/artifact-tool/dist/artifact_tool.mjs');
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(api));
const tabs = JSON.parse(await fs.readFile(path.join(here, 'workbook_data.json'), 'utf8'));
const workbook = Workbook.create();

function columnName(index) {
  let name = '';
  for (let number = index + 1; number > 0; number = Math.floor((number - 1) / 26)) {
    name = String.fromCharCode(65 + ((number - 1) % 26)) + name;
  }
  return name;
}

for (const [i, tab] of tabs.entries()) {
  const sheet = workbook.worksheets.add(tab.name);
  const header = tab.rows[0];
  const height = tab.rows.length + 3;
  const wide = columnName(header.length - 1);
  const titleWidth = columnName(Math.min(header.length, 7) - 1);
  const title = sheet.getRange(`A1:${titleWidth}1`);
  title.merge();
  title.values = [[tab.name]];
  title.format.fill = '#16334D';
  title.format.font.name = 'Microsoft YaHei';
  title.format.font.color = '#FFFFFF';
  title.format.font.bold = true;
  title.format.font.size = 16;
  title.format.rowHeight = 31;

  const subtitle = sheet.getRange(`A2:${titleWidth}2`);
  subtitle.merge();
  subtitle.values = [[tab.description]];
  subtitle.format.fill = '#E8F1F7';
  subtitle.format.font.color = '#234D6D';
  subtitle.format.font.name = 'Microsoft YaHei';
  subtitle.format.rowHeight = 34;
  subtitle.format.wrapText = true;

  const body = sheet.getRange(`A4:${wide}${height}`);
  body.values = tab.rows;
  body.format.font.name = 'Microsoft YaHei';
  body.format.font.size = 10;
  body.format.rowHeight = tab.widths && i > 0 ? 30 : 21;
  const table = sheet.tables.add(`A4:${wide}${height}`, true, `Metrics${i + 1}`);
  table.style = 'TableStyleMedium2';
  const tableHeader = sheet.getRange(`A4:${wide}4`);
  tableHeader.format.rowHeight = 33;
  tableHeader.format.wrapText = true;
  sheet.freezePanes.freezeRows(4);

  for (const [col, label] of header.entries()) {
    const c = columnName(col);
    const cells = sheet.getRange(`${c}5:${c}${height}`);
    let defaultWidth = 17;
    if (/面板|情景|对手|方法/.test(label)) defaultWidth = 26;
    if (/^(客数|类别|可行|例数)$/.test(label)) defaultWidth = 10;
    sheet.getRange(`${c}4:${c}${height}`).format.columnWidth = tab.widths?.[col] ?? defaultWidth;
    if (tab.widths && i > 0) cells.format.wrapText = true;
    if (tab.rows.slice(1).some(row => typeof row[col] === 'number')) {
      if (/例数|样本数|次数|实例数|合法次数|运行数|预算|^V2[胜负]$|^平$|^共同可行例$/.test(label)
          && !/率|均|严格改进|候选次数/.test(label)) {
        cells.setNumberFormat('#,##0');
      } else if (/ s$|秒$|时间/.test(label)) {
        cells.setNumberFormat('0.000');
      } else {
        cells.setNumberFormat('#,##0.00');
      }
    }
  }
}

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(path.join(here, '外部算法指标总表.xlsx'));
if (process.argv.includes('--preview')) {
  const preview = await workbook.render({ sheetName: '总览', range: 'A1:G10', scale: 1.1, format: 'png' });
  await fs.writeFile(path.join(here, 'preview.png'), new Uint8Array(await preview.arrayBuffer()));
}
