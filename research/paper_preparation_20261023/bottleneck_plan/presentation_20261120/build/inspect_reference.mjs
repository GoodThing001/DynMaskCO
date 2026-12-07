import fs from 'node:fs/promises';
import {FileBlob, PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1116-1210-0_26.1116.1210.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
const base='D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/presentation_20261120/build';
for(const [name,tag,indices] of [['汇报模板.pptx','template',[0,1,2]],['1029_新数据集第一阶段汇报_v2.pptx','reference',[3,5,6,7,8,9]]]){
 const p=await PresentationFile.importPptx(await FileBlob.load('C:/Users/mmc/OneDrive/桌面/FAD_FMN/汇报/'+name));
 await fs.writeFile(base+'/'+tag+'.inspect.ndjson',(await p.inspect({kind:'slide,shape,textbox,layout',maxChars:100000})).ndjson);
 for(const i of indices){const blob=await p.export({slide:p.slides.getItem(i),format:'png',scale:1});await fs.writeFile(base+'/'+tag+'-'+(i+1)+'.png',new Uint8Array(await blob.arrayBuffer()));}
 console.log(tag,p.slides.items.length);
}
