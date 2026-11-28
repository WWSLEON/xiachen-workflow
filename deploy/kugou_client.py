"""Read-only Kugou client. Protocol references: MakcRe/KuGouMusicApi (MIT).

Pinned reference: 443d4a416dd344ccf7b022b9fb932e324afc77b4.
No login, captcha solving, media downloads, or account mutations.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.error
import uuid
from pathlib import Path

UA = 'Mozilla/5.0'


class KugouError(RuntimeError):
    pass


def grade(count):
    if count is None:
        return None
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError('收藏数必须为非负整数或 None')
    if count > 500000:
        return 'S'
    if count >= 100000:
        return 'A'
    if count >= 50000:
        return 'B'
    if count >= 10000:
        return 'C'
    return None


class Client:
    def __init__(self, timeout=25):
        self.timeout = timeout
        self.mid = uuid.uuid4().hex

    def get(self, url, params=None, *, data=None, headers=None):
        if params:
            url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, data=data, headers={
            'User-Agent': UA, 'Referer': 'https://m.kugou.com/',
            **(headers or {}),
        })
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    if response.headers.get('ssa-code'):
                        raise KugouError('需要安全验证，未尝试绕过')
                    text = response.read().decode('utf-8-sig')
                break
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise
                delay = error.headers.get('Retry-After', '2')
                time.sleep(min(60, int(delay)) if delay.isdigit() else 2)
            except (urllib.error.URLError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
        text = text.replace('<!--KG_TAG_RES_START-->', '').replace('<!--KG_TAG_RES_END-->', '').strip()
        result = json.loads(text)
        error = result.get('error_code', result.get('errcode', 0))
        lyric_success = urllib.parse.urlsplit(url).hostname in ('krcs.kugou.com', 'lyrics.kugou.com') and result.get('status') == 200 and error in (200, '200')
        if result.get('status') == 0 or (error not in (0, None, '0') and not lyric_success):
            raise KugouError(f"status={result.get('status')} code={error} message={result.get('errmsg', result.get('error', ''))}")
        return result

    def gateway(self, path, params=None, data=None, headers=None):
        values = {'dfid': '-', 'mid': self.mid, 'uuid': '-', 'appid': 1005,
                  'clientver': 20489, 'clienttime': int(time.time()), **(params or {})}
        body = json.dumps(data, separators=(',', ':'), ensure_ascii=False) if data is not None else ''
        # Public client protocol signature; not an account credential.
        salt = 'OIlwieks28dk2k092lksi2UIkp'
        material = ''.join(f'{key}={values[key]}' for key in sorted(values))
        values['signature'] = hashlib.md5((salt + material + body + salt).encode()).hexdigest()
        return self.get('https://gateway.kugou.com' + path, values,
                        data=body.encode() if data is not None else None,
                        headers={'User-Agent': 'Android15-1070-11083-46-0-DiscoveryDRADProtocol-wifi',
                                 'Content-Type': 'application/json', 'mid': self.mid,
                                 'dfid': '-', 'clienttime': str(values['clienttime']), **(headers or {})})

    def favorites(self, ids):
        return self.gateway('/count/v1/audio/mget_collect', {'mixsongids': ','.join(map(str, ids))})

    def search_artists(self, keyword, page=1, pagesize=30):
        """Public author search; legacy singer search misses some current artists."""
        return self.gateway('/v1/search/author', {
            'albumhide': 0, 'iscorrection': 1, 'keyword': keyword,
            'nocollect': 0, 'page': page, 'pagesize': pagesize,
            'platform': 'AndroidFilter',
        }, headers={'x-router': 'complexsearch.kugou.com'})

    def artist_page(self, artist_id, page=1, pagesize=100):
        return self.gateway('/openapi/kmr/v2/audio_group/author', {
            'author_id': artist_id, 'area_code': 'all', 'sort': 2, 'page': page,
            'pagesize': pagesize, 'replace_api_version': 1, 'mvdata_need': 1,
            'show_audio_honor': 1, 'show_audio_tag': 1, 'replace_need': 1,
        }, headers={'kg-tid': '36'})
