"""Generic Kugou ranking discovery and paginated snapshots, without altering old CSVs."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import time
from zoneinfo import ZoneInfo

from kugou_client import Client, KugouError
from kugou_collect import save


def list_charts():
    return Client().gateway('/ocean/v6/rank/list', {'plat': 2, 'withsong': 0, 'parentid': 0})


def fetch_chart(rank_id, destination):
    client = Client()
    rows, seen = [], set()
    total = None
    page = 1
    while True:
        raw = client.get('https://mobileservice.kugou.com/api/v3/rank/song',
                         {'rankid': rank_id, 'page': page, 'pagesize': 100})
        data = raw['data']
        if total is not None and total != data['total']:
            raise KugouError('榜单总数在分页期间变化')
        total = data['total']
        items = data.get('info', [])
        signature = tuple((s.get('album_audio_id'), s.get('hash')) for s in items)
        if signature in seen and items:
            raise KugouError('接口重复返回同一页，榜单可能不支持此接口')
        seen.add(signature)
        save(destination / 'pages' / f'{page:04}.json', raw)
        rows.extend(items)
        if len(rows) >= total or not items:
            break
        page += 1
        time.sleep(.2)
    if len(rows) != total:
        raise KugouError(f'榜单分页不完整：{len(rows)}/{total}')
    # Page order should represent a single chart issue.
    issues = {r.get('rank_id_publish_date') for r in rows if r.get('rank_id_publish_date')}
    if len(issues) > 1:
        raise KugouError('榜单分页出现多期数据，禁止标为完整')
    save(destination / 'songs.json', rows)
    summary = {'rank_id': rank_id, 'fetched_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
               'reported_total': total, 'rows': len(rows), 'pages': page,
               'issue_dates': sorted(issues), 'complete': True}
    save(destination / 'summary.json', summary)
    return summary
