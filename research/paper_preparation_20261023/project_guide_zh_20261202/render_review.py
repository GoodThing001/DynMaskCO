"""导出 Word 生成的 PDF 页面，供版面检查。"""
from pathlib import Path
import sys,json
sys.path.append(r'D:\AA_Py\A_Anaconda\Lib\site-packages')
import fitz
from PIL import Image,ImageDraw

here=Path(__file__).resolve().parent
out=here/'review';out.mkdir(exist_ok=True)
pdf=fitz.open(here/'MASKCO_项目完整说明_20261202.pdf')
info=[]
for i,page in enumerate(pdf):
    pix=page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False)
    pix.save(out/f'page-{i+1:02d}.png')
    text=page.get_text()
    blocks=page.get_text('blocks')
    info.append({'page':i+1,'characters':len(text),'first_lines':text.splitlines()[1:4],
                 'body_bottom':max((b[3] for b in blocks if b[1]>60 and b[3]<735),default=0)})
for start in range(0,len(pdf),6):
    contact=Image.new('RGB',(1530,1980),'#d9d9d9')
    for k in range(6):
        if start+k>=len(pdf):break
        im=Image.open(out/f'page-{start+k+1:02d}.png');im.thumbnail((510,660))
        contact.paste(im,((k%3)*510,(k//3)*990))
        ImageDraw.Draw(contact).text(((k%3)*510+10,(k//3)*990+665),str(start+k+1),fill='black')
    contact.save(out/f'contact-{start//6+1}.png')
(out/'pages.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(info,ensure_ascii=False))
