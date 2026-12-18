#!/usr/bin/env python3
"""Read-only rolling inventory: next bufferDays * postsPerDay slots, both queues."""
import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from queue_check import check, read


# A sparse copy can omit the large font. Pin the Git blob and the renderer's
# SHA-256 together. New fonts require a full checkout before adding a pin.
FONT = 'fonts/NotoSansJP.ttf'
FONT_DIGESTS = {
    'cdd8f083c1f5928ff3361f8cda4d3fc9462cbe89':
        'c2f3b4d463500a2ddcd3849cded1fceeb9fd6d1c32e6cbecd568453ba50fc68f',
}


def inventory(repo, now, *, font_blob=None):
    settings = read(repo / 'brain/settings.json')
    state = read(repo / 'queue/state.json', {})
    held = set(read(repo / 'auto/hold.json', {'hold': []})['hold'])
    jst = ZoneInfo('Asia/Tokyo')
    now = now.astimezone(jst)
    target = settings.get('bufferDays', 3) * settings['postsPerDay']
    wanted = []
    day = now.date()
    while len(wanted) < target:
        for clock in settings['slots']:
            at = datetime.fromisoformat(f'{day}T{clock}:00').replace(tzinfo=jst)
            if at > now and len(wanted) < target:
                wanted.append(at)
        day += timedelta(days=1)
    occupied = {}
    font_on_disk = (repo / 'studio' / FONT).is_file()
    asset_cache = {}
    for root in ('queue', 'auto/queue'):
        for path in sorted((repo / root).glob('*/post.json')):
            ident = path.parent.name
            post = read(path)
            if ident in held or not (post.get('approved') or post.get('autoApprove')):
                continue
            at = datetime.fromisoformat(post['publishAt']).astimezone(jst)
            status = state.get(ident, {}).get('status', 'scheduled')
            ready = post.get('approved', False) and status == 'scheduled' and bool(post.get('media'))
            record = read(path.parent / 'render.json', {})
            scenes = path.parent / 'scenes.json'
            if scenes.exists():
                spec = read(scenes)
                engine_files = ['render-scenepalette.mjs', 'scenepalette-spec.mjs'] if spec.get('visualFormat') == 'scenepalette_v1' else ['render-prepared.mjs'] if spec.get('visualFormat') == 'prepared_v1' else ['template.html', 'render.mjs', 'spec.mjs']
                engine = '\n'.join((repo / 'studio' / f).read_text() for f in engine_files)
                if spec.get('visualFormat') == 'scenepalette_v1':
                    for name in ('assets/scenepalette/clinic-scenes.png', 'assets/scenepalette/lantern.png', FONT):
                        if name not in asset_cache:
                            asset = repo / 'studio' / name
                            if asset.is_file():
                                asset_cache[name] = hashlib.sha256(asset.read_bytes()).hexdigest()
                            else:
                                asset_cache[name] = FONT_DIGESTS.get(font_blob) if name == FONT else None
                        digest = asset_cache[name]
                        if not digest or (name == FONT and not font_on_disk and
                                          record.get('assetHashes', {}).get(name) != digest):
                            ready = False
                        engine += digest or ''
                    if not font_on_disk:
                        ready = ready and set(post.get('media', [])) <= set(record.get('files', {}))
                expected = hashlib.sha256((scenes.read_text() + engine).encode()).hexdigest()[:16]
                ready = ready and not record.get('error') and record.get('hash') == expected
            media_root = 'auto/media' if root == 'auto/queue' else 'media'
            for filename in post.get('media', []):
                video = repo / media_root / ident / filename
                ready = ready and video.is_file() and video.stat().st_size > 0
                if scenes.exists() and spec.get('visualFormat') == 'prepared_v1' and video.is_file():
                    ready = ready and hashlib.sha256(video.read_bytes()).hexdigest() == spec['prepared']['sha256']
            for filename, expected_digest in record.get('files', {}).items():
                asset = repo / media_root / ident / filename
                ready = ready and asset.is_file() and hashlib.sha256(asset.read_bytes()).hexdigest() == expected_digest
            occupied.setdefault(at, []).append({'id': ident, 'status': status, 'ready': bool(ready)})
    slots = []
    for at in wanted:
        posts = occupied.get(at, [])
        slots.append({'publishAt': at.isoformat(), 'posts': posts,
                      'missing': not posts,
                      'ready': len(posts) == 1 and posts[0]['ready'],
                      'canCreate': not posts and at >= now + timedelta(hours=settings['minHoursBeforePublish'])})
    safety = check(repo, now)
    return {'ok': safety['ok'] and all(s['ready'] for s in slots),
            'checkedAt': now.isoformat(), 'target': target,
            'fontSource': 'local' if font_on_disk else ('pinned-blob' if font_blob in FONT_DIGESTS else 'missing'),
            'readyCount': sum(s['ready'] for s in slots),
            'missingCount': sum(s['missing'] for s in slots),
            'slots': slots, 'queueCheck': safety}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path.cwd())
    ap.add_argument('--font-blob', choices=FONT_DIGESTS, help='Sparse checkout only. Pass the upstream Git blob ID of studio/fonts/NotoSansJP.ttf from the exact commit being checked.')
    ap.add_argument('--now', help='Timezone-aware ISO time for reproducible checks')
    args = ap.parse_args()
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    if now.tzinfo is None:
        ap.error('--now requires timezone')
    result = inventory(args.repo, now, font_blob=args.font_blob)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['ok'] else 1)
