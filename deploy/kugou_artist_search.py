"""Find artist IDs and distinguish settled artists from namesakes using public metadata."""
import argparse
import json
from pathlib import Path

from kugou_client import Client, KugouError
from kugou_collect import save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('keyword')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    client = Client()
    result = []
    seen = set()
    raw_pages = []
    page = 1
    total = None
    while True:
        raw = client.search_artists(args.keyword, page=page)
        raw_pages.append(raw)
        data = raw['data']
        if total is not None and data['total'] != total:
            raise KugouError('搜索总数在分页期间变化，请重试')
        total = data['total']
        rows = data.get('lists', [])
        for row in rows:
            if row['AuthorId'] in seen:
                raise KugouError('搜索重复返回同一歌手，不报告完整结果')
            seen.add(row['AuthorId'])
            result.append({
                'artist': row['AuthorName'], 'artist_id': row['AuthorId'],
                'settled': bool(row.get('IsSettledAuthor')),
                'catalog_count': row.get('AudioCount'),
                'exact_name': row['AuthorName'] == args.keyword,
            })
        if len(result) >= total:
            break
        if not rows:
            raise KugouError('搜索分页提前结束')
        page += 1
    snapshot = {'keyword': args.keyword, 'total': total,
                'candidates': result, 'raw_pages': raw_pages,
                'selection': '候选只用于核对身份；不自动选择同名账号'}
    if args.output:
        save(args.output, snapshot)
    print(json.dumps({'keyword': args.keyword, 'total': total,
                      'candidates': result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
