"""Offline BGE search over consecutive passages from the current lyric library."""
import argparse
from collections import defaultdict
from contextlib import closing
import fcntl
import hashlib
from itertools import groupby
import json
from operator import itemgetter
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

import numpy as np

from bge_encoder import Encoder, MODEL_KEY

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "data/library/zhongxiacheng_lyrics_library.jsonl"
INDEX = ROOT / "local_data/lyric-tools/semantic/passages.sqlite"
SCHEMA_VERSION = "1"


def read_only(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def metadata(db):
    return dict(db.execute("SELECT key, value FROM meta"))


def snapshot(raw):
    return {"library": hashlib.sha256(raw).hexdigest(), "encoder": MODEL_KEY, "schema": SCHEMA_VERSION}


def is_current(path, expected):
    if not path.is_file():
        return False
    with closing(read_only(path)) as db:
        found = metadata(db)
    return all(found.get(k) == v for k, v in expected.items())


def collect(raw):
    groups = defaultdict(list)
    for line in raw.splitlines():
        row = json.loads(line)
        groups[row["source"], row["song"]].append(row)
    texts = {}
    locations = []
    credits = set()
    for (source, song), rows in groups.items():
        artist_field, sep, _ = song.partition(" - ")
        artists = re.split(r"[、，,／/；;]|\s+[&＆]\s+", artist_field if sep else source)
        credits.update((song, artist.strip().casefold()) for artist in artists if artist.strip())
        for section, group in groupby(rows, itemgetter("section")):
            lines = list(group)
            for start in range(0, len(lines), 4):
                block = lines[start:start + 4]
                text = "\n".join(r["text"] for r in block)
                if text.strip():
                    idx = texts.setdefault(text, len(texts))
                    locations.append((idx, source, song, section, block[0]["line_no"], block[-1]["line_no"]))
    return texts, locations, credits


def build(library=LIBRARY, index=INDEX):
    index.parent.mkdir(parents=True, exist_ok=True)
    with index.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = library.read_bytes()
        info = snapshot(raw)
        if is_current(index, info):
            with closing(read_only(index)) as db:
                return metadata(db)
        texts, locations, credits = collect(raw)
        if not texts:
            raise ValueError("主库没有可检索的片段")
        batch_size = 64
        with tempfile.TemporaryDirectory(dir=index.parent, prefix="building-") as staging:
            pending = Path(staging) / "index.sqlite"
            with closing(sqlite3.connect(pending)) as db:
                db.executescript("""
                    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                    CREATE TABLE passages(id INTEGER PRIMARY KEY, text TEXT NOT NULL, vector BLOB NOT NULL);
                    CREATE TABLE locations(id INTEGER, source TEXT, song TEXT, section TEXT, first INTEGER, last INTEGER);
                    CREATE TABLE singers(song TEXT, artist TEXT, PRIMARY KEY(song,artist));
                """)
                remaining = set(texts)
                if index.is_file():
                    with closing(read_only(index)) as previous:
                        old = metadata(previous)
                        if old.get("encoder") == MODEL_KEY and old.get("schema") == SCHEMA_VERSION:
                            def reusable_vectors():
                                for text, vector in previous.execute("SELECT text,vector FROM passages"):
                                    if text in remaining and len(vector) == 512 * 4:
                                        remaining.remove(text)
                                        yield texts[text], text, vector
                            db.executemany("INSERT INTO passages VALUES (?,?,?)", reusable_vectors())
                ordered = sorted(remaining, key=lambda text: (len(text), texts[text]))
                encoder = Encoder() if ordered else None
                print(f"复用 {len(texts) - len(remaining)} 段，新增编码 {len(remaining)} 段", file=sys.stderr)
                for offset in range(0, len(ordered), batch_size):
                    batch = ordered[offset:offset + batch_size]
                    vectors = np.asarray(encoder.encode(batch), dtype="<f4")
                    if vectors.shape != (len(batch), 512) or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=.005):
                        raise ValueError("模型返回的向量未通过维度或归一化检查")
                    db.executemany("INSERT INTO passages VALUES (?,?,?)",
                                   [(texts[t], t, v.tobytes()) for t, v in zip(batch, vectors)])
                    if offset % 1024 == 0:
                        print(f"已编码 {min(offset + len(batch), len(ordered))}/{len(ordered)}", file=sys.stderr, flush=True)
                db.executemany("INSERT INTO locations VALUES (?,?,?,?,?,?)", locations)
                db.executemany("INSERT INTO singers VALUES (?,?)", sorted(credits))
                db.executescript("""
                    CREATE INDEX location_id ON locations(id);
                    CREATE INDEX location_song ON locations(song);
                    CREATE INDEX singer_name ON singers(artist,song);
                """)
                info.update(passages=str(len(locations)), unique_texts=str(len(texts)))
                db.executemany("INSERT INTO meta VALUES (?,?)", info.items())
                db.commit()
            if snapshot(library.read_bytes()) != snapshot(raw):
                raise ValueError("建索引时主库发生变化，请重新运行 semantic build")
            pending.replace(index)
        return info


