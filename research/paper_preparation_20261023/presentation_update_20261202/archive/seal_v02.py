"""Archive and restore the published v02 presentation and its build inputs."""
import json
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile, ZIP_DEFLATED

import fitz

ARCHIVE = Path(__file__).resolve().parent
TASK = ARCHIVE.parent
PROJECT = TASK.parents[2]
RESEARCH = TASK.parent
VERSION = TASK / 'versions/v02'
NAME = 'MASKCO_静态冷链完整汇报_20261203_v02'
PACKAGE = ARCHIVE / 'MASKCO_v02_封存_20261203.zip'
RESTORE = TASK / 'build/v02_restore_check'

files = {}


def add(path):
    files[path.relative_to(PROJECT).as_posix()] = path


def add_tree(root, patterns):
    for path in root.rglob('*'):
        if path.is_file() and path.suffix.lower() in patterns:
            add(path)


add_tree(VERSION, {'.pptx', '.pdf', '.md', '.csv', '.json', '.png'})
add_tree(TASK / 'source', {'.pptx', '.json'})
add_tree(TASK / 'evidence', {'.md', '.csv', '.json', '.py', '.png', '.pdf'})
for name in ('build_appendix.mjs', 'finalize_deck.mjs', 'merge_deck.ps1', 'package_v02.py',
             'prepare_content.py', 'prepare_data.py', 'prepare_delivery.py', 'render_ppt.ps1', 'WORKPLAN.md'):
    add(TASK / name)
for name in ('supplementary_data.json', 'additional_content.json', 'appendix_meta.json',
             'chart_sources.json', 'finalization_v02.json'):
    add(TASK / 'build' / name)

guide = RESEARCH / 'project_guide_zh_20261202'
add_tree(guide / 'data/supplementary', {'.csv'})
for name in ('fixed_state_summary.csv', 'case_labels.csv'):
    add(guide / name)

mapping = json.loads((TASK / 'evidence/classic_source/source_map.json').read_text(encoding='utf-8'))
for names in mapping.values():
    for name in names:
        add(Path(name))

paper = RESEARCH / 'manuscript_cie_20261130'
for name in ('README.md', 'METHOD_FREEZE.md', 'reproducibility/EVIDENCE_MAP.md'):
    add(paper / name)

plan = RESEARCH / 'bottleneck_plan'
for name in ('supplementary_20261127/FINAL_REPORT.md', 'supplementary_20261127/p8_fixed_state.json',
             'final_paper_experiments/P5_standard_vrp_v2/EXPERIMENT_PROTOCOL_V2.md',
             'final_paper_experiments/P5_standard_vrp_v2/FINAL_REPORT_V2.md'):
    add(plan / name)
for name in ('RESULTS.md', 'summary.csv', 'source_contrasts.csv', 'pool_search.py', 'masked_repair.cpp',
             'block_split.py', 'split_order.cpp', 'calibration.py', 'calibrated.json'):
    add(plan / 'supplementary_20261127/factorial_confirm01' / name)

files['封存与回退_v02.md'] = ARCHIVE / '封存与回退_v02.md'
desktop_papers = Path('C:/Users/mmc/OneDrive/桌面/MASKCO_对比算法论文')
for name in ('AM_ICLR2019_arXiv1803.08475.pdf', 'CaDA_ICML2025_li25bi.pdf', 'MVMoE_ICML2024_zhou24c.pdf'):
    files[f'paper_pdfs/{name}'] = desktop_papers / name
for name in ('CaR_ICLR2026_official.pdf', 'RRNCO_ICLR2026_official.pdf'):
    files[f'paper_pdfs/{name}'] = TASK / 'evidence/papers_car_rrnco_ccf' / name

missing = [str(path) for path in files.values() if not path.is_file()]
if missing:
    raise FileNotFoundError('\n'.join(missing))
if RESTORE.exists():
    raise FileExistsError(RESTORE)

with ZipFile(PACKAGE, 'x', compression=ZIP_DEFLATED, compresslevel=6) as bundle:
    for name, path in sorted(files.items()):
        bundle.write(path, name)

with ZipFile(PACKAGE) as bundle:
    # Extraction checks every member against its archived CRC.
    bundle.extractall(RESTORE)

restored = RESTORE / VERSION.relative_to(PROJECT)
receipt = json.loads((TASK / 'build/finalization_v02.json').read_text(encoding='utf-8'))
with (restored / f'{NAME}.pptx').open('rb') as stream:
    assert sha256(stream.read()).hexdigest() == receipt['finalSha256'], 'PPTX differs from published v02'
with fitz.open(restored / f'{NAME}.pdf') as pdf:
    assert len(pdf) == 55 and all(page.get_text().strip() for page in pdf)
assert len(list((restored / 'pages').glob('*.PNG'))) == 55

working = TASK / 'working/v03'
working.mkdir(parents=True, exist_ok=False)
editor = working / 'MASKCO_静态冷链汇报_v03_编辑稿.pptx'
copyfile(restored / f'{NAME}.pptx', editor)
print(json.dumps({'package': str(PACKAGE), 'bytes': PACKAGE.stat().st_size,
                  'members': len(files), 'restored': str(restored), 'editable_copy': str(editor)}, ensure_ascii=False))
