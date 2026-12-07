import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';
const directory='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run06_routefinder_cada/workbook';
const input='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v4.xlsx';
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(input));
const preview=await wb.render({sheetName:'模型性能对比',range:'A1:H18',scale:1,format:'png'});
await fs.writeFile(directory+'/source_preview.png',new Uint8Array(await preview.arrayBuffer()));
console.log((await wb.inspect({kind:'workbook,sheet,table',maxChars:2400,tableMaxRows:2,tableMaxCols:3})).ndjson);
console.log(JSON.stringify(wb.worksheets.getItem('模型性能对比').getRange('A1:AA18').values.filter(r=>['RouteFinder','CaDA'].includes(r[0]))));
