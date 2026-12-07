const fs=require('fs');
const d=require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/docx');
const eq=JSON.parse(fs.readFileSync(__dirname+'/equations_probe.json','utf8'));
const picks=Object.keys(eq).filter(x=>x.includes('kappa(T)=')||x.includes('W_{ij}^{(h)}=')||x.includes('L_{\\mathrm{CE}}')||x.includes('begin{cases}')||x.includes('begin{aligned}'));
const children=[];
for(const latex of picks)children.push(new d.Paragraph({children:[d.ImportedXmlComponent.fromXmlString(eq[latex]).root[0]],spacing:{after:350}}));
const doc=new d.Document({sections:[{properties:{page:{size:{width:12240,height:15840},margin:{top:1440,bottom:1440,left:1440,right:1440}}},children}]});
d.Packer.toBuffer(doc).then(x=>fs.writeFileSync(__dirname+'/equations_probe.docx',x));
