"""Local translation routes and verified on-demand Argos packages."""
from pathlib import Path
import hashlib
import os
import shutil
import tempfile
import zipfile
from urllib.request import Request, urlopen

NAMES = dict(ja="Japonais", en="Anglais", fr="Français", es="Espagnol",
             de="Allemand", it="Italien", pt="Portugais")
PROMPT = dict(zip(NAMES, "Japanese English French Spanish German Italian Portuguese".split()))
LOCALES = dict(zip(NAMES, "ja-JP en-US fr-FR es-ES de-DE it-IT pt-PT".split()))
CACHE = Path(os.getenv("LOCALAPPDATA", Path.home()/".cache"))/"KotoLens"/"languages"
BUNDLED = {"ja_en": "ja_en", "en_fr": "translate-en_fr-1_9"}
# Archive version, byte count and SHA-256. Only SentencePiece packages.
PACKS = {
    "de_en": ("1_3", 150512831, "becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637"),
    "en_de": ("1_3", 150508297, "6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1"),
    "en_es": ("1_0", 87503191, "d698d0ef87ad70d5d184b7fa6965905bf4368f09a2bb9ffb165a79bac96af0c4"),
    "en_it": ("1_0", 87660780, "dde2180001a47904ecbbd688a41e35db8a040e4fd5b52e4f29b4bb499516ab32"),
    "en_ja": ("1_1", 120470284, "16300cc4eaa85320520cabcf433b63d01be40ef6966251de72043a083408f716"),
    "en_pt": ("1_9", 66179184, "0c5350a2fa5b923de1346edc0d42e08e38bab2e33cede3a0b9a48eb4281ad8a9"),
    "es_en": ("1_0", 87381097, "1b963aa0e0cb6e5ce874f0aa1a1949a19bc4d762e833532239a8834340f6b378"),
    "fr_en": ("1_9", 66585033, "3b3052fee6bb1e8e8e632a26a723eb2a2c7710dfe73ba61ffd9b83e85d4f14c1"),
    "it_en": ("1_0", 87190224, "d2dd23b8b702f612b8127f07c7a0391f5f2a8b93344e6ddc9dd93c81824e85cb"),
    "pt_en": ("1_9", 69447231, "ae76df6f650895c16f2b582065014fab496755ca846ecb19fae81d51f332a38e"),
}


def route(source, target):
    if source not in NAMES or target not in NAMES or source == target:
        raise ValueError("Choisis deux langues différentes.")
    return ([source+"_en"] if source != "en" else []) + (["en_"+target] if target != "en" else [])


def location(pair):
    return BUNDLED.get(pair) or CACHE / (pair+"-"+PACKS[pair][0])


def missing(source, target):
    return [p for p in route(source,target) if p in PACKS
            and not all((location(p)/name).is_file() for name in ("model/model.bin","sentencepiece.model"))]


def install(pair, progress, cancelled):
    version, size, digest = PACKS[pair]
    url = f"https://argos-net.com/v1/translate-{pair}-{version}.argosmodel"
    CACHE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(CACHE).free < size * 3:
        raise OSError("Espace disque insuffisant pour le modèle.")
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        archive = Path(tmp)/"pack.zip"
        checksum = hashlib.sha256()
        total = 0
        with urlopen(Request(url,headers={"User-Agent":"KotoLens/0.5.0"}),timeout=20) as response, archive.open('xb') as file:
            while not cancelled():
                chunk = response.read(256*1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > size:
                    raise ValueError("Taille du modèle incorrecte.")
                file.write(chunk)
                checksum.update(chunk)
                progress(total*100//size)
        if cancelled():
            raise InterruptedError()
        if total != size or checksum.hexdigest() != digest:
            raise ValueError("Modèle incomplet ou SHA-256 invalide.")
        with zipfile.ZipFile(archive) as z:
            folder = z.namelist()[0].split('/')[0]
            for member in z.infolist():
                if cancelled():
                    raise InterruptedError()
                if not member.is_dir() and '/stanza/' not in member.filename:
                    z.extract(member,tmp)
        folder = Path(tmp)/folder
        if not all((folder/name).is_file() for name in ("model/model.bin","sentencepiece.model")):
            raise ValueError("Modèle Argos incompatible.")
        dest = location(pair)
        if dest.exists():
            if pair not in missing(*pair.split('_')):
                return
            dest.rename(Path(tmp)/'incomplete')
        folder.rename(dest)
