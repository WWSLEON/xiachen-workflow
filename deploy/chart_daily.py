"""Archive Kugou's two daily song charts, then compare complete published issues."""
import argparse
import fcntl
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4
from zoneinfo import ZoneInfo

from kugou_client import Client, KugouError

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / 'local_data/chart_daily'
TZ = ZoneInfo('Asia/Shanghai')
CHARTS = {8888: ('TOP500', 500), 6666: ('飙升榜', 100)}
SONGS_URL = 'https://mobileservice.kugou.com/api/v3/rank/song'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf-8', delete=False) as file:
        json.dump(data, file, ensure_ascii=False, separators=(',', ':'))
        file.write('\n')
    os.replace(file.name, path)


def directory_records(obj):
    if isinstance(obj, dict):
        if obj.get('rankid') and obj.get('rankname'):
            yield obj
        for value in obj.values():
            yield from directory_records(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from directory_records(item)


def download(client, rid, cid, dest):
    rows = []
    total = CHARTS[rid][1]
    for page in range(1, (total + 99) // 100 + 1):
        data = client.get(SONGS_URL, {'rankid': rid, 'rank_cid': cid, 'page': page, 'pagesize': 100})
        save(dest / 'pages' / f'{page:04}.json', data)
        payload = data['data']
        if int(payload['total']) != total or len(payload['info']) != min(100, total - len(rows)):
            raise KugouError(f'榜单总数或第{page}页长度异常')
        rows.extend(payload['info'])
    snapshot = normalize(rid, rows, cid, dest)
    save(dest / 'songs.json', rows)
    save(dest / 'summary.json', {'rank_id': rid, 'complete': True, 'rows': total,
        'reported_total': total, 'pages': page, 'issue_dates': [snapshot['published_at']],
        'fetched_at': datetime.now(TZ).isoformat()})
    return snapshot


def normalize(rid, rows, cid, location):
    total = CHARTS[rid][1]
    ranks = [int(s['sort']) for s in rows]
    if len(rows) != total or min(ranks,default=0) < 1 or ranks != sorted(ranks):
        raise KugouError('实收条数或官方名次顺序不符')
    issue_info = {(int(s['rank_cid']), int(s['issue']), s['rank_id_publish_date']) for s in rows}
    if len(issue_info) != 1:
        raise KugouError('同一榜单混入其他榜期')
    actual_cid, issue, published = issue_info.pop()
    if actual_cid <= 0 or actual_cid != cid:
        raise KugouError('返回榜期与请求不符')
    songs = []
    ids = set()
    for item in rows:
        songid = int(item['album_audio_id'])
        if songid <= 0 or songid in ids:
            raise KugouError('录音 ID 缺失或重复')
        ids.add(songid)
        official_rank = item.get('last_sort')
        name = item['songname']
        authors = [{'author_id': a.get('author_id'), 'author_name': a['author_name']}
                   for a in item.get('authors', []) if a.get('author_name')]
        filename = item.get('filename') or name
        artist = '、'.join(a['author_name'] for a in authors) or filename.partition(' - ')[0]
        songs.append({'mixsongid': songid, 'audio_id': item.get('audio_id'), 'hash': item.get('hash'),
                      'songname': name, 'artist': artist, 'authors': authors, 'filename': filename,
                      'duration': item.get('duration'), 'rank': int(item['sort']),
                      'official_previous_rank': int(official_rank) if official_rank is not None else None})
    return {'rank_id': rid, 'name': CHARTS[rid][0], 'rank_cid': cid, 'issue': issue,
            'issue_date': datetime.fromisoformat(published).date().isoformat(), 'published_at': published,
            'rank_positions_missing': sorted(set(range(1, ranks[-1]+1))-set(ranks)),
            'raw_path': str(location.resolve()), 'songs': songs}


def read_capture(rid, dest, cid=None):
    summary = read(dest / 'summary.json')
    if (not summary.get('complete') or int(summary['rank_id']) != rid
            or int(summary['reported_total']) != CHARTS[rid][1]):
        raise KugouError('快照完成记录与官方榜规格不符')
    rows = read(dest / 'songs.json')
    pages = sorted((dest / 'pages').glob('*.json'))
    if len(pages) != int(summary['pages']) or [row for path in pages for row in read(path)['data']['info']] != rows:
        raise KugouError('保存的原页与完整快照不符')
    return normalize(rid, rows, int(rows[0]['rank_cid']) if cid is None else cid, dest)


def previous_archive(client, snap, run_dir):
    rid, current = snap['rank_id'], snap['rank_cid']
    url = f'https://pc.service.kugou.com/yueku/v9/rank/home/1-{rid}.html'
    with urllib.request.urlopen(url, timeout=18) as response:
        if response.headers.get('ssa-code'):
            raise KugouError('官方归档页面要求安全验证')
        html = response.read().decode('utf-8')
    listing = run_dir / f'{rid}-official-issues.html'
    listing.write_text(html, encoding='utf-8')
    ids = list(dict.fromkeys(int(x) for x in re.findall(fr'/rank/home/1-{rid}-(\d+)\.html"\s+title=', html)))
    if current not in ids or ids.index(current) + 1 >= len(ids):
        raise KugouError('未找到官方列出的相邻上一榜期')
    cid = ids[ids.index(current)+1]
    dest = run_dir / f'archive-{rid}-{cid}'
    prev = read_capture(rid, dest, cid) if (dest/'summary.json').exists() else download(client, rid, cid, dest)
    delta = date.fromisoformat(snap['issue_date']) - date.fromisoformat(prev['issue_date'])
    if delta.days != 1:
        raise KugouError('官方历史返回的日期不是前一日榜期')
    return prev


def compare(snapshot, previous, seen):
    prev = {s['mixsongid']: s for s in previous['songs']} if previous else {}
    previous_date = previous['issue_date'] if previous else None
    gap = (date.fromisoformat(snapshot['issue_date']) - date.fromisoformat(previous_date)).days if previous else None
    songs, changes, entrants = [], [], []
    published_ranks = [s['official_previous_rank'] for s in snapshot['songs']]
    usable_official = any(n is not None and n > 0 for n in published_ranks)
    ids = set()
    for song in snapshot['songs']:
        sid = song['mixsongid']
        ids.add(sid)
        old = prev.get(sid)
        last_seen = seen.get(sid)
        official = song['official_previous_rank']
        if not previous:
            kind = 'baseline'
        elif gap > 1 and usable_official and official == 0:
            # A recording can leave and return between two local observations.
            kind = 'reentry' if last_seen or old else 'new'
        elif old:
            kind = 'held' if old['rank'] == song['rank'] else 'moved'
        else:
            kind = 'reentry' if last_seen else 'new'
        row = dict(song, kind=kind, previous_rank=old['rank'] if old else None,
                   official_new=official == 0 if official is not None else None,
                   last_seen_issue=last_seen[0] if last_seen else None,
                   last_seen_rank=last_seen[1] if last_seen else None)
        songs.append(row)
        if kind not in ('held','baseline'):
            changes.append(row)
        if previous and ((gap == 1 and old is None) or (gap > 1 and usable_official and official == 0)):
            entrants.append(row)
    for sid, old in prev.items():
        if sid not in ids:
            changes.append(dict(old, kind='dropped', rank=None, previous_rank=old['rank'],
                                official_previous_rank=None, official_new=None,
                                last_seen_issue=previous_date, last_seen_rank=old['rank']))
    mismatches = None if gap != 1 else sum(
        (row['previous_rank'] or 0) != row['official_previous_rank'] for row in songs
        if row['official_previous_rank'] is not None)
    return {**{k:v for k,v in snapshot.items() if k!='songs'}, 'complete': True,
            'status': ('baseline' if not previous else 'compared' if gap == 1 else 'compared_with_gap'),
            'comparison_issue_date': previous_date, 'gap_days': max(gap-1,0) if gap is not None else None,
            'official_previous_rank_mismatches': mismatches,
            'entrant_basis': ('none_first_baseline' if not previous else 'adjacent_membership' if gap==1 else 'official_previous_rank_zero' if usable_official else 'official_previous_ranks_unconfirmed'),
            'songs': songs, 'changes': changes, 'entrants': entrants}


def history_file(rid, snap):
    return STORE/'history'/str(rid)/f"{snap['issue_date']}-{snap['rank_cid']}.json"


def seed_history(rid):
    dest = STORE/'history'/str(rid)
    if any(dest.glob('*.json')):
        return
    if rid == 8888:
        # This archived run used the TOP500 API and saved a single original 500-row page.
        p = ROOT/'data/charts/top500_20261116/kugou_top500_api.json'
        if p.exists():
            payload = read(p)['data']
            if int(payload['total']) == CHARTS[rid][1] and payload['info']:
                snap = normalize(rid, payload['info'], int(payload['info'][0]['rank_cid']), p)
                save(history_file(rid,snap), snap)
    for old in sorted((ROOT/'data/charts/snapshots').glob(f'{rid}_*')):
        if (old/'summary.json').exists() and read(old/'summary.json').get('complete'):
            snap = read_capture(rid, old)
            save(history_file(rid,snap), snap)


def first_observation(rid, cid, today):
    """Recover observation dates for issue reports created before date tracking."""
    for daily in sorted(STORE.glob('????-??-??/report.json')):
        if daily.parent.name > today:
            break
        if any(row.get('complete') and row.get('rank_id') == rid and row.get('rank_cid') == cid
               for row in read(daily)['charts']):
            return daily.parent.name
    return today


def daily_view(issue, day, raw_path):
    # A saved issue keeps its historical diff. Today's view suppresses repeat alerts.
    result = dict(issue, raw_path=raw_path)
    if issue['first_observed_on'] < day:
        result.update(status='unchanged_issue', status_message='酷狗尚未发布新一期',
                      comparison_issue_date=issue['issue_date'], gap_days=0,
                      official_previous_rank_mismatches=None, entrant_basis='same_published_issue',
                      changes=[], entrants=[], songs=[
                          dict(s, kind='held', previous_rank=s['rank']) for s in issue['songs']])
    return result


def assess(client, rid, snap, capture, day):
    path = history_file(rid, snap)
    report_path = STORE/'issues'/str(rid)/path.name
    recent = sorted(path.parent.glob('*.json'))
    if recent and read(recent[-1])['published_at'] > snap['published_at']:
        raise KugouError('返回榜期早于最近已确认的完整快照')
    first_seen = day
    if report_path.exists():
        report = read(report_path)
        if [(s['mixsongid'],s['rank']) for s in report['songs']] != [(s['mixsongid'],s['rank']) for s in snap['songs']]:
            raise KugouError('同一已保存榜期返回了不同名次或录音 ID')
        if 'first_observed_on' not in report or 'rank_positions_missing' not in report:
            if 'rank_positions_missing' not in report:
                report['rank_positions_missing'] = snap['rank_positions_missing']
            if 'first_observed_on' not in report:
                report['first_observed_on'] = first_observation(rid, snap['rank_cid'], day)
            save(report_path,report)
        first_seen = report['first_observed_on']
        if not report.get('comparison_warning'):
            return daily_view(report, day, snap['raw_path'])
    seed_history(rid)
    previous = None
    seen = {}
    for p in sorted(path.parent.glob('*.json')):
        h = read(p)
        if h['published_at'] >= snap['published_at']:
            continue
        previous = h
        for s in h['songs']:
            seen[s['mixsongid']] = (h['issue_date'],s['rank'])
    warning = None
    if previous is None or (date.fromisoformat(snap['issue_date']) - date.fromisoformat(previous['issue_date'])).days > 1:
        try:
            archive = previous_archive(client,snap,capture)
            save(history_file(rid,archive),archive)
            previous = archive
            for song in archive['songs']:
                seen[song['mixsongid']] = (archive['issue_date'],song['rank'])
        except (OSError, ValueError, KugouError, KeyError, IndexError) as error:
            warning = f'未补到相邻上一期，按已有快照比较：{error}'
    report = compare(snap,previous,seen)
    report['first_observed_on'] = first_seen
    report['comparison_warning'] = warning
    report['issue_report_path'] = str(report_path.resolve())
    save(path,snap)
    save(report_path,report)
    return daily_view(report, day, snap['raw_path'])


def run(capture=None):
    now = datetime.now(TZ)
    day = now.date().isoformat()
    capture = capture or STORE/'captures'/(now.strftime('%Y%m%dT%H%M%S')+'-'+uuid4().hex[:6])
    capture.mkdir(parents=True,exist_ok=True)
    charts = []
    client = Client()
    cert = ROOT/'local_data/runtime/mac-ca.pem'
    if cert.exists():
        os.environ.setdefault('SSL_CERT_FILE',str(cert))
    try:
        directory = capture/'directory.json'
        directory_error = None
        if not directory.exists():
            save(directory,client.gateway('/ocean/v6/rank/list',{'plat':2,'withsong':0,'parentid':0}))
        index = {int(r['rankid']):r for r in directory_records(read(directory))}
    except Exception as error:
        index = {}
        directory_error = str(error)
    for rid,(name,total) in CHARTS.items():
        try:
            if rid not in index:
                raise KugouError(directory_error or f'官方目录缺少榜单 {rid}')
            meta = index[rid]
            if meta['rankname'] != name:
                raise KugouError(f'榜名与榜单 ID 不符：{meta["rankname"]}')
            dest = capture/str(rid)
            cid = int(meta['rank_cid'])
            snap = read_capture(rid,dest,cid) if (dest/'summary.json').exists() else download(client,rid,cid,dest)
            if snap['published_at'] != meta['rank_id_publish_date']:
                raise KugouError('榜期与官方榜单目录不一致')
            charts.append(assess(client,rid,snap,capture,day))
        except Exception as error:
            charts.append({'rank_id':rid,'name':name,'complete':False,'status':'failed',
                           'error':str(error),'raw_path':str(capture),'songs':[],'changes':[],'entrants':[]})
    result = {'date':day,'timezone':'Asia/Shanghai','complete':all(c['complete'] for c in charts),
              'fetched_at':now.isoformat(),'kind_definitions': {
                  'new':'未出现在上期及本机此前已核对的该榜快照，首次观察到',
                  'reentry':'上期未在榜且该录音曾出现在更早的同榜快照',
                  'moved':'连续两次观察均在榜，名次改变','held':'连续两次观察名次相同',
                  'dropped':'仅在对比期在榜','baseline':'首次基线，不报告新上榜'},'charts':charts}
    report = STORE/day/'report.json'
    save(report,result)
    print(json.dumps({'report':str(report.resolve()),'complete':result['complete'],'charts':[
        {k:v for k,v in c.items() if k in ('rank_id','issue_date','comparison_issue_date','gap_days','status','error')}
        | {'songs':len(c['songs']),'entrants':len(c['entrants'])} for c in charts]},ensure_ascii=False))
    return 0 if result['complete'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',type=Path, help='复用已保存的本次原始快照目录')
    args = parser.parse_args()
    STORE.mkdir(parents=True, exist_ok=True)
    with (STORE/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        sys.exit(run(args.capture))
