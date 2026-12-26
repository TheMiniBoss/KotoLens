"""GitHub Releases update client for KotoLens on Windows."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import NamedTuple
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

VERSION = "0.10.0"
REPO = "TheMiniBoss/KotoLens"
RELEASES = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=50"
ROOT = Path(__file__).resolve().parent
LIMIT = 550 * 1024 * 1024


class Update(NamedTuple):
    version: str
    url: str
    size: int
    digest: str
    preview: bool


class UpdateError(Exception):
    pass


def number(tag):
    return tuple(map(int, tag.split('.')))


def choose(releases, installed=VERSION):
    """Only cumulative update installers for this repository are eligible."""
    if not isinstance(releases, list) or not releases:
        raise UpdateError("GitHub n’a renvoyé aucune version exploitable.")
    newer = []
    for item in releases:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        tag = item.get("tag_name", "")
        if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]{1,6}(?:\.[0-9]{1,6}){2}", tag):
            continue
        if number(tag[1:]) > number(installed):
            newer.append((number(tag[1:]), item))
    if not newer:
        return None
    item = max(newer, key=lambda entry: entry[0])[1]
    version = item["tag_name"][1:]
    name = f"KotoLens-Update-{version}.exe"
    expected = f"{RELEASES}/download/v{version}/{name}"
    for asset in item.get("assets", []):
        if asset.get("name") != name or asset.get("state") != "uploaded":
            continue
        size, digest = asset.get("size"), asset.get("digest")
        if (asset.get("browser_download_url") != expected or type(size) is not int
                or not 0 < size <= LIMIT or not isinstance(digest, str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
            raise UpdateError("Les informations de vérification GitHub sont invalides.")
        return Update(version, expected, size, digest[7:], bool(item.get("prerelease")))
    raise UpdateError(f"Version {version} disponible sur GitHub sans mise à jour compatible.")


class GitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        if dest.scheme != "https" or dest.netloc not in {
            "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"
        }:
            raise UpdateError("Redirection de téléchargement refusée.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url):
    req = Request(url, headers={"User-Agent": "KotoLens/" + VERSION})
    return build_opener(GitHubRedirect()).open(req, timeout=15)


def check():
    with request(API) as response:
        payload = response.read(4_000_001)
    if len(payload) > 4_000_000:
        raise UpdateError("Réponse GitHub trop volumineuse.")
    return choose(json.loads(payload))


def download(update, progress, cancelled, directory=None):
    """Keep the executable in a unique directory. Discard partial files."""
    folder = Path(tempfile.mkdtemp(prefix="KotoLens-", dir=directory))
    partial = folder / "update.part"
    try:
        if shutil.disk_usage(folder).free < update.size * 2:
            raise UpdateError("Espace disque insuffisant pour la mise à jour.")
        total = 0
        checksum = hashlib.sha256()
        last = -1
        with request(update.url) as response, partial.open("xb") as output:
            while True:
                if cancelled():
                    raise InterruptedError()
                data = response.read(128 * 1024)
                if not data:
                    break
                total += len(data)
                if total > update.size:
                    raise UpdateError("La taille reçue dépasse celle annoncée.")
                checksum.update(data)
                output.write(data)
                percent = total * 100 // update.size
                if percent != last:
                    progress(percent)
                    last = percent
        if cancelled():
            raise InterruptedError()
        if total != update.size or checksum.hexdigest() != update.digest:
            raise UpdateError("Fichier incomplet ou empreinte SHA-256 incorrecte. Installation bloquée.")
        return partial.rename(folder / f"KotoLens-Update-{update.version}.exe")
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def install(path, update):
    if not (ROOT / 'KotoLens.exe').is_file() or not (ROOT / 'runtime/python312.dll').is_file():
        raise UpdateError("L’installation automatique nécessite la distribution Windows de KotoLens.")
    with path.open('rb') as exe:
        if hashlib.file_digest(exe, "sha256").hexdigest() != update.digest:
            raise UpdateError("Le fichier a changé après le téléchargement.")
    # NSIS expects /D= last and unquoted, even for paths containing spaces.
    command = f'"{path}" /KOTOUPDATE /D={ROOT}'
    subprocess.Popen(command, executable=str(path), cwd=path.parent, shell=False)


def cleanup(path):
    if path:
        try:
            path.unlink(missing_ok=True)
            path.parent.rmdir()
        except OSError:
            pass


def cleanup_previous(previous):
    path = Path(previous)
    try:
        if (path.parent.parent.resolve() == Path(tempfile.gettempdir()).resolve()
                and path.parent.resolve() == path.parent.parent.resolve() / path.parent.name
                and re.fullmatch(r"KotoLens-[a-z0-9_]{8}", path.parent.name)
                and re.fullmatch(r"KotoLens-Update-[0-9]+\.[0-9]+\.[0-9]+\.exe", path.name)):
            cleanup(path)
    except (OSError, ValueError, RuntimeError):
        pass
