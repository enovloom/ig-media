"""Check the real PowerShell publisher against a local bare Git repo and a fake Instagram."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

CLOUD = Path(__file__).resolve().parents[1]
MOCK = r"""
$ErrorActionPreference='Stop'
function global:Invoke-WebRequest { return @{StatusCode=200} }
function global:Invoke-RestMethod {
  param($Uri,$Method='Get',$Headers,$ContentType,$Body)
  if ($Uri -match 'fields=username') { return @{username=$env:TEST_ACCOUNT} }
  if ($Uri -match 'fields=status_code') { return @{status_code='FINISHED'} }
  if ($Uri -match 'fields=permalink') { return @{permalink='https://example.invalid/first'} }
  if ($Method -ne 'Post') { throw 'Unexpected request' }
  if ($Uri -match '/media_publish$') {
    'publish' | Add-Content $env:TEST_LOG
    if ($env:TEST_CRASH) { throw 'Lost response' }
    return @{id='published-id'}
  }
  return @{id='container-id'}
}
& ./cloud/publish.ps1
"""

def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, text=True).strip()

def save(root, name, data):
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data), encoding='utf-8')

class LedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.origin, self.first, self.waiting = [base / d for d in ('origin', 'first', 'waiting')]
        self.log = base / 'publish.log'
        git(base, 'init', '-q', '--bare', '-b', 'main', 'origin')
        git(base, 'init', '-q', '-b', 'main', 'first')
        git(self.first, 'remote', 'add', 'origin', str(self.origin))
        save(self.first, 'cloud/config.json', dict(igUserId='test', pagesBaseUrl='https://example.invalid', lateLimitHours=12))
        for name in ('publish.ps1', 'publication-ledger.ps1'):
            shutil.copyfile(CLOUD / name, self.first / 'cloud' / name)
        save(self.first, 'queue/state.json', {})
        save(self.first, 'auto/stories/state.json', {})
        save(self.first, 'brain/settings.json', dict(postsPerDay=2, paused=False))
        save(self.first, 'auto/hold.json', dict(hold=[]))
        save(self.first, 'auto/queue/post/post.json', dict(publishAt=datetime.now(timezone.utc).isoformat(),
             approved=True, media=['clip.mp4'], type='reel', captionFile='caption.txt'))
        (self.first / 'auto/queue/post/caption.txt').write_text('test')
        git(self.first, 'add', '.')
        git(self.first, '-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture')
        git(self.first, 'push', '-q', 'origin', 'main')
        git(base, 'clone', '-q', '--depth=1', self.origin.as_uri(), 'waiting')

    def publish(self, root, success=True, **extra):
        env = dict(os.environ, GITHUB_ACTIONS='true', GITHUB_WORKFLOW='autopost', GITHUB_REF='refs/heads/main',
                   IG_PAGE_TOKEN='mock', TEST_LOG=str(self.log), AUTOPOST_DRY_RUN='', TEST_ACCOUNT='enovloom')
        env.update(extra)
        result = subprocess.run(['pwsh','-NoProfile','-NonInteractive','-Command',MOCK], env=env, cwd=root,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return result.stdout

    def status(self):
        return json.loads(git(self.origin, 'show', 'main:queue/state.json'))['post']['status']

    def test_stale_waiter_after_publish(self):
        self.publish(self.first)
        self.assertEqual(self.status(), 'published')
        self.publish(self.waiting)
        self.assertEqual(self.log.read_text().splitlines(), ['publish'])

    def test_lost_response_never_resends(self):
        self.publish(self.first, False, TEST_CRASH='1')
        self.assertEqual(self.status(), 'publishing')
        self.publish(self.waiting)
        self.assertEqual(self.log.read_text().splitlines(), ['publish'])

    def test_claim_rejected(self):
        hook = self.origin / 'hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o700)
        self.assertIn("pre-receive hook declined", self.publish(self.first, False))
        self.assertFalse(self.log.exists())

    def test_feed_and_story_have_independent_claims(self):
        for name, kind in (('story', 'story'), ('held', 'reel')):
            q = 'auto/stories/queue' if kind == 'story' else 'auto/queue'
            save(self.first, f'{q}/{name}/post.json', dict(publishAt=datetime.now(timezone.utc).isoformat(),
                 approved=True, media=['asset.jpg'], type=kind, captionFile='caption.txt'))
            (self.first / q / name / 'caption.txt').write_text('test')
        save(self.first, 'auto/hold.json', dict(hold=['held']))
        git(self.first, 'add', 'auto')
        git(self.first, '-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','story and hold')
        git(self.first, 'push', '-q', 'origin', 'main')
        self.publish(self.first)
        self.publish(self.waiting)
        self.assertEqual(self.status(), 'published')
        self.assertEqual(json.loads(git(self.origin,'show','main:auto/stories/state.json'))['story']['status'], 'published')
        self.assertEqual(self.log.read_text().splitlines(), ['publish','publish'])

    def test_paused_after_queued_and_wrong_account(self):
        self.publish(self.waiting, False, TEST_ACCOUNT='other')
        save(self.first, 'brain/settings.json', dict(postsPerDay=2, paused=True))
        git(self.first, '-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qam','pause')
        git(self.first, 'push', '-q', 'origin', 'main')
        self.assertIn('Posting paused', self.publish(self.waiting))
        self.assertFalse(self.log.exists())

if __name__ == '__main__':
    unittest.main()
