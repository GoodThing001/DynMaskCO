"""Obtain the original measurement files and their instrument notes from Recherche Data Gouv."""
from pathlib import Path
import json
import requests

HERE=Path(__file__).resolve().parent
API="https://entrepot.recherche.data.gouv.fr/api"
FILES={600514:"air.csv",600515:"center.csv",600516:"outer.csv",600517:"air_readme.txt",
       600518:"center_readme.txt",600519:"outer_readme.txt",600520:"study_readme.txt"}


if __name__=="__main__":
    record=requests.get(API+"/datasets/:persistentId/versions/1.2",params={"persistentId":"doi:10.57745/OSN23F"},timeout=30)
    record.raise_for_status()
    version=record.json()["data"]
    dest=HERE/"source"
    dest.mkdir(exist_ok=True)
    metadata={}
    for f in version["files"]:
        fileid=f["dataFile"]["id"]
        if fileid not in FILES:
            continue
        target=dest/FILES[fileid]
        url=f"{API}/access/datafile/{fileid}?format=original"
        if not target.exists():
            r=requests.get(url,timeout=30)
            r.raise_for_status()
            target.write_bytes(r.content)
        metadata[target.name]=dict(id=fileid,source_name=f["label"],url=url)
    if set(metadata)!=set(FILES.values()):
        raise ValueError("Public record differs from the seven registered primary files")
    (dest/"record.json").write_text(json.dumps(dict(doi="10.57745/OSN23F",
        version=f"{version['versionNumber']}.{version['versionMinorNumber']}",
        license=version.get("license") or version.get("termsOfUse"),
        files=metadata),ensure_ascii=False,indent=2),encoding="utf-8")
