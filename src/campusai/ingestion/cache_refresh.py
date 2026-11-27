"""Retain a verified source/cache/index snapshot before a managed OCR upgrade."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import uuid

from .background.commit import atomic_text


def _sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            digest.update(block)
    return digest.hexdigest()


def backup_ocr_refresh(record, store, index, source):
    """Return a complete immutable backup; a failed check must prevent queuing.

    Backups live under the managed source's upload directory, so the existing
    full-document deletion removes them with the original PDF. No other source
    or global registry/index is copied or changed.
    """
    from ..web_documents import contained
    store=Path(store).resolve();doc=record.get('doc_id','')
    if not re.fullmatch('[0-9a-f]{64}',doc):raise ValueError('invalid refresh source identity')
    source=contained(store,Path(source))
    upload=contained(store,store/'uploads'/doc)
    if source.parent!=upload or source.suffix.lower()!='.pdf' or _sha(source)!=doc:
        raise ValueError('refresh source changed')
    body=contained(store,store/doc)
    if json.loads((body/'meta.json').read_text(encoding='utf8')).get('doc_id')!=doc:
        raise ValueError('refresh metadata identity changed')
    roots={'store':(store,body)}
    if index is not None:
        index=Path(index).resolve();target=contained(index,index/doc)
        if target.is_dir():roots['index']=(index,target)

    def files():
        found={}
        for kind,(owner,root) in roots.items():
            for path in sorted(root.rglob('*')):
                checked=contained(owner,path)
                if checked.is_file():
                    found[kind+'/'+str(checked.relative_to(root)).replace('\\','/')]=checked
        return found

    originals=files()
    row=json.dumps(record,ensure_ascii=False,sort_keys=True,allow_nan=False).encode('utf8')
    expected={name:_sha(path) for name,path in originals.items()}
    expected.update({'source.pdf':doc,'registry-entry.json':hashlib.sha256(row).hexdigest()})
    identity=hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    parent=contained(store,upload/'.processing-backups')
    target=contained(store,parent/identity)
    manifest={'schema_version':1,'source_sha256':doc,'snapshot_sha256':identity,'files_sha256':expected}

    def verify(destination):
        actual=json.loads(contained(store,destination/'manifest.json').read_text(encoding='utf8'))
        if actual!=manifest:raise ValueError('refresh backup manifest changed')
        for name,digest in expected.items():
            if _sha(contained(store,destination/name))!=digest:
                raise ValueError('refresh backup content changed')

    if target.exists():
        verify(target)
        return target/'manifest.json'
    parent.mkdir(parents=True,exist_ok=True)
    stage=contained(store,parent/('.pending-'+uuid.uuid4().hex))
    stage.mkdir()
    try:
        for name,path in originals.items():
            destination=contained(store,stage/name);destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(contained(roots[name.split('/',1)[0]][0],path),destination)
        shutil.copy2(source,contained(store,stage/'source.pdf'))
        contained(store,stage/'registry-entry.json').write_bytes(row)
        # Detect source/cache changes across the copy; never back up a mixed revision.
        if (set(files())!=set(originals) or _sha(source)!=doc
                or any(_sha(path)!=expected[name] for name,path in originals.items())):
            raise ValueError('refresh source snapshot changed while copying')
        atomic_text(stage/'manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
        verify(stage)
        stage.replace(target)
        return target/'manifest.json'
    finally:
        if stage.exists():
            # Only this locally created, still-contained temporary snapshot.
            shutil.rmtree(contained(store,stage))
