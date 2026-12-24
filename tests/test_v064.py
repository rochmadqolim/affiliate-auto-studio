"""Targeted coverage of the actual boolean-era snapshot layout (synthetic data)."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from tools import backup_management as bm

class LegacySnapshots(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.base=self.root/'patch_backups';self.base.mkdir()

    def backup(self,n=1,version='v0.2.0',with_snapshots=True):
        folder=self.base/f'{version}-20261219-120000-{n:06d}'
        (folder/'source/backend').mkdir(parents=True)
        (folder/'source/backend/main.py').write_text('fixture')
        (folder/'records.json').write_text(json.dumps({'backend/main.py':True,'engine/creative.py':False}))
        if with_snapshots:
            with sqlite3.connect(folder/'studio.sqlite3') as con:
                con.execute('create table fixture(x text)')
            (folder/'visual_templates.json').write_text('{}')
        return folder

    def test_all_sixteen_versions_with_actual_snapshot_names(self):
        for n,v in enumerate(sorted(bm.BOOLEAN_VERSIONS)):self.backup(n,v)
        live=self.root/'studio.sqlite3';live.write_bytes(b'live database')
        config=self.root/'visual_templates.json';config.write_bytes(b'live config')
        transition=self.backup(17,'v0.6.0')
        git=self.base/'git-updates';git.mkdir()
        migration=git/'20261224T184519212786Z-migration';migration.mkdir()
        pinned=self.backup(18);(pinned/'.pinned').touch()
        result=bm.legacy_preview(self.root)
        self.assertEqual((result['count'],result['boolean_count']),(16,16),result)
        self.assertEqual({x['name'] for x in result['skipped']},{transition.name,pinned.name})
        deleted=bm.legacy_cleanup(self.root,result['token'])
        self.assertEqual(deleted['deleted'],16)
        self.assertFalse(deleted['errors'])
        self.assertEqual(live.read_bytes(),b'live database')
        self.assertEqual(config.read_bytes(),b'live config')
        self.assertTrue(all(x.exists() for x in (transition,migration,pinned)))

    def test_optional_snapshot_names_compatible(self):
        self.backup(1,with_snapshots=False)
        a=self.backup(2);(a/'studio.sqlite3').unlink()
        b=self.backup(3);(b/'visual_templates.json').unlink()
        self.assertEqual(bm.legacy_preview(self.root)['count'],3)

    def test_unlisted_or_nested_snapshot_names_rejected(self):
        a=self.backup(1);(a/'personal.txt').write_text('preserve')
        b=self.backup(2);(b/'source/studio.sqlite3').write_bytes(b'unknown')
        c=self.backup(3);(c/'auth.sqlite3').write_bytes(b'unknown')
        d=self.backup(4);(d/'models').mkdir()
        self.assertEqual(bm.legacy_preview(self.root)['count'],0)

    def test_link_snapshot_rejected(self):
        target=self.root/'studio.sqlite3';target.write_bytes(b'live')
        a=self.backup(1);(a/'studio.sqlite3').unlink()
        try:os.link(target,a/'studio.sqlite3')
        except OSError:self.skipTest('hardlink unavailable')
        self.assertEqual(bm.legacy_preview(self.root)['count'],0)
        self.assertEqual(target.read_bytes(),b'live')

    def test_pending_and_active_path_and_changed_preview(self):
        a=self.backup(1)
        self.assertEqual(bm.legacy_preview(self.root,[a/'studio.sqlite3'])['count'],0)
        p=bm.legacy_preview(self.root)
        (a/'visual_templates.json').write_text('{"changed":true}')
        with self.assertRaises(bm.BackupError):bm.legacy_cleanup(self.root,p['token'])
        git=self.base/'git-updates';git.mkdir();(git/'pending.json').write_text('{}')
        self.assertTrue(bm.legacy_preview(self.root)['blocked'])
        self.assertTrue(a.exists())

if __name__=='__main__':unittest.main()
