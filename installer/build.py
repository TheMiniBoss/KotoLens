"""Build from the verified v0.1.0 portable ZIP with NSIS 3."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

def build(source, output):
    with tempfile.TemporaryDirectory() as work:
        manifest = Path(work) / 'remove.nsh'
        size = sum(p.stat().st_size for p in source.rglob('*') if p.is_file()) // 1024
        with manifest.open('w',encoding='utf-8-sig') as f:
            for path in sorted(source.rglob('*'), reverse=True):
                name = path.relative_to(source).as_posix().replace('/', chr(92))
                command = 'RMDir' if path.is_dir() else 'Delete'
                print(f'{command} "$INSTDIR\\{name}"',file=f)
        prefix = '/' if sys.platform == 'win32' else '-'
        subprocess.run(['makensis', prefix+'V2', prefix+'DOUTPUT='+str(output),
                        prefix+'DSOURCE='+str(source), prefix+'DMANIFEST='+str(manifest),
                        prefix+'DSIZE='+str(size), str(Path(__file__).with_name('setup.nsi'))], check=True)



if __name__ == '__main__':
    archive, output = (Path(s).resolve() for s in sys.argv[1:])
    with archive.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != '15ae54e5562ca5f4f7d60315602408ca997f5adbd15e57a3b3a376e2346fc6e5':
            raise ValueError('Archive portable v0.1.0 incorrecte')
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / 'KotoLens'
        manifest = Path(work) / 'remove.nsh'
        with zipfile.ZipFile(archive) as z:
            z.extractall(work)
            size = sum(i.file_size for i in z.infolist()) // 1024
        build(source, output)
