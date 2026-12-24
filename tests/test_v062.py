"""Release history and safe backup cleanup (disposable fixtures only)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from backend.release_history import parse, read
from tools import backup_management as bm
from tools import git_update as gu

SHA='a'*40
D=hashlib.sha256(b'source').hexdigest()
ROOT=Path(__file__).resolve().parents[1]

class ReleaseTests(unittest.TestCase):
    def test_parse_and_sort(self):
        rows=parse('# v0.2.1\n- old\n## v0.6.2 — New\n- <img src=x>\n## v0.5.1.1 — Fix\n- safe\n## v0.6.2 — duplicate\n- ignored\n')
        self.assertEqual([x['version'] for x in rows],['v0.6.2','v0.5.1.1','v0.2.1'])
        self.assertEqual(rows[0]['features'],['<img src=x>'])
        self.assertEqual(rows[-1]['features'],['old'])
    def test_actual_history(self):
        rows=read(ROOT);self.assertEqual(rows[0]['version'],json.loads((ROOT/'release.json').read_text())['tag'])
        self.assertIn('v0.6.1',[x['version'] for x in rows])
        self.assertIn('v0.2.1',[x['version'] for x in rows])

class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.base=self.root/'patch_backups';self.git=self.base/'git-updates'
        self.git.mkdir(parents=True)
    def legacy(self,version='0.5.5',n=1):
        p=self.base/f'v{version}-20261224-010101-{n:06d}';(p/'source').mkdir(parents=True)
        (p/'source'/'README.md').write_bytes(b'source')
        (p/'records.json').write_text(json.dumps({'version':version,'status':'installed','files':{'README.md':{'before':D,'after':D}}}))
        return p
    def snapshot(self,n,kind='update'):
        p=self.git/f'20261224T010101{n:06d}Z-{kind}';p.mkdir()
        (p/'studio.sqlite3').write_bytes(b'fixture')
        if kind!='migration':bm.mark_completed(p,kind,SHA)
        return p
    def test_legacy_only_confirmed_known_backup(self):
        ok=self.legacy();transition=self.legacy('0.6.0');pinned=self.legacy(n=2);(pinned/'.pinned').touch()
        unknown=self.base/'misc';unknown.mkdir()
        foreign=self.legacy(n=3);(foreign/'random.mp4').write_text('private')
        outside=self.root/'projects';outside.mkdir();(outside/'raw').write_text('preserve')
        preview=bm.legacy_preview(self.root)
        self.assertEqual(preview['count'],1)
        r=bm.legacy_cleanup(self.root,preview['token'])
        self.assertEqual(r['deleted'],1);self.assertEqual(r['bytes'],preview['bytes']);self.assertFalse(ok.exists())
        self.assertTrue(all(x.exists() for x in (transition,pinned,unknown,foreign,outside)))
    def test_changed_plan(self):
        p=self.legacy();t=bm.legacy_preview(self.root)['token']
        (p/'source'/'README.md').write_bytes(b'different')
        with self.assertRaises(bm.BackupError):bm.legacy_cleanup(self.root,t)
        self.assertTrue(p.exists())
    def test_pending_or_corrupt_metadata_blocks(self):
        p=self.legacy();t=bm.legacy_preview(self.root)['token']
        for name in ('pending.json','last-update.json'):
            marker=self.git/name;marker.write_text('broken')
            self.assertTrue(bm.legacy_preview(self.root)['blocked'])
            with self.assertRaises(bm.BackupError):bm.legacy_cleanup(self.root,t)
            marker.unlink()
        self.assertTrue(p.exists())
    def test_link_and_hardlink_are_skipped(self):
        p=self.legacy();q=self.legacy(n=2)
        outside=self.root/'outside';outside.write_text('do not touch')
        try:(p/'link').symlink_to(outside);os.link(outside,q/'source'/'other')
        except OSError:self.skipTest('link unavailable')
        self.assertEqual(bm.legacy_preview(self.root)['count'],0);self.assertEqual(outside.read_text(),'do not touch')
    def test_custom_runtime_inside_backup_protected(self):
        p=self.legacy()
        self.assertEqual(bm.legacy_preview(self.root,[p/'source'])['count'],0)
    def test_git_retention_and_active_pin_migration(self):
        old,active,pinned,drop,keep1,keep2=[self.snapshot(i) for i in range(6)]
        migration=self.snapshot(7,'migration');(pinned/'pinned').touch()
        (self.git/'last-update.json').write_text(json.dumps({'backup':str(active),'old':SHA,'target':'b'*40}))
        unknown=self.git/'unknown';unknown.mkdir()
        with bm.maintenance_lock(self.root):r=bm.git_cleanup_locked(self.root)
        self.assertEqual(r['deleted'],2);self.assertFalse(old.exists() or drop.exists())
        self.assertTrue(all(p.exists() for p in (active,pinned,keep1,keep2,migration,unknown)))
    def test_git_cleanup_failure_is_reported(self):
        old=self.snapshot(1);self.snapshot(2);self.snapshot(3)
        with bm.maintenance_lock(self.root),patch.object(bm.shutil,'rmtree',side_effect=OSError('fixture denied')):
            r=bm.git_cleanup_locked(self.root)
        self.assertEqual(r['deleted'],0);self.assertTrue(r['errors']);self.assertTrue(old.exists())
    def test_lock_conflict(self):
        self.legacy();t=bm.legacy_preview(self.root)['token']
        with bm.maintenance_lock(self.root):
            with self.assertRaises(bm.BackupError):bm.legacy_cleanup(self.root,t)

if __name__=='__main__': unittest.main()