def search(query, artists, limit, library=LIBRARY, index=INDEX):
    if not query.strip():
        raise ValueError("请输入要找的情境")
    if not is_current(index, snapshot(library.read_bytes())):
        build(library, index)
    condition = ""
    names = [name.strip().casefold() for name in artists]
    if names:
        placeholders = ",".join("?" for _ in names)
        condition = f" WHERE song IN (SELECT song FROM singers WHERE artist IN ({placeholders}))"
    with closing(read_only(index)) as db:
        sql = "SELECT id,source,song,section,first,last FROM locations" + condition + " ORDER BY rowid"
        locations = {}
        for idx, *ref in db.execute(sql, names):
            locations.setdefault(idx, ref)
        if not locations:
            return []
        sql = "SELECT id,vector FROM passages"
        if names:
            sql += " WHERE id IN (SELECT id FROM locations" + condition + ")"
        ids, blobs = zip(*db.execute(sql + " ORDER BY id", names))
        matrix = np.frombuffer(b"".join(blobs), dtype="<f4").reshape(len(ids), 512)
        scores = matrix @ Encoder().encode([query], query=True)[0]
        hits = []
        for pos in np.argsort(-scores, kind="stable")[:limit]:
            idx = ids[pos]
            source, song, section, first, last = locations[idx]
            text, = db.execute("SELECT text FROM passages WHERE id=?", (idx,)).fetchone()
            hits.append(dict(source=source, song=song, section=section, first=first, last=last,
                             text=text, score=round(float(scores[pos]), 4)))
        return hits


GRADES = ("S", "A", "B", "C", "未评级")


def select_materials(candidates, limit):
    """Rank grades within a band of topical matches and reserve a chart reference."""
    if not candidates:
        return []
    # Scores are cosine similarities from the same model and query. Avoid letting
    # an unrelated graded/charting song outrank a much closer hit on metadata alone.
    cutoff = max(hit["score"] for hit in candidates) - 0.10
    eligible = [hit for hit in candidates if hit["score"] >= cutoff]
    ranked = sorted(eligible, key=lambda hit: (
        GRADES.index(hit["grade"] or "未评级"), -hit["score"],
        not hit["charts"], hit["song"], hit["source"]))
    primary = ranked[0]
    selected = [primary]
    seen = {primary["song"]}
    if limit > 1:
        companions = [hit for hit in eligible if hit["charts"] and hit["song"] not in seen]
        if companions:
            companion = max(companions, key=lambda hit: hit["score"])
            selected.append(companion)
            seen.add(companion["song"])
    companion_index = 1 if len(selected) == 2 else None
    for hit in ranked:
        if len(selected) >= limit:
            break
        if hit["song"] not in seen:
            selected.append(hit)
            seen.add(hit["song"])
    return [dict(hit, role=("当期榜单参照" if i == companion_index else
                            "分级取材兼当期榜单参照" if hit["charts"] else "分级取材"))
            for i, hit in enumerate(selected)]


