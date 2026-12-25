"""Exercise the real release shell scripts with a simulated Docker command."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import skipUnless
from django.test import SimpleTestCase

GIT_BASH=Path('C:/Program Files/Git/bin/bash.exe')
SHELL=str(GIT_BASH) if GIT_BASH.exists() else shutil.which('sh')
ROOT=Path(__file__).resolve().parents[2]

@skipUnless(SHELL,'Shell is required for release orchestration checks.')
class ReleaseGateTests(SimpleTestCase):
    def scenario(self,stage):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'deploy').mkdir();(root/'bin').mkdir()
            for name in ['update.sh','test.sh']:
                shutil.copyfile(ROOT/'deploy'/name,root/'deploy'/name)
            original='services:\n  web:\n    image: mesai:existing\n'
            (root/'compose.release.yaml').write_text(original,encoding='utf-8')
            (root/'deploy/backup.sh').write_text('#!/bin/sh\necho backup >> "$TEST_LOG"\n',encoding='utf-8')
            (root/'deploy/rollback.sh').write_text('#!/bin/sh\necho rollback >> "$TEST_LOG"\n',encoding='utf-8')
            lock=root/'bin/flock';lock.write_text('#!/bin/sh\nexit 0\n',encoding='utf-8');lock.chmod(0o755)
            fake=root/'bin/docker'
            fake.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$TEST_LOG"
case "$*" in
 *"ps -q web"*) echo running-container;;
 inspect*) echo previous-image;;
 *"run --rm --no-deps frontend"*) [ "$FAIL_STAGE" != frontend ] || exit 31;;
 *"run --rm tests"*) [ "$FAIL_STAGE" != backend ] || exit 32;;
esac
exit 0
''',encoding='utf-8');fake.chmod(0o755)
            env=os.environ|dict(PATH=str(root/'bin')+os.pathsep+os.environ['PATH'],TEST_LOG='commands.log',FAIL_STAGE=stage)
            result=subprocess.run([SHELL,'deploy/update.sh'],cwd=root,env=env,capture_output=True,text=True,timeout=30)
            trace=(root/'commands.log').read_text(encoding='utf-8') if (root/'commands.log').exists() else ''
            if stage:
                self.assertNotEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertNotIn('backup\n',trace)
                self.assertNotIn(' up -d ',trace)
                self.assertEqual((root/'compose.release.yaml').read_text(encoding='utf-8'),original)
                self.assertFalse((root/'var-release/previous-image').exists())
            else:
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertLess(trace.index('run --rm tests'),trace.index('backup\n'))
                self.assertLess(trace.index('backup\n'),trace.index(' up -d '))
                self.assertNotIn('rollback\n',trace)
            self.assertIn(' down --volumes --remove-orphans',trace)
            self.assertTrue(all('mesai-check-' in line for line in trace.splitlines() if 'down --volumes' in line))
    def test_frontend_failure_leaves_running_release_untouched(self):self.scenario('frontend')
    def test_backend_failure_leaves_running_release_untouched(self):self.scenario('backend')
    def test_passed_checks_allow_backup_then_release(self):self.scenario('')

    def test_release_runner_refuses_a_non_test_database(self):
        with tempfile.TemporaryDirectory() as folder:
            env=os.environ|dict(DJANGO_ENV='development',DATABASE_URL='',DATA_DIR=folder,DJANGO_SECRET_KEY='isolated-test-secret-key-not-used-in-production-1234567890')
            result=subprocess.run([sys.executable,'deploy/check_release.py'],cwd=ROOT,env=env,capture_output=True,text=True,timeout=20)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('test veritaban',result.stderr)
            self.assertFalse((Path(folder)/'db.sqlite3').exists())
