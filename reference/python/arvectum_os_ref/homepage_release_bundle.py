"""Build a private, source-only paired review bundle; never install or authorize."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path
from .homepage_release_handoff import prepare_handoff

MAX_BYTES = 1024 * 1024
ROLES = ("previous/renderer.py", "previous/reader.py", "candidate/renderer.py", "candidate/reader.py")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError('not a bounded regular file')
        data = f.read(MAX_BYTES + 1)
        after = os.fstat(f.fileno())
        if len(data) != before.st_size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError('source changed during read')
        return data


def prepare_source_bundle(review_bytes: bytes, sources: dict[str, bytes]) -> dict[str, bytes]:
    if type(review_bytes) is not bytes or not 0 < len(review_bytes) <= MAX_BYTES:
        raise ValueError('invalid review bytes')
    def unique(items):
        d = {}
        for k,v in items:
            if k in d: raise ValueError('duplicate review key')
            d[k]=v
        return d
    review = json.loads(review_bytes, object_pairs_hook=unique)
    handoff = prepare_handoff(review)  # fixed roles, digest consistency, no authority
    if type(sources) is not dict or set(sources) != set(ROLES):
        raise ValueError('wrong source bundle members')
    files = {}
    for name in ROLES:
        data = sources[name]
        role, component = name.split('/')
        expected = review[role][component.removesuffix('.py')+'_sha256']
        if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES or sha(data) != expected:
            raise ValueError('candidate/rollback source does not match review')
        compile(data, name, 'exec', dont_inherit=True)  # compile only, never execute
        files[name]=data
    files['PAIR-REVIEW.json']=review_bytes
    manifest={'schema':'awm.homepage.paired-source-bundle/1','mode':'OFFLINE_REVIEW_ONLY','activation':False,
              'review_sha256':handoff['review_sha256'],'files':{k:sha(v) for k,v in sorted(files.items())}}
    files['BUNDLE-MANIFEST.json']=(json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
    return files


def write_new_review_bundle(output: Path, review_bytes: bytes, sources: dict[str, bytes]) -> str:
    files=prepare_source_bundle(review_bytes,sources)  # fail before any write
    output=Path(output)
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise FileExistsError('review destination must be a new directory under an existing parent')
    output.mkdir(mode=0o700)
    for role in ('previous','candidate'):(output/role).mkdir(mode=0o700)
    for key,data in sorted(files.items()):
        path=output/key
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:
            if f.write(data)!=len(data):raise OSError('short write')
            f.flush();os.fsync(f.fileno())
        if sha(_read(path))!=sha(data):raise OSError('bundle write readback mismatch')
    return sha(files['BUNDLE-MANIFEST.json'])


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review',required=True);p.add_argument('--output',required=True)
    for role in ROLES:p.add_argument('--'+role.replace('/','-').removesuffix('.py'),required=True)
    a=p.parse_args()
    try:
        sources={role:_read(Path(getattr(a,role.replace('/','_').removesuffix('.py')))) for role in ROLES}
        digest=write_new_review_bundle(Path(a.output),_read(Path(a.review)),sources)
    except (ValueError,SyntaxError,OSError):
        p.exit(2,'bundle rejected or incomplete; no runtime activation attempted\n')
    print(json.dumps({'mode':'OFFLINE_REVIEW_ONLY','bundle_manifest_sha256':digest,'activation':False},sort_keys=True))

if __name__=='__main__':main()
