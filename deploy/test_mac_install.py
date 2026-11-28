"""Check migration behavior that could lose receipts or replace active state."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import mac_install


class LocalInstallTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name) / "user's home"
        self.home.mkdir()
        self.base = self.home / 'Library/Application Support/XiachenWorkflow'

    def test_reuses_live_database_across_new_releases(self):
        previous = self.base / 'releases/previous'
        state = previous / 'local_data'
        state.mkdir(parents=True)
        db = sqlite3.connect(state / 'jobs.sqlite')
        self.addCleanup(db.close)
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE receipt (id TEXT)')
        db.execute("INSERT INTO receipt VALUES ('existing-id')")
        db.commit()
        first = self.base / 'releases/new'
        first.mkdir()
        mac_install.link_runtime(first, self.base, previous, self.home)
        db.execute("INSERT INTO receipt VALUES ('arrived-after-install')")
        db.commit()
        second = self.base / 'releases/newer'
        second.mkdir()
        mac_install.link_runtime(second, self.base, first, self.home)
        with sqlite3.connect(second / 'local_data/jobs.sqlite') as check:
            self.assertEqual(check.execute('SELECT COUNT(*) FROM receipt').fetchone()[0], 2)
        self.assertEqual((second / 'local_data').resolve(), state.resolve())

    def test_first_install_reuses_desktop_project_state(self):
        old = self.home / 'Desktop/xiachen-local/local_data'
        old.mkdir(parents=True)
        (old / 'receipt.json').write_text('{"status":"submitted"}')
        target = self.base / 'releases/new'
        target.mkdir(parents=True)
        mac_install.link_runtime(target, self.base, None, self.home)
        self.assertEqual((target / 'local_data').resolve(), old.resolve())

    def test_install_flow_registers_skills_and_uses_quoted_launcher(self):
        source = self.home / 'input/project'
        (source / 'skills/example').mkdir(parents=True)
        (source / 'skills/example/SKILL.md').write_text('---\nname: example\n---\n')
        (source / 'local.py').write_text('# fixture\n')
        files = [p for p in source.rglob('*') if p.is_file()]
        (source / 'MIGRATION_MANIFEST.json').write_text(json.dumps({'files': [
            {'path': str(p.relative_to(source)), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in files]}))
        with ExitStack() as stack:
            stack.enter_context(patch.object(Path, 'home', return_value=self.home))
            stack.enter_context(patch.object(mac_install.sys, 'platform', 'darwin'))
            stack.enter_context(patch.object(mac_install.sys, 'argv', ['installer', '--source', str(source)]))
            stack.enter_context(patch.object(mac_install, 'prepare_certificates', return_value={}))
            stack.enter_context(patch.object(mac_install.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)))
            popen = stack.enter_context(patch.object(mac_install.subprocess, 'Popen'))
            self.assertEqual(mac_install.main(), 0)
            self.assertTrue(popen.called)
        current = self.base / 'current'
        result = json.loads((current / '本机安装结果.json').read_text())
        self.assertEqual(result['local_skills_registered'], ['example'])
        self.assertTrue((self.home / '.codex/skills/example/SKILL.md').is_file())
        launcher = self.home / 'Desktop/打开歌曲工坊.command'
        self.assertIn('factory', launcher.read_text())
        subprocess.run(['bash', '-n', str(launcher)], check=True)


if __name__ == '__main__':
    unittest.main()
