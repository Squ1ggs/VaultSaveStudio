from pathlib import Path
import zipfile,hashlib,shutil
from config import APP_VERSION
from PyInstaller.archive.readers import CArchiveReader
exe=Path('dist/VaultSaveStudio.exe')
core=Path('vss-core.exe')
shutil.copy2(core,exe.parent/core.name)
a=CArchiveReader(str(exe))
assert not any("vss-card" in n.lower() or "bl4-card-" in n.lower() or "bl4db" in n.lower() for n in a.toc)
assert b"RealRaven2000" not in a.extract(str(Path("web/credits.json")))
for name in a.toc:
 n=name.lower().replace('\\','/')
 assert not n.endswith(('.sav','.bak','.log','/config.json','session.json','vault_timeline.json','host/cloud_service.py','host/xbox.py')) and not n.startswith(('qa/','exports/','backups/','starterlibraryuser/')),n
for f in [Path("web/index.html"),*Path("web/css").glob("*.css"),*Path('web/js').rglob('*.js')]:
 assert a.extract(str(f))==f.read_bytes(),f
package=Path(f'VaultSaveStudio-{APP_VERSION}-portable.zip')
with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in [exe,core,Path('GUIDE.md'),Path('LICENSE.txt'),Path('CHANGELOG.md'),Path('FEATURE_MATRIX.md'),Path('THIRD_PARTY_NOTICES.md'),Path('XSaveBridge-LICENSE.txt'),Path(f'RELEASE_{APP_VERSION}.md'),*Path('third_party/notices').glob('*.txt')]:
  if f.is_file() and f.name not in {"LIBFFI.txt","CPYTHON-3.13.13.txt"}:z.write(f,'VaultSaveStudio/'+(f.name if f==exe else f.as_posix()))
with zipfile.ZipFile(package) as z:
 assert z.testzip() is None
 print(len(z.namelist()),'portable files',len(a.toc),'app archive entries')
Path('SHA256SUMS.txt').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.as_posix()+'\n' for p in [exe,core,package]))
