from pathlib import Path
import json,zipfile,re,sys
from lxml import etree
import pypdfium2 as pdfium
from PIL import Image,ImageDraw,ImageFont
from pypdf import PdfReader

BASE=Path(__file__).resolve().parent
manifest=json.loads((BASE/'document_manifest.json').read_text(encoding='utf-8'))
report=json.loads((BASE/'layout_report.json').read_text(encoding='utf-8')) if (BASE/'layout_report.json').exists() else {}
for kind,entry in manifest.items():
    if len(sys.argv)>1 and kind not in sys.argv[1:]:continue
    docx=Path(entry['docx']);pdf=docx.with_suffix('.pdf')
    render=BASE/(kind+'_render');render.mkdir(exist_ok=True)
    z=zipfile.ZipFile(docx);xml=etree.fromstring(z.read('word/document.xml'))
    ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','m':'http://schemas.openxmlformats.org/officeDocument/2006/math'}
    text=''.join(xml.xpath('//w:t/text()',namespaces=ns))
    unexpected=xml.xpath('//*[local-name()="undefined"]')
    formulas=len(xml.xpath('//m:oMath',namespaces=ns))
    doc=pdfium.PdfDocument(str(pdf));reader=PdfReader(str(pdf))
    texts=[];bounds=[]
    for i,page in enumerate(doc):
        page.render(scale=1.5).to_pil().save(render/f'page-{i+1:03d}.png')
        tp=page.get_textpage();n=tp.count_chars();bbox=[]
        for j in range(n):
            try:
                ch=tp.get_text_range(j,1)
                if ch.strip():bbox.append(tp.get_charbox(j))
            except Exception: pass
        outside=[b for b in bbox if b[0]<36 or b[2]>576 or b[1]<28 or b[3]>764]
        page_text=reader.pages[i].extract_text() or ''
        texts.append({'page':i+1,'text':page_text})
        bounds.append({'page':i+1,'characters':len(page_text),'outside_safe_page':len(outside),'min_x':min(b[0] for b in bbox) if bbox else None,'max_x':max(b[2] for b in bbox) if bbox else None})
    (render/'page_text.json').write_text(json.dumps(texts,ensure_ascii=False,indent=2),encoding='utf-8')
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',20)
    for start in range(0,len(doc),6):
        canvas=Image.new('RGB',(1200,1660),'#d8d8d8');draw=ImageDraw.Draw(canvas)
        for offset in range(min(6,len(doc)-start)):
            im=Image.open(render/f'page-{start+offset+1:03d}.png');im.thumbnail((384,780))
            x=(offset%3)*400+(400-im.width)//2;y=(offset//3)*830+38
            canvas.paste(im,(x,y));draw.text((x,y-26),f'{kind} · {start+offset+1}',font=font,fill='black')
        canvas.save(render/f'contact-{start+1:03d}-{min(start+6,len(doc)):03d}.jpg',quality=90)
    report[kind]={'pages':len(doc),'native_equations':formulas,'undefined_xml_elements':len(unexpected),'raw_math_delimiters':bool(re.search(r'\\\[|\\\(|\\frac|\\sum',text)),'tables':len(xml.xpath('//w:tbl',namespaces=ns)),'drawings':len(xml.xpath('//w:drawing',namespaces=ns)),'bounds':bounds}
(BASE/'layout_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:{x:v[x] for x in v if x!='bounds'} for k,v in report.items()},ensure_ascii=False,indent=2))
print('Outside safe page:',{k:[b for b in v['bounds'] if b['outside_safe_page']] for k,v in report.items()})
