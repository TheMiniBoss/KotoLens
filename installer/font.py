"""Fetch the original Japanese typeface and its OFL for the Windows package."""
from pathlib import Path
import hashlib
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://raw.githubusercontent.com/google/fonts/6ce172f74aa355ea43eb964fa4a91570a4d3064d/ofl/bizudgothic/'
FILES = {
    'BIZUDGothic-Regular.ttf': '709fcd41e3209fb765da750472f55ccdf925653e9fa7e1eb007cb65c8f749c75',
    'OFL.txt': 'e753d7155d53c747d037a445e584c8ecfca6dd79846db610417e282a736b28bc',
}


def fetch_font():
    for name,digest in FILES.items():
        dest=ROOT/('BIZUDGothic-OFL.txt' if name=='OFL.txt' else name)
        if not dest.exists():
            subprocess.run(['curl','-fsSL','--retry','3',BASE+name,'-o',dest],check=True)
        if hashlib.sha256(dest.read_bytes()).hexdigest()!=digest:
            raise ValueError(name)


if __name__=='__main__':
    fetch_font()
