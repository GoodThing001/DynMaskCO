const fs=require('fs'),path=require('path');
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies';
const d=require(runtime+'/node/node_modules/docx');
const sharp=require(runtime+'/node/node_modules/sharp');
const {Document,Packer,Paragraph,TextRun,HeadingLevel,AlignmentType,Table,TableRow,TableCell,WidthType,TableLayoutType,VerticalAlign,BorderStyle,Header,Footer,PageNumber,TableOfContents,PageBreak,ExternalHyperlink,ImageRun,ImportedXmlComponent,LevelFormat}=d;
const BASE=__dirname,manifest=JSON.parse(fs.readFileSync(BASE+'/document_manifest.json','utf8')),equations=JSON.parse(fs.readFileSync(BASE+'/equations.json','utf8'));
const WIDTH=9360;
const font={ascii:'Times New Roman',hAnsi:'Times New Roman',eastAsia:'宋体',cs:'Times New Roman'};
const headingFont={ascii:'Times New Roman',hAnsi:'Times New Roman',eastAsia:'黑体',cs:'Times New Roman'};
function run(s,props={}){return new TextRun({text:s,font,size:22,color:'111111',...props})}
function nativeMath(s){
  if(!equations[s.trim()])throw Error('Missing equation '+s);
  return ImportedXmlComponent.fromXmlString(equations[s.trim()]).root[0];
}
function inline(s,props={}){
  let out=[],last=0;
  const re=/\\\((.*?)\\\)|\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(((?:[^()]|\([^()]*\))+)\)|\*([^*\n]+)\*/g;
  let m;
  while((m=re.exec(s))){
    if(m.index>last)out.push(run(s.slice(last,m.index),props));
    if(m[1]!==undefined)out.push(nativeMath(m[1]));
    else if(m[2])out.push(...inline(m[2],{...props,bold:true}));
    else if(m[3])out.push(run(m[3],{...props,font:{...font,ascii:'Consolas',hAnsi:'Consolas'},size:Math.min(props.size||22,20)}));
    else if(m[4]){
      let link=m[5];
      if(/^[A-Z]:[\\/]/i.test(link))link='file:///'+link.replace(/\\/g,'/').replace(/:(\d+)$/,'');
      out.push(new ExternalHyperlink({link,children:[run(m[4],{...props,color:'294B6D',underline:{type:'single'}})]}));
    }else out.push(run(m[6],{...props,italics:true}));
    last=re.lastIndex;
  }
  if(last<s.length)out.push(run(s.slice(last),props));
  return out;
}
function cells(line){
  const s=line.trim().replace(/^\|/,'').replace(/\|$/,'');
  let a=[],cur='',math=false,code=false;
  for(let i=0;i<s.length;i++){
    if(s.slice(i,i+2)==='\\(')math=true;
    if(s.slice(i,i+2)==='\\)')math=false;
    if(s[i]==='`')code=!code;
    if(s[i]==='|'&&!math&&!code){a.push(cur.trim());cur=''}else cur+=s[i];
  }
  a.push(cur.trim());return a;
}
function table(lines){
  const rows=lines.filter(x=>!/^\|?\s*:?-{2,}/.test(x)).map(cells),n=rows[0].length;
  for(const r of rows)if(r.length!==n)throw Error('Table column mismatch '+JSON.stringify(r));
  let fractions;
  if(n===2)fractions=[.28,.72];
  else if(n===3)fractions=[.22,.35,.43];
  else if(n===4)fractions=[.19,.34,.28,.19];
  else if(n===5)fractions=[.24,.19,.19,.19,.19];
  else fractions=Array(n).fill(1/n);
  // Field tables reserve more room for meaning; numeric result tables stay compact.
  if(/字段|计数字段|参数名/.test(rows[0][0]))fractions=n===3?[.29,.46,.25]:fractions;
  if(n===4&&rows[0].slice(1).some(x=>/丹麦|XTW|GH/.test(x)))fractions=[.28,.24,.24,.24];
  if(n===5&&/方法/.test(rows[0][0]))fractions=[.24,.19,.19,.19,.19];
  if(n===5&&/符号/.test(rows[0][0]))fractions=[.17,.23,.34,.10,.16];
  if(n===5&&rows[0][3].includes('95%'))fractions=[.16,.23,.15,.31,.15];
  if(n===4&&rows[0][2].includes('95%'))fractions=[.24,.18,.36,.22];
  if(n===6&&/方法/.test(rows[0][0])&&rows[0][1]==='批次')fractions=[.20,.10,.175,.175,.175,.175];
  const widths=fractions.map(x=>Math.round(WIDTH*x));widths[n-1]=WIDTH-widths.slice(0,-1).reduce((a,b)=>a+b,0);
  const b={style:BorderStyle.SINGLE,size:4,color:'D9D9D9'};
  return new Table({width:{size:WIDTH,type:WidthType.DXA},columnWidths:widths,layout:TableLayoutType.FIXED,borders:{top:b,bottom:b,left:b,right:b,insideHorizontal:b,insideVertical:b},rows:rows.map((r,ri)=>new TableRow({tableHeader:ri===0,cantSplit:true,children:r.map((c,ci)=>new TableCell({width:{size:widths[ci],type:WidthType.DXA},verticalAlign:VerticalAlign.CENTER,margins:{top:75,bottom:75,left:95,right:95},shading:ri===0?{fill:'EDF0F3'}:undefined,children:c.split(/<br\s*\/?>/i).map(part=>new Paragraph({children:inline(part,{size:20,bold:ri===0}),spacing:{after:25,line:258},keepNext:false}))}))}))});
}
async function content(md,kind,source){
  const lines=md.split(/\r?\n/),out=[];
  let i=lines.findIndex((line,index)=>index>0&&(kind==='manual'?/^# /.test(line):/^## /.test(line))),eqNumber=0,seenHeading=false;
  if(i<0)throw Error('No content headings');
  while(i<lines.length){
    let s=lines[i].trim();if(!s){i++;continue}
    if(s==='\\['){let a=[];i++;while(i<lines.length&&lines[i].trim()!=='\\]')a.push(lines[i++]);i++;
      out.push(new Paragraph({children:[nativeMath(a.join('\n').trim())],alignment:AlignmentType.CENTER,spacing:{before:100,after:140},keepLines:true}));eqNumber++;continue;
    }
    if(s.startsWith('![')){
      const m=s.match(/^!\[(.*?)\]\((.*?)\)$/);if(!m)throw Error(s);
      const imgPath=path.isAbsolute(m[2])?m[2]:path.resolve(path.dirname(source),m[2]);
      const meta=await sharp(imgPath).metadata();const width=624,height=Math.round(width*meta.height/meta.width);
      out.push(new Paragraph({children:[new ImageRun({type:'png',data:fs.readFileSync(imgPath),transformation:{width,height},altText:{title:m[1],description:m[1],name:path.basename(imgPath)}})],alignment:AlignmentType.CENTER,keepNext:true,spacing:{before:100,after:50}}));
      out.push(new Paragraph({children:inline(m[1],{size:20,color:'444444'}),alignment:AlignmentType.CENTER,spacing:{after:150}}));i++;continue;
    }
    if(s.startsWith('|')){let a=[];while(i<lines.length&&lines[i].trim().startsWith('|'))a.push(lines[i++]);out.push(table(a));out.push(new Paragraph({spacing:{after:60},children:[]}));continue}
    const h=s.match(/^(#{1,4})\s+(.+)/);
    if(h){let level=h[1].length;
      if(kind==='script')level=Math.max(1,level-1);
      const top=level===1;out.push(new Paragraph({heading:[null,HeadingLevel.HEADING_1,HeadingLevel.HEADING_2,HeadingLevel.HEADING_3,HeadingLevel.HEADING_4][level],children:inline(h[2],{font:headingFont,size:[0,32,27,24,23][level],bold:true,color:'000000'}),pageBreakBefore:top,keepNext:true}));seenHeading=true;i++;continue;
    }
    if(s.startsWith('```')){i++;let a=[];while(i<lines.length&&!lines[i].trim().startsWith('```'))a.push(lines[i++]);i++;out.push(new Paragraph({children:[run(a.join('\n'),{font:{...font,ascii:'Consolas',hAnsi:'Consolas'},size:20})],spacing:{after:140}}));continue}
    const bullet=s.match(/^[-*]\s+(.*)/),number=s.match(/^\d+\.\s+(.*)/);
    if(bullet||number){out.push(new Paragraph({children:inline((bullet||number)[1]),numbering:{reference:bullet?'bullets':'numbers',level:0},spacing:{after:110,line:290}}));i++;continue}
    let text=s;i++;
    while(i<lines.length&&lines[i].trim()&&!/^(#{1,4}\s|\||!\[|\\\[|```|[-*] |\d+\. )/.test(lines[i].trim())){text+=' '+lines[i].trim();i++}
    const note=text.startsWith('**指图提示')||text.startsWith('**建议时长');
    out.push(new Paragraph({children:inline(text,note?{size:21,color:'4D4D4D'}:{}),spacing:{after:130,line:300},keepLines:note,keepNext:note,widowControl:true}));
  }
  return out;
}
async function build(kind){
  const file=manifest[kind],md=fs.readFileSync(file.md,'utf8');
  let title=kind==='manual'?'MASKCO 静态冷链多车配送优化':'MASKCO 静态冷链模型汇报';
  let subtitle=kind==='manual'?'完整模型与项目阅读手册':'20 页 PPT 逐页讲稿';
  const front=[new Paragraph({style:'Title',children:[run(title,{font:headingFont,size:40,bold:true})],spacing:{before:900,after:280}}),new Paragraph({children:[run(subtitle,{font:headingFont,size:29})],spacing:{after:500}}),new Paragraph({children:[run('2026 年 11 月 21 日',{size:23,color:'555555'})],spacing:{after:500}})];
  const lead=kind==='manual'?'业务模型 · MASKCO 网络 · 经济重构与分车 · 数据与对照 · 实验解读 · 符号与字段':'建议讲述时长 29 分 20 秒，不含问答。每页包含讲述正文、过渡语及必要的指图提示。';
  front.push(new Paragraph({children:[run(lead,{size:24})],spacing:{line:340,after:250}}));
  if(kind==='manual')front.push(new Paragraph({children:[run('主模型 ORDER_SPLIT；单独说明 FLEET_PRICE 开发扩展。全部公式、参数与结果对应本项目已保存的实现和实验记录。',{size:22})],spacing:{line:310}}));
  front.push(new Paragraph({children:[new PageBreak()]}));
  front.push(new Paragraph({children:[run('目录',{font:headingFont,size:32,bold:true})],spacing:{after:200}}));
  front.push(new TableOfContents('目录',{hyperlink:true,headingStyleRange:kind==='manual'?'1-2':'1-1'}));
  const body=await content(md,kind,file.md);
  const styles={default:{document:{run:{font,size:22,color:'111111'},paragraph:{spacing:{after:130,line:300},widowControl:true}}},paragraphStyles:[
    {id:'Title',name:'Title',basedOn:'Normal',next:'Normal',run:{font:headingFont,size:40,bold:true,color:'000000'},paragraph:{spacing:{after:280}}},
    ...[1,2,3,4].map((n)=>({id:'Heading'+n,name:'Heading '+n,basedOn:'Normal',next:'Normal',quickFormat:true,run:{font:headingFont,bold:true,size:[0,32,27,24,23][n],color:'000000'},paragraph:{outlineLevel:n-1,keepNext:true,spacing:{before:n===1?0:220,after:130}}})),
    {id:'TOC1',name:'toc 1',basedOn:'Normal',run:{font,size:22},paragraph:{spacing:{after:85,line:280}}},
    {id:'TOC2',name:'toc 2',basedOn:'Normal',run:{font,size:21},paragraph:{spacing:{after:45,line:260},indent:{left:200}}}
  ]};
  const doc=new Document({creator:'MASKCO 项目',title:title+' '+subtitle,description:subtitle,styles,features:{updateFields:true},numbering:{config:[{reference:'bullets',levels:[{level:0,format:LevelFormat.BULLET,text:'•',alignment:AlignmentType.LEFT,style:{paragraph:{indent:{left:350,hanging:200}}}}]},{reference:'numbers',levels:[{level:0,format:LevelFormat.DECIMAL,text:'%1.',alignment:AlignmentType.LEFT,style:{paragraph:{indent:{left:350,hanging:250}}}}]}]},sections:[{properties:{page:{size:{width:12240,height:15840},margin:{top:1200,bottom:1200,left:1440,right:1440,header:600,footer:600}}},headers:{default:new Header({children:[new Paragraph({children:[run(kind==='manual'?'MASKCO 完整模型与项目手册':'MASKCO 20 页 PPT 逐页汇报稿',{size:18,color:'666666'})],spacing:{after:50}})]})},footers:{default:new Footer({children:[new Paragraph({alignment:AlignmentType.CENTER,children:[run('第 ',{size:18,color:'666666'}),new TextRun({children:[PageNumber.CURRENT],size:18,font}),run(' 页',{size:18,color:'666666'})]})]})},children:[...front,...body]}]});
  fs.writeFileSync(file.docx,await Packer.toBuffer(doc));console.log(kind+' '+file.docx);
}
(async()=>{for(const k of (process.argv.length>2?process.argv.slice(2):['manual','script']))await build(k)})().catch(e=>{console.error(e);process.exit(1)});
