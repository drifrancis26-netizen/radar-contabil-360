import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from verificar_frontend import ensure_assets, git_blob_sha, VENDORS

class FakeDownload:
    def __init__(self, payload): self.payload = payload
    def __call__(self, request, timeout=18):
        obj=io.BytesIO(self.payload)
        return contextlib.closing(obj)

class AssetsTests(unittest.TestCase):
    def test_git_blob_checksum_matches_reference_format(self):
        self.assertEqual(git_blob_sha(b'hello world\n'), '3b18e512dba79e4c8300dd08aeb37f8e728b8dad')
    def test_checksum_rejects_corrupted_assets(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch('verificar_frontend.VENDORS', (("react.production.min.js","react","invalido"),)):
                self.assertFalse(ensure_assets(asset_dir=Path(d),fetcher=FakeDownload(b'unsafe'), printer=lambda *a,**k:None))
                self.assertFalse((Path(d)/'react.production.min.js').exists())
    def test_accepts_valid_cached_assets_without_network(self):
        blob=b'fixture: React bundled contents'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'react.production.min.js';path.write_bytes(blob)
            with mock.patch('verificar_frontend.VENDORS', ((path.name,"react",git_blob_sha(blob)),)):
                def forbidden(*args,**kwargs):raise AssertionError('No network')
                self.assertTrue(ensure_assets(asset_dir=Path(d),fetcher=forbidden,printer=lambda *a,**k:None))
    def test_installs_verified_asset_via_temporary_file(self):
        blob=b'fixture: React 18.3.1 UMD contents'
        with tempfile.TemporaryDirectory() as d:
            with mock.patch('verificar_frontend.VENDORS', (("react.production.min.js","react",git_blob_sha(blob)),)):
                self.assertTrue(ensure_assets(asset_dir=Path(d),fetcher=FakeDownload(blob),printer=lambda *a,**k:None))
                self.assertEqual((Path(d)/'react.production.min.js').read_bytes(),blob)
    def test_real_release_manifest_is_pinned_to_react18(self):
        self.assertEqual({p for n,p,sha in VENDORS},{'react','react-dom'})
        self.assertEqual({len(sha) for n,p,sha in VENDORS},{40})
        data=(Path(__file__).parent.parent/'index.html').read_text(encoding='utf-8')
        js=(Path(__file__).parent.parent/'assets/app.js').read_text(encoding='utf-8')
        self.assertIn('/assets/react-dom.production.min.js',data)
        self.assertIn('React.version !== "18.3.1"',js)
        self.assertIn('ReactDOM.createRoot',js)
        self.assertIn('dataset.dmfMounted',js)

if __name__=='__main__':unittest.main()
