from pathlib import Path
import sys,site,json,importlib.metadata as metadata
import campusai,torch,tesserocr,sentence_transformers,fastembed,waitress
import campusai.uet_web
from scripts.operations import serve_uet,serve_uet_public
source=Path.cwd().resolve()
assert Path(sys.prefix).resolve()==source/'.venv'
assert Path(campusai.__file__).resolve().is_relative_to(source/'src')
assert site.ENABLE_USER_SITE is False
assert all(str(source.parent.parent.parent/'.venv').casefold() not in p.casefold() for p in sys.path if p)
print(json.dumps({'source_import_isolated':True,'user_site_enabled':site.ENABLE_USER_SITE,'python':sys.version.split()[0],'torch':torch.__version__,'packages':{n:metadata.version(n) for n in ('campusai-evidence-rag','torch','tesserocr','sentence-transformers','fastembed','waitress')},'provider_requests':0,'model_objects_created':0}))
