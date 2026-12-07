import fs from 'node:fs/promises';
import {FileBlob,PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
const base='D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/presentation_20261120';
const input=process.argv[2] || base+'/output/MASKCO_静态冷链研究进展汇报_20261120.pptx';
const out=process.argv[3] || base+'/build/final_render';
const p=await PresentationFile.importPptx(await FileBlob.load(input));
await fs.mkdir(out,{recursive:true});
for(let i=0;i<p.slides.items.length;i++){
 const b=await p.export({slide:p.slides.getItem(i),format:'png',scale:1});
 await fs.writeFile(out+'/slide-'+String(i+1).padStart(2,'0')+'.png',new Uint8Array(await b.arrayBuffer()));
}
console.log(JSON.stringify({slides:p.slides.items.length,out}));
