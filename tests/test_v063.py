"""Focused compatibility tests for historical metadata; all content synthetic."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools import backup_management as bm

D=hashlib.sha256(b'fixture').hexdigest()

class LegacyCompatibility(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.base=self.root/'patch_backups';self.base.mkdir()
    def backup(self,version,n,record,source=()):
        p=self.base/f'{version}-20261219-120000-{n:06d}';p.mkdir()
        for rel in source:
            f=p/'source'/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'fixture')
        (p/'records.json').write_text(json.dumps(record))
        return p
    def boolean(self,n=1,version='v0.2.0'):
        return self.backup(version,n,{'backend/main.py':True,'frontend/dist/assets/index-test.js':False},['backend/main.py'])
    def modern(self,n=1,version='v0.5.5',status='installed',before=None):
        return self.backup(version,n,{'version':version[1:],'status':status,'files':{
            'backend/main.py':{'before':D,'after':D},'.env.aas':{'before':before,'after':D}}},['backend/main.py'])
    def preview(self):return bm.legacy_preview(self.root)
    def test_all_verified_boolean_versions(self):
        for n,v in enumerate(sorted(bm.BOOLEAN_VERSIONS)):self.boolean(n,v)
        p=self.preview();self.assertEqual(p['count'],16);self.assertEqual(p['boolean_count'],16)
        result=bm.legacy_cleanup(self.root,p['token']);self.assertEqual(result['deleted'],16)
    def test_config_creation_exception_only_v055_and_no_copy(self):
        live=self.root/'.env.aas';live.write_bytes(b'live fixture')
        a=self.modern();b=self.modern(2,status='rolled_back')
        outside=self.modern(3,'v0.5.4')
        with_copy=self.modern(4);(with_copy/'source/.env.aas').write_bytes(b'fixture')
        prior=self.modern(5,before=D)
        p=self.preview();self.assertEqual(p['count'],2)
        self.assertEqual(len(p['skipped']),3)
        self.assertEqual(bm.legacy_cleanup(self.root,p['token'])['deleted'],2)
        self.assertFalse(a.exists() or b.exists())
        self.assertTrue(all(x.exists() for x in (outside,with_copy,prior)))
        self.assertEqual(live.read_bytes(),b'live fixture')
    def test_missing_and_extra_files_and_empty_extra_folder(self):
        a=self.boolean();(a/'source/backend/main.py').unlink()
        b=self.boolean(2);(b/'source/extra.py').write_bytes(b'fixture')
        c=self.boolean(3);(c/'source/unrelated').mkdir()
        p=self.preview();self.assertEqual(p['count'],0)
        self.assertEqual({x['reason'] for x in p['skipped']},{
            'File source backup tidak lengkap.','Ada file tambahan di luar metadata backup.','Ada folder tambahan di luar metadata backup.'})
    def test_traversal_private_paths_and_unknown_version(self):
        for i,path in enumerate(('../outside','projects/raw.mp4','backend/../README.md','source//something','backend/.env.aas','C:/outside.txt')):
            self.backup('v0.2.0',i,{path:False,'backend/main.py':True},['backend/main.py'])
        self.boolean(8,'v0.4.9')
        p=self.preview();self.assertEqual(p['count'],0);self.assertEqual(len(p['skipped']),7)
    def test_boolean_type_and_case_collision(self):
        self.backup('v0.2.0',1,{'backend/main.py':1},['backend/main.py'])
        self.backup('v0.2.0',2,{'backend/main.py':True,'backend/MAIN.py':False},['backend/main.py'])
        self.assertEqual(self.preview()['count'],0)
    def test_transition_pinned_unknown_and_pending(self):
        a=self.boolean();(a/'.pinned').touch()
        b=self.backup('v0.6.0',1,{'version':'0.6.0'},[])
        c=self.base/'unknown';c.mkdir()
        p=self.preview();self.assertEqual(p['count'],0);self.assertEqual(len(p['skipped']),3)
        git=self.base/'git-updates';git.mkdir();(git/'pending.json').write_text('{}')
        self.assertTrue(self.preview()['blocked'])
        with self.assertRaises(bm.BackupError):bm.legacy_cleanup(self.root,p['token'])
        self.assertTrue(all(x.exists() for x in (a,b,c)))
    def test_checksum_mismatch_and_incomplete_status(self):
        a=self.modern();(a/'source/backend/main.py').write_bytes(b'changed')
        self.modern(2,status='backed_up')
        p=self.preview();self.assertEqual(p['count'],0)
        self.assertEqual({x['reason'] for x in p['skipped']},{'Checksum source backup tidak cocok.','Status backup belum selesai.'})
    def test_confirmation_rejects_mutation_and_links(self):
        p=self.boolean();t=self.preview()['token']
        (p/'source/foreign.py').write_bytes(b'new')
        with self.assertRaises(bm.BackupError):bm.legacy_cleanup(self.root,t)
        target=self.root/'target';target.write_text('keep')
        q=self.boolean(2)
        try:(q/'link').symlink_to(target)
        except OSError:self.skipTest('symlink unavailable')
        self.assertEqual(self.preview()['count'],0);self.assertEqual(target.read_text(),'keep')

if __name__=='__main__':unittest.main()