def material_queries(requests, root=ROOT):
    from material_catalog import load_catalog

    if not isinstance(requests, list):
        raise ValueError("批量取材需要 JSON 数组")
    if not requests:
        return []
    for request in requests:
        if not isinstance(request, dict) or not isinstance(request.get("theme"), str) or not request["theme"].strip():
            raise ValueError("请输入要找的情境")
        if request.get("grade") is not None and request["grade"] not in GRADES:
            raise ValueError("级别须为 S、A、B、C 或未评级")
        if type(request.get("limit", 5)) is not int or request.get("limit", 5) < 1:
            raise ValueError("limit 必须为正整数")
        for key in ("songs", "artists"):
            values = request.get(key, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
                raise ValueError(f"{key} 须为非空名称组成的列表")

    library = root / LIBRARY.relative_to(ROOT)
    index = root / INDEX.relative_to(ROOT)
    if not is_current(index, snapshot(library.read_bytes())):
        build(library, index)
    catalog = load_catalog(root)
    vectors = Encoder().encode([r["theme"] for r in requests], query=True)
    with closing(read_only(index)) as db:
        idxs, blobs = zip(*db.execute("SELECT id,vector FROM passages ORDER BY id"))
        positions = {idx: pos for pos, idx in enumerate(idxs)}
        matrix = np.frombuffer(b"".join(blobs), dtype="<f4").reshape(len(idxs), 512)
        credits = defaultdict(set)
        for song, artist in db.execute("SELECT song,artist FROM singers"):
            credits[song].add(artist)
        locations = list(db.execute("SELECT source,song,id,section,first,last FROM locations ORDER BY rowid"))
        results = []
        for request, vector in zip(requests, vectors):
            scores = matrix @ vector
            artists = {v.strip().casefold() for v in request.get("artists", [])}
            songs = {v.strip() for v in request.get("songs", [])}
            grade = request.get("grade")
            best = {}
            for source, song, idx, section, first, last in locations:
                if (songs and song not in songs) or (artists and credits[song].isdisjoint(artists)):
                    continue
                key = source, song
                info = catalog.get(key, {"grade": None, "charts": []})
                if grade and (info["grade"] or "未评级") != grade:
                    continue
                score = float(scores[positions[idx]])
                if key not in best or score > best[key]["score"]:
                    best[key] = dict(source=source, song=song, id=idx, section=section,
                                     first=first, last=last, score=score, **info)
            hits = select_materials(list(best.values()), request.get("limit", 5))
            for hit in hits:
                hit["text"], = db.execute("SELECT text FROM passages WHERE id=?", (hit.pop("id"),)).fetchone()
                hit["score"] = round(hit["score"], 4)
            results.append(hits)
        return results


def main():
    cli = argparse.ArgumentParser(description="用中文描述情境，从本机歌词主库找连续片段")
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("build", help="按当前主库和模型构建或复用索引")
    find = commands.add_parser("search", help="按语义相似度查询片段")
    materials = commands.add_parser("materials", help="写词取材：按级别选贴题片段，配合当期榜单")
    for parser in (find, materials):
        parser.add_argument("query")
        parser.add_argument("--artist", action="append", default=[])
        parser.add_argument("--limit", type=int, default=5)
    materials.add_argument("--song", action="append", default=[], help="库内完整歌名，可重复指定")
    materials.add_argument("--grade", choices=GRADES)
    commands.add_parser("materials-batch", help="从标准输入读取多个创作取材任务")
    args = cli.parse_args()
    if args.action == "build":
        print(json.dumps(build(), ensure_ascii=False, indent=2))
        return
    if args.action == "materials-batch":
        print(json.dumps(material_queries(json.load(sys.stdin)), ensure_ascii=False))
        return
    if args.limit < 1:
        cli.error("--limit 必须大于零")
    if args.action == "materials":
        hits, = material_queries([dict(theme=args.query, artists=args.artist, songs=args.song,
                                       grade=args.grade, limit=args.limit)])
    else:
        hits = search(args.query, args.artist, args.limit)
    print(json.dumps(hits, ensure_ascii=False, indent=2))
    if not hits:
        sys.exit(1)


if __name__ == "__main__":
    main()
