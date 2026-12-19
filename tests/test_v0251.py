"""Download a full resolution current design without altering applied settings."""
import base64,copy,io,unittest,re
from urllib.parse import unquote
from engine.output_naming import output_stem
from PIL import Image
from tests import test_v025
from backend.main import get
class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_v025.SmartTests("test_preview_apply_identical")
        self.fixture.setUp()
        self.client=self.fixture.client;self.url=self.fixture.url
    def test_download_current_draft(self):
        d=copy.deepcopy(self.fixture.design)
        d["layers"][1]["text"]="Download draft"
        p=get(self.fixture.pid)
        before=copy.deepcopy(p["settings"])
        preview=self.client.post(self.url+"/preview",json=d)
        self.assertEqual(preview.status_code,200,preview.text)
        download=self.client.post(self.url+"/download",json=d)
        self.assertEqual(download.status_code,200,download.text[:500])
        self.assertEqual(download.headers["content-type"],"image/jpeg")
        self.assertIn("attachment",download.headers["content-disposition"])
        name=unquote(download.headers["content-disposition"].split("UTF-8''",1)[1])
        stem=output_stem(before)
        self.assertRegex(name,r"^"+re.escape(stem.rsplit("_",2)[0])+r"_\d{8}_\d{6}_thumbnail\.jpg$")
        self.assertEqual(download.content,base64.b64decode(preview.json()["image"].split(",")[1]))
        self.assertEqual(Image.open(io.BytesIO(download.content)).size,(1080,1920))
        self.assertEqual(get(self.fixture.pid)["settings"],before)
        self.assertEqual(get(self.fixture.pid)["approved_revision"],3)
    def test_invalid_design_rejected(self):
        d={**self.fixture.design,"upload":"../bad"}
        self.assertEqual(self.client.post(self.url+"/download",json=d).status_code,422)

if __name__=="__main__":unittest.main()
