"""Rebuild the portable distribution and NSIS installer on Ubuntu 24.04."""
from pathlib import Path
import tempfile
import zipfile
import hashlib
import shutil
import sys
import subprocess
from build import build
from font import fetch_font

ROOT = Path(__file__).resolve().parents[1]
OCR = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.4.0/onnx/PP-OCRv4/'
ARGOS = 'https://argos-net.com/v1/translate-'
ASSETS = {
    'runtime.zip': ('https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip',
                    '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'),
    'det.onnx': (OCR+'det/ch_PP-OCRv4_det_infer.onnx',
                 'd2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9'),
    'japan.onnx': (OCR+'rec/japan_PP-OCRv4_rec_infer.onnx',
                   'e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a'),
    'ja.zip': (ARGOS+'ja_en-1_1.argosmodel',
               '623e3477959a815eb0a5ef53e09079ae8f1f9d3bbcd230473baf28c03fb83335'),
    'fr.zip': (ARGOS+'en_fr-1_9.argosmodel',
               '3a65ed83364f4e7b06e30f9dd823db1934899ed3ce839e63f46dc7b09dc797b4'),
}


FUGU_URL = ('https://huggingface.co/pankotaro/fugumt-ja-en-ct2-int8/resolve/'
            '791ad4b3304250f06c1da4fb92258dfaf1483df4/')
FUGU = {
    'README.md': 'fe5543ccd55352a100e02212046b5ed6cc1083942c42e1b9880d7886e9952b6d',
    'config.json': '72901fbd8abd89fb5cf4a388f26fc681f5c4c58a1e1a88b30b879f107270e7ee',
    'model.bin': 'd024a5c05ee549c08032b8c7aec5950b3e6da28514d153f56ceb705e49199e56',
    'shared_vocabulary.json': '8ec24c01d9ef082bc8d1d888b42aee197b1d48589ee43b22d8884fc86a2d8bc9',
    'source.spm': '2b75a55d81ba5be08d5cc971eecbb03d8efaf66382f2a4f9f0a5fe2fca2b6741',
}


def fetch_fugu(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name,digest in FUGU.items():
        path = folder / name
        if not path.exists():
            subprocess.run(['curl','-fsSL','--retry','3',FUGU_URL+name,'-o',path], check=True)
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest() != digest:
                raise ValueError(name)


def package(work, dist):
    source = work / 'KotoLens'
    models = source / 'models'
    runtime = source / 'runtime'
    models.mkdir(parents=True)
    dist.mkdir(exist_ok=True)
    fetch_font()
    for name in ('BIZUDGothic-Regular.ttf','BIZUDGothic-OFL.txt','app.py','languages.py','Guide.vk','Notice.vk','Context.vk','game_context.py','test_context.py','Options.vk','Review.vk','History.vk','Updates.vk','updater.py','update_ui.py','test_updates.py','veka_ui.py','veka.dll','KotoLens.vk','engine.py','start.py','launcher.c','test_local.py',
                 'requirements.txt','Essai.html','LIRE-MOI.txt'):
        shutil.copyfile(ROOT/name, source/name)
    fetch_fugu(models/'fugu')
    latin = models / 'latin.onnx'
    subprocess.run(['curl','-fsSL','--retry','3','https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx','-o',latin], check=True)
    if hashlib.sha256(latin.read_bytes()).hexdigest() != 'b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a':
        raise ValueError('latin.onnx')
    subprocess.run(['makensis', '-V2', '-DLATIN='+str(latin), '-DOUTPUT='+str(dist/'KotoLens-Update-0.10.0.exe'),
                    ROOT/'installer/veka.nsi'], check=True)
    for name, (url, digest) in ASSETS.items():
        path = work / name
        if not path.exists():
            subprocess.run(['curl','-fsSL','--retry','3',url,'-o',path], check=True)
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest() != digest:
                raise ValueError(name)
        if name.endswith('.zip'):
            with zipfile.ZipFile(path) as z:
                z.extractall(runtime if name=='runtime.zip' else models)
        else:
            shutil.copyfile(path,models/name)
    (runtime/'python312._pth').write_text('python312.zip\n.\n..\nLib/site-packages\nimport site\n')
    subprocess.run([sys.executable,'-m','pip','install','--only-binary=:all:',
                    '--platform','win_amd64','--python-version','3.12','--implementation','cp',
                    '--no-compile','--no-deps','--require-hashes','--target',runtime/'Lib/site-packages',
                    '-r',ROOT/'installer/wheels.txt'], check=True)
    subprocess.run(['x86_64-w64-mingw32-gcc','-Os','-s','-static','-mwindows',source/'launcher.c',
                    '-o',source/'KotoLens.exe'],check=True)
    with zipfile.ZipFile(dist/'KotoLens-Win11.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in sorted(source.rglob('*')):
            if path.is_file():
                z.write(path,path.relative_to(work))
    build(source,dist/'KotoLens-Setup.exe')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        package(Path(folder), ROOT/'dist')
