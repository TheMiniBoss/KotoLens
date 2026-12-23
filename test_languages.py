from pathlib import Path
import tempfile
import io
import unittest
from unittest.mock import patch
import languages as l


class Languages(unittest.TestCase):
    def test_routes(self):
        for a in l.NAMES:
            for b in l.NAMES:
                if a==b:
                    with self.assertRaises(ValueError):
                        l.route(a,b)
                    continue
                route=l.route(a,b)
                self.assertEqual(route[0][:2],a)
                self.assertEqual(route[-1][-2:],b)
                self.assertTrue(all(k in l.PACKS or k in l.BUNDLED for k in route))
        self.assertEqual(l.route('fr','ja'),['fr_en','en_ja'])
        self.assertEqual(l.missing('ja','fr'),[])
        self.assertEqual(l.missing('en','fr'),[])

    def test_incomplete(self):
        with tempfile.TemporaryDirectory() as t, patch.object(l,'CACHE',Path(t)):
            with patch.object(l,'urlopen',return_value=io.BytesIO(b'incomplete')):
                with self.assertRaises(ValueError):
                    l.install('fr_en',lambda n:None,lambda:False)
            self.assertEqual(l.missing('fr','es'),['fr_en','en_es'])
            self.assertFalse(list(Path(t).iterdir()))

    def test_cancel(self):
        with tempfile.TemporaryDirectory() as t, patch.object(l,'CACHE',Path(t)):
            with patch.object(l,'urlopen',return_value=io.BytesIO(b'file')):
                with self.assertRaises(InterruptedError):
                    l.install('es_en',lambda n:None,lambda:True)
            self.assertFalse(list(Path(t).iterdir()))
