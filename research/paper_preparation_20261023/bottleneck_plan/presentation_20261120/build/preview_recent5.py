from pathlib import Path
b=Path(__file__).resolve().parent
s=(b/'build_academic_deck.mjs').read_text(encoding='utf-8').split('// Model report cover.')[0]
s=s.replace("const FONT='Microsoft YaHei', NUM='Arial';","const FONT='华文楷体', NUM='Times New Roman';")
s+='''
import {drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank} from './recent5_visuals.mjs';
await fs.mkdir(DIR+'/build/recent5_preview',{recursive:true});
for(const [i,fn] of [drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank].entries()){
 const sl=add(['近期五法配对结果','几何区间','计算预算口径','十八法分批汇总'][i]);fn(sl,ctx);
 const blob=await P.export({slide:sl,format:'png',scale:1});
 await fs.writeFile(DIR+'/build/recent5_preview/'+(i+1)+'.png',new Uint8Array(await blob.arrayBuffer()));
}
'''
(b/'preview_recent5.mjs').write_text(s,encoding='utf-8')
