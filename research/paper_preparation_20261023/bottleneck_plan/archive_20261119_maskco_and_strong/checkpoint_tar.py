from pathlib import Path
import hashlib
import json
import tarfile

def archive_verified(target, sources, identities):
    target=Path(target)
    target.parent.mkdir(exist_ok=True,parents=True)
    if not target.exists():
        with tarfile.open(target,"x:") as out:
            for label,directory in sources.items():
                for name in identities[label]:
                    out.add(Path(directory)/name,arcname=f"{label}/{name}",recursive=False)
    checks={}
    with tarfile.open(target,"r:") as archive:
        expected={f"{label}/{name}" for label,files in identities.items() for name in files}
        if set(archive.getnames())!=expected or len(archive.getnames())!=len(expected):
            raise ValueError("Incomplete checkpoint archive")
        for member in archive.getmembers():
            label,name=member.name.split("/")
            with archive.extractfile(member) as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest() if hasattr(hashlib,"file_digest") else digest_stream(stream)
            if digest!=identities[label][name]:
                raise ValueError(f"Checkpoint archive mismatch: {member.name}")
            checks[member.name]=dict(bytes=member.size,sha256=digest)
    return dict(archive=str(target),bytes=target.stat().st_size,originals=sources,verified_members=checks)

def digest_stream(stream):
    digest=hashlib.sha256()
    for chunk in iter(lambda:stream.read(1<<20),b""):
        digest.update(chunk)
    return digest.hexdigest()
