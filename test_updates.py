import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import updater as u

DATA = b'installer'
SHA = hashlib.sha256(DATA).hexdigest()


def release(version='0.10.0', **changes):
    name = f'KotoLens-Update-{version}.exe'
    asset = dict(name=name, state='uploaded', size=len(DATA), digest='sha256:'+SHA,
                 browser_download_url=f'{u.RELEASES}/download/v{version}/{name}')
    asset.update(changes)
    return dict(tag_name='v'+version, prerelease=True, assets=[asset])


class Updates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.update = u.choose([release()], '0.3.0')

    def test_versions(self):
        releases = [release('0.9.9'),release(),dict(release('1.0.0'),draft=True)]
        self.assertEqual(u.choose(releases,'0.3.0'),self.update)
        self.assertTrue(self.update.preview)
        self.assertIsNone(u.choose(releases,'0.10.0'))
        self.assertIsNone(u.choose(releases,'1.0.0'))

    def test_stable_upgrade(self):
        item=dict(release('1.0.0'),prerelease=False)
        update=u.choose([release(),item],'0.10.0')
        self.assertEqual(update.version,'1.0.0')
        self.assertFalse(update.preview)
        self.assertIsNone(u.choose([item],u.VERSION))

    def test_metadata(self):
        for item in (release(size=-1),release(size=u.LIMIT+1),release(digest=None),
                     release(browser_download_url='https://example.org/installer.exe'),
                     release(state='new'),release(name='other.exe')):
            with self.assertRaises(u.UpdateError):
                u.choose([item],'0.3.0')

    def test_redirect(self):
        with self.assertRaises(u.UpdateError):
            u.GitHubRedirect().redirect_request(None,None,302,'',{},'https://github.com.evil.test/')

    def fetch(self, data=DATA, cancel=False):
        with patch.object(u,'request',return_value=io.BytesIO(data)):
            return u.download(self.update,lambda n:None,lambda:cancel,self.root)

    def test_bad_download(self):
        for data in (DATA[:-1],DATA+b'!',b'x'*len(DATA)):
            with self.assertRaises(u.UpdateError):
                self.fetch(data)
            self.assertFalse(list(self.root.iterdir()))

    def test_cancel(self):
        with self.assertRaises(InterruptedError):
            self.fetch(cancel=True)
        self.assertFalse(list(self.root.iterdir()))

    def test_install(self):
        path = self.fetch()
        target = self.root/'With spaces'
        (target/'runtime').mkdir(parents=True)
        (target/'runtime/python312.dll').touch()
        (target/'KotoLens.exe').touch()
        with patch.object(u,'ROOT',target), patch.object(u.subprocess,'Popen') as launch:
            u.install(path,self.update)
            self.assertTrue(launch.call_args.args[0].endswith('/KOTOUPDATE /D='+str(target)))
            path.write_bytes(b'changed')
            with self.assertRaises(u.UpdateError):
                u.install(path,self.update)
            launch.assert_called_once()
        with patch.object(tempfile,'gettempdir',return_value=str(self.root)):
            u.cleanup_previous(str(target/'KotoLens.exe'))
            self.assertTrue((target/'KotoLens.exe').exists())
            u.cleanup_previous(str(path))
            self.assertFalse(path.exists())
