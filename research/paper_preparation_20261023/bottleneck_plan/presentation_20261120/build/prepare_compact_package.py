from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

b=Path(__file__).resolve().parent
src=b/'candidate_compact_final.pptx'
dst=b/'candidate_compact_final_metadata.pptx'
ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
visible=[]
with ZipFile(src) as zin, ZipFile(dst,'w') as zout:
    for entry in zin.infolist():
        data=zin.read(entry.filename)
        if entry.filename=='docProps/core.xml':
            root=ET.fromstring(data)
            for e in list(root):
                local=e.tag.rsplit('}',1)[-1]
                if local in ('creator','lastModifiedBy'):
                    root.remove(e)
                elif local=='title':
                    e.text='基于MASKCO掩码重构与经济分车的静态冷链多车配送优化'
            data=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        if entry.filename.startswith('ppt/slides/slide') and entry.filename.endswith('.xml'):
            visible.append(''.join(ET.fromstring(data).itertext()))
        zout.writestr(entry,data)
bad=[x for x in ['当前瓶颈','后续计划','FLEET_PRICE','新预留的32'] if any(x in t for t in visible)]
if bad:
    raise ValueError('Out-of-scope slide content: '+str(bad))
dst.replace(src)
print('Prepared 20-slide presentation metadata; scope text passed')
