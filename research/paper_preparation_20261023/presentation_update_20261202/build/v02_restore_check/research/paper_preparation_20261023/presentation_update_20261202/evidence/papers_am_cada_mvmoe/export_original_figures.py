"""Export source-paper figures at 432 dpi, retaining the original artwork."""
from pathlib import Path
import json
import sys

sys.path.append(r"D:\AA_Py\A_Anaconda\Lib\site-packages")
import fitz

OUT = Path(__file__).resolve().parent
SOURCE = Path(r"C:\Users\mmc\OneDrive\桌面\MASKCO_对比算法论文")
FIGURES = [
    ("AM", "AM_ICLR2019_arXiv1803.08475.pdf", 3, "1", (306, 275, 505, 347), "AM_fig1_encoder_original.png"),
    ("AM", "AM_ICLR2019_arXiv1803.08475.pdf", 4, "2", (106, 81, 505, 176), "AM_fig2_decoder_original.png"),
    ("CaDA", "CaDA_ICML2025_li25bi.pdf", 4, "2", (54, 64, 543, 267), "CaDA_fig2_pipeline_original.png"),
    ("MVMoE", "MVMoE_ICML2024_zhou24c.pdf", 4, "2", (65, 65, 533, 201), "MVMoE_fig2_model_original.png"),
    ("MVMoE", "MVMoE_ICML2024_zhou24c.pdf", 5, "4", (316, 68, 532, 179), "MVMoE_fig4_hierarchical_gating_original.png"),
]

records = []
for method, filename, page, number, box, target in FIGURES:
    with fitz.open(SOURCE / filename) as document:
        pixmap = document[page - 1].get_pixmap(matrix=fitz.Matrix(6, 6), clip=fitz.Rect(box), alpha=False)
        pixmap.set_dpi(432, 432)
        pixmap.save(OUT / target)
    records.append({"method": method, "local_pdf": str(SOURCE / filename), "pdf_page_1based": page,
                    "paper_figure_number": number, "crop_box_pdf_points": box, "dpi": 432,
                    "width_px": pixmap.width, "height_px": pixmap.height,
                    "path": str(OUT / target), "content": "Original figure artwork; caption recorded separately."})

(OUT / "figure_sources.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(records, ensure_ascii=False, indent=2))
