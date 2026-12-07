from pathlib import Path
import sys
from lxml import etree
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'model_documentation_20261120'/'build'/'vendor'))
from latex2mathml.converter import convert
XSL=etree.XSLT(etree.parse('C:/Program Files/Microsoft Office/root/Office16/MML2OMML.XSL'))
M='http://schemas.openxmlformats.org/officeDocument/2006/math'
def to_omml(latex,display=False):
    normalized=(latex.replace(r'\begin{aligned}',r'\begin{array}{rl}').replace(r'\end{aligned}',r'\end{array}')
      .replace(r'\begin{cases}',r'\left\{\begin{array}{ll}').replace(r'\end{cases}',r'\end{array}\right.'))
    normalized=normalized.replace(r'\arg',r'\operatorname{arg}')
    root=XSL(etree.fromstring(convert(normalized,display='block' if display else 'inline').encode())).getroot()
    for node in list(root.xpath('.//m:acc[m:accPr/m:chr[@m:val="―"]]',namespaces={'m':M})):
        bar=etree.Element('{'+M+'}bar')
        props=etree.SubElement(bar,'{'+M+'}barPr')
        etree.SubElement(props,'{'+M+'}pos').set('{'+M+'}val','top')
        bar.append(node.find('{'+M+'}e'))
        node.getparent().replace(node,bar)
    for node in list(root.xpath('.//m:limLow[m:lim/m:r/m:t="―"]',namespaces={'m':M})):
        bar=etree.Element('{'+M+'}bar')
        props=etree.SubElement(bar,'{'+M+'}barPr')
        etree.SubElement(props,'{'+M+'}pos').set('{'+M+'}val','bot')
        bar.append(node.find('{'+M+'}e'))
        node.getparent().replace(node,bar)
    # Standalone n-ary operators keep the following source terms as siblings.
    # A zero-width math run prevents Word from showing an empty argument box.
    for node in root.xpath('.//m:nary/m:e[not(*)]',namespaces={'m':M}):
        rr=etree.SubElement(node,'{'+M+'}r');tt=etree.SubElement(rr,'{'+M+'}t');tt.text='\u200b'
    for node in list(root.xpath('.//m:r[m:t="{"]',namespaces={'m':M})):
        nxt=node.getnext()
        if nxt is not None and nxt.tag=='{'+M+'}m':
            parent=node.getparent();idx=parent.index(node)
            delim=etree.Element('{'+M+'}d');pr=etree.SubElement(delim,'{'+M+'}dPr')
            for name,value in [('begChr','{'),('endChr',''),('grow','1')]:
                etree.SubElement(pr,'{'+M+'}'+name).set('{'+M+'}val',value)
            arg=etree.SubElement(delim,'{'+M+'}e');arg.append(nxt)
            parent.remove(node);parent.insert(idx,delim)
    return etree.tostring(root,encoding='unicode')
