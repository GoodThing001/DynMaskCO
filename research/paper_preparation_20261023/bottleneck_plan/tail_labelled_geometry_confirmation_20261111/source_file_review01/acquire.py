"""Capture public source artifacts for XTW and SVRPBench admission review."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import json
import time
import traceback

import requests

HERE = Path(__file__).resolve().parent
SOURCES = (
    ('xtw_generation.pdf', 'https://galgos.inf.puc-rio.br/cvrplib/uploads/files/vrptw_challenge/instances.pdf'),
    ('XTW-n101.vrp', 'https://galgos.inf.puc-rio.br/cvrplib/index.php/en/download/instance/736'),
    ('xtw_terms.html', 'https://galgos.inf.puc-rio.br/cvrplib/en/register/terms'),
    ('svrp_github_tree.json', 'https://api.github.com/repos/yehias21/svrpbench/git/trees/main?recursive=1'),
    ('svrp_upstream_tree.json', 'https://api.github.com/repos/ahmedheakl/vrp-benchmarks/git/trees/main?recursive=1'),
    ('svrp_hf_metadata.json', 'https://huggingface.co/api/datasets/MBZUAI/svrp-bench'),
    ('svrp_hf_tree.json', 'https://huggingface.co/api/datasets/MBZUAI/svrp-bench/tree/main?recursive=true&expand=false'),
    ('svrp_paper.pdf', 'https://papers.nips.cc/paper_files/paper/2025/file/ad0e5a0e026f1b0ff259140564d18680-Paper-Datasets_and_Benchmarks_Track.pdf'),
)


def capture(source):
    name, url = source
    began = time.perf_counter()
    row = dict(name=name, url=url, started_utc=datetime.now(timezone.utc).isoformat())
    try:
        with requests.get(url, timeout=(10, 45), stream=True) as response:
            row.update(http_status=response.status_code, resolved_url=response.url,
                       content_type=response.headers.get('Content-Type'))
            response.raise_for_status()
            path = HERE / 'originals' / name
            with path.open('xb') as target:
                length = 0
                for chunk in response.iter_content(131072):
                    length += len(chunk)
                    if length > 25_000_000:
                        raise ValueError('source exceeds this review transfer allowance')
                    target.write(chunk)
            row.update(status='CAPTURED', bytes=length)
    except Exception as error:
        row.update(status='NOT_CAPTURED', error_type=type(error).__name__,
                   error=str(error), traceback=traceback.format_exc())
    row['elapsed_s'] = time.perf_counter() - began
    return row


if __name__ == '__main__':
    (HERE / 'originals').mkdir(exist_ok=False)
    with ThreadPoolExecutor(max_workers=4) as executor:
        rows = list(executor.map(capture, SOURCES))
    (HERE / 'acquisition.json').write_text(
        json.dumps(dict(sources=rows, remote_experiment_connections=0,
                        experiment_starts=0), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for row in rows:
        print(json.dumps({k: row[k] for k in ('name', 'status', 'http_status', 'bytes', 'error')
                          if k in row}, ensure_ascii=False))
