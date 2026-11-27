import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import zipfile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def locked_digests(root):
    found=set()
    for base in (root/'evaluation',root/'data/operations'):
        for path in base.rglob('attempts.sqlite3'):
            connection=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
            try:
                tables={r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for table in ('attempts','locked'):
                    if table in tables:
                        found.update(r[0] for r in connection.execute('SELECT digest FROM '+table))
            finally:connection.close()
    return found


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--restore')
    args=parser.parse_args()
    root=Path.cwd().resolve()
    evaluation=root/'evaluation'
    archive=evaluation/'archive'
    manifest=archive/'manifest.json'
    if args.restore:
        data=json.loads(manifest.read_text('utf8'))
        prefix=args.restore.replace('\\','/').rstrip('/')
        for item in data['files']:
            if item['path']!=prefix and not item['path'].startswith(prefix+'/'):continue
            target=(root/item['path']).resolve()
            if not target.is_relative_to(evaluation):raise ValueError('restore_outside_evaluation')
            if target.exists():
                if sha(target)!=item['sha256']:raise ValueError('restore_conflicting_existing_file')
                continue
            with zipfile.ZipFile(archive/item['bundle']) as z:body=z.read('blobs/'+item['sha256'])
            if hashlib.sha256(body).hexdigest()!=item['sha256']:raise ValueError('archive_hash_mismatch')
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body)
        print('Requested historical paths restored with hash verification.')
        return
    if manifest.exists():raise ValueError('archive_exists_do_not_overwrite')
    keep_roots={'campusai-current-accuracy-20261124','campusai-current-accuracy-20261125','campusai-current-accuracy-20261126','multi-provider-20261126'}
    keep_fix={'prototype-v94','prototype-v95','relative-credit-investigation'}
    keep_fix_files={'before_after.md','fixes.md','failure_analysis.md','live_authorization.md','goal-objective.md','goal_audit.md'}
    protected={
        'evaluation/campusai-development-hutech-udn-20261119/native/trace.jsonl',
        'evaluation/campusai-eval75-v98-20261113/native-r1/trace.jsonl',
        'evaluation/results/goal95-20261120/quantity-field-packing/frozen-inputs.json',
        'evaluation/results/goal95-20261120/legacy-ledger-refresh/local-refresh-verification.json'}
    protected_dirs=[]
    def bindings(value):
        if isinstance(value,dict):
            for v in value.values():bindings(v)
        elif isinstance(value,list):
            for v in value:bindings(v)
        elif isinstance(value,str) and value.lower().startswith(str(root).lower()):
            try:
                path=Path(value).resolve()
                if path.is_relative_to(evaluation) and path.exists():
                    if path.is_dir():protected_dirs.append(path)
                    else:protected.add(path.relative_to(root).as_posix())
            except (OSError,ValueError):pass
    for current,dirs,names in os.walk(root/'data'):
        for name in names:
            path=Path(current)/name
            if path.suffix.lower()!='.json':continue
            try:bindings(json.loads(path.read_text('utf8')))
            except (OSError,ValueError,UnicodeError):pass
    for name in list(protected):
        path=root/name
        if path.suffix=='.jsonl' and path.exists():
            for line in path.read_text('utf8').splitlines():bindings(json.loads(line))
    files=[];garbage=[]
    for current,dirs,names in os.walk(evaluation):
        dirs[:]=[d for d in dirs if d!='archive']
        for name in names:
            path=Path(current)/name
            if path.is_symlink():continue
            rel=path.relative_to(evaluation);parts=rel.parts
            full=path.relative_to(root).as_posix()
            if name.startswith('.env') or name=='key.yaml' or 'videos' in parts:continue
            if name!='attempts.sqlite3' and any(part in {'browser-profile','__pycache__','.pytest_cache'} or part.startswith('tmp-') for part in parts):
                garbage.append(path);continue
            if full in protected or any(path.is_relative_to(p) for p in protected_dirs):continue
            if len(parts)==1:continue
            if parts[0] in keep_roots:
                if 'runtime' not in parts:continue
                if parts[0]=='campusai-current-accuracy-20261125':continue
            elif parts[0]=='results':
                if len(parts)<3 or parts[1] in {'campusai_100_remediation_20261103','goal95-20261125','goal95-20261126'}:continue
            elif parts[0]=='campusai-fix-iteration':
                if len(parts)>2 and parts[1] in keep_fix:continue
                if len(parts)==2 and name in keep_fix_files:continue
            files.append(path)
    print(json.dumps(dict(archive_files=len(files),archive_source_bytes=sum(p.stat().st_size for p in files),
        garbage_files=len(garbage),garbage_bytes=sum(p.stat().st_size for p in garbage),protected_bindings=len(protected),apply=args.apply)),flush=True)
    if not args.apply:return
    original_locks=locked_digests(root)
    archive.mkdir(exist_ok=True)
    entries=[];unique={};journals=[];bundle=None;bundle_name=None;bundle_index=0
    for index,path in enumerate(files):
        body=path.read_bytes();digest=hashlib.sha256(body).hexdigest()
        if digest not in unique:
            if bundle is None or bundle.fp.tell()>64*1024*1024:
                if bundle:bundle.close()
                bundle_index+=1;bundle_name=f'historical-{bundle_index:03}.zip'
                bundle=zipfile.ZipFile(archive/bundle_name,'w',zipfile.ZIP_DEFLATED,compresslevel=6)
            bundle.writestr('blobs/'+digest,body);unique[digest]=bundle_name
        item=dict(path=path.relative_to(root).as_posix(),sha256=digest,bytes=len(body),bundle=unique[digest])
        entries.append(item)
        if path.name=='attempts.sqlite3':
            ident=hashlib.sha256(item['path'].encode()).hexdigest()[:20]
            target=archive/'journals'/ident/'attempts.sqlite3';target.parent.mkdir(parents=True,exist_ok=True)
            source=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
            dest=sqlite3.connect(target)
            source.backup(dest);dest.close();source.close()
            journals.append(dict(original=item['path'],retained=target.relative_to(root).as_posix(),sha256=sha(target)))
        if index%1000==0:print('Archived',index,'of',len(files),flush=True)
    if bundle:bundle.close()
    for name in set(unique.values()):
        with zipfile.ZipFile(archive/name) as z:
            if z.testzip() is not None:raise ValueError('archive_crc_failed')
    data=dict(format='CampusAI deduplicated historical evidence archive v1',files=entries,journals=journals,
        registry_sha256=sha(evaluation/'results/campusai_100_remediation_20261103/results.json'),protected=sorted(protected))
    manifest.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    deleted=0;deleted_bytes=0;failed=[]
    for item in entries:
        path=(root/item['path']).resolve()
        if not path.is_relative_to(evaluation) or path==evaluation:raise ValueError('unsafe_delete_path')
        if sha(path)!=item['sha256']:raise ValueError('source_changed_after_archiving')
        try:path.unlink();deleted+=1;deleted_bytes+=item['bytes']
        except OSError:failed.append(item['path'])
    for path in garbage:
        target=path.resolve()
        if not target.is_relative_to(evaluation):raise ValueError('unsafe_garbage_path')
        try:deleted_bytes+=target.stat().st_size;target.unlink();deleted+=1
        except OSError:failed.append(path.relative_to(root).as_posix())
    for current,dirs,names in os.walk(evaluation,topdown=False):
        path=Path(current)
        if path==evaluation or path.is_relative_to(archive):continue
        try:path.rmdir()
        except OSError:pass
    assert sha(evaluation/'results/campusai_100_remediation_20261103/results.json')==data['registry_sha256']
    retained_locks=locked_digests(root)
    assert original_locks<=retained_locks,'attempted_question_locks_missing'
    result=dict(archived_files=len(entries),unique_blobs=len(unique),bundles=bundle_index,
        archive_bytes=sum((archive/n).stat().st_size for n in set(unique.values())),deleted_files=deleted,
        removed_source_bytes=deleted_bytes,retained_journals=len(journals),failed_deletions=failed,
        registry_unchanged=True,question_locks_retained=len(original_locks),plan_retained=(root/'plan.md').exists(),restore_command='.venv\\Scripts\\python.exe -m scripts.release.archive_evaluations --restore evaluation/OLD_FOLDER')
    (archive/'cleanup.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
