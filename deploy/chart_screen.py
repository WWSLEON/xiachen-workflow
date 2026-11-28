"""Review chart entrants against the project's selection criteria and submit selected recordings."""
import argparse
from collections import Counter, defaultdict
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import fcntl
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import unicodedata
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Asia/Shanghai")
CRITERIA = ("依据歌词、题材、受众和可复述的钩子逐歌判断。关注日常、爱情纠葛、故乡、打工、人情，"
            "表达直白、易跟唱。复核游戏 OST、偶像、独立文艺及主流明星曲目，明显符合语感的例外写明依据；"
            "同词翻唱优先主版本。歌手和歌名仅作线索，材料不足标待核。见 docs/01_工作流全说明.md 第2节。")
LABELS = {"selected":"入选", "excluded":"排除", "pending":"待核"}
STATUS = {"added":"已新增", "existing":"已在库／复用", "would_add":"可入库（预览）",
          "pending_source":"待授权正文", "missing_lyrics":"待补正文", "identity_conflict":"身份待核",
          "source_error":"来源待修复", "not_submitted":"未提交"}
TERMINAL = {"added", "existing"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
        out.write(text)
    Path(out.name).replace(path)


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", str(text or "")).strip().casefold().split())


def artist_names(text):
    return frozenset(normalized(x) for x in re.split(r"[、,，;；]", text or "") if x.strip())


def recording_key(row):
    mix = row.get("mixsongid")
    if mix and str(mix) != "0":
        return f"mix:{mix}"
    if row.get("hash"):
        return "hash:" + str(row["hash"]).upper()
    raise ValueError("候选缺少录音 ID 和 hash")


def appearances(report, day):
    result = {}
    for chart in report["charts"]:
        if not chart["complete"]:
            continue
        for row in chart["entrants"]:
            key = recording_key(row)
            candidate = result.setdefault(key, {
                "key": key, "title": row["songname"], "artist": row["artist"],
                "authors": row.get("authors") or [], "mixsongid": row.get("mixsongid"),
                "hash": (row.get("hash") or "").upper(), "audio_id": row.get("audio_id"),
                "duration_ms": int(float(row.get("duration") or 0) * 1000),
                "positions": [], "observed_date": day,
            })
            candidate["positions"].append({
                "chart_id": chart["rank_id"], "chart_name": chart["name"], "rank": row["rank"],
                "period": chart.get("issue_date"), "kind": row.get("kind"),
                "official_new": row.get("official_new"), "previous_rank": row.get("previous_rank"),
                "official_previous_rank": row.get("official_previous_rank"),
                "last_seen_issue": row.get("last_seen_issue"), "last_seen_rank": row.get("last_seen_rank"),
                "snapshot": chart.get("raw_path") or f"local_data/chart_daily/{day}/report.json",
            })
    return result


class LocalEvidence:
    def __init__(self, root):
        library = root / "data/library"
        self.selected = {}
        self.by_id, self.by_hash, self.by_name = defaultdict(list), defaultdict(list), defaultdict(list)
        self.artists = set()
        with (library / "zhongxiacheng_selection.csv").open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                names = artist_names(r["singer"])
                self.artists.update(names)
                self.selected[names, normalized(r["title"])] = r
        self.selected_hashes = defaultdict(set)
        history = root / "data/charts"
        for path in sorted(history.glob("kugou_top500_*.csv")):
            with path.open(encoding="utf-8-sig") as f:
                for r in csv.DictReader(f):
                    key = artist_names(r["artist"]), normalized(r["song"])
                    if key in self.selected and r.get("hash"):
                        self.selected_hashes[key].add(r["hash"].upper())
        for source in load(library / "library_state.json").get("source_lines", {}):
            if "酷狗" not in source and "榜" not in source:
                self.artists.add(normalized(source))
        with (library / "song_grades.jsonl").open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                artist, sep, title = r["song"].partition(" - ")
                if sep:
                    self.by_name[artist_names(artist), normalized(title)].append(r)
                if r.get("mixsongid"):
                    self.by_id[str(r["mixsongid"])].append(r)
                if r.get("hash"):
                    self.by_hash[r["hash"].upper()].append(r)
        self.library_file = library / "zhongxiacheng_lyrics_library.jsonl"

    def inspect(self, c):
        names = {normalized(a.get("author_name")) for a in c["authors"] if a.get("author_name")}
        names = frozenset(names or artist_names(c["artist"]))
        name_key = names, normalized(c["title"])
        selected = self.selected.get(name_key)
        ids = self.by_id[str(c.get("mixsongid"))] if c.get("mixsongid") else []
        hashes = self.by_hash[c["hash"]] if c["hash"] else []
        exact = [r for r in ids + hashes if not (r.get("hash") and c["hash"] and r["hash"].upper() != c["hash"])]
        conflict = bool(ids and not any(r in exact for r in ids))
        historical = self.selected_hashes.get(name_key, set())
        version_changed = bool(historical and c["hash"] and c["hash"] not in historical)
        matches = {(r["source"],r["song"]):r for r in exact + self.by_name[name_key]}
        exact_keys = {(r["source"],r["song"]) for r in exact}
        evidence = {
            "prior_selection": selected,
            "known_artist_hints": sorted(names & self.artists),
            "identity_conflict": conflict, "different_historical_recording": version_changed,
            "library_matches": [
                {"source": source, "song": song, "recording_match": key in exact_keys,
                 "line_count": r.get("line_count")} for key, r in matches.items() for source, song in [key]
            ],
        }
        if selected and not conflict and not version_changed:
            return evidence, {"decision": "selected", "reason": "项目入选表已有相同歌手及完整版本名。题材记录：" + (selected.get("tags") or "见入选表")}
        return evidence, {"decision":"pending","reason":"按本曲材料复核风格与版本。"}

    def add_excerpts(self, rows):
        wanted = {(m["source"], m["song"]) for r in rows for m in r["evidence"]["library_matches"]}
        if not wanted:
            return
        by_song = defaultdict(list)
        with self.library_file.open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                key = row["source"], row["song"]
                if key in wanted and len(by_song[key]) < 12:
                    by_song[key].append({"line_no":row["line_no"], "section":row.get("section"), "text":row["text"]})
        for r in rows:
            for m in r["evidence"]["library_matches"]:
                m["excerpt"] = by_song[m["source"],m["song"]]


def position_text(row):
    kinds = {"new":"新进", "reentry":"重回", "baseline":"基线", "moved":"在榜", "held":"留榜"}
    positions = []
    for p in row["positions"]:
        kind = kinds.get(p["kind"],p["kind"] or "")
        prior = ""
        if p.get("kind") == "reentry" and p.get("last_seen_rank"):
            prior = f'，上次记录 {p["last_seen_issue"]} 第{p["last_seen_rank"]}名'
        elif p.get("official_new") is True:
            prior = "，上期未上榜"
        elif p.get("previous_rank"):
            prior = f'，对比期第{p["previous_rank"]}名'
        positions.append(f'{p["chart_name"]} 第{p["rank"]}名（{p["period"]}，{kind}{prior}）')
    return "、".join(positions)


def markdown(report):
    lines = [f'# 酷狗上榜筛选 · {report["date"]}', ""]
    for chart in report["coverage"]:
        baseline = chart.get("comparison_issue_date") or "无"
        lines.append(f'- {chart["name"]} · 榜期 {chart.get("issue_date") or "未知"} · 对比 {baseline} · {chart.get("status") or ("完整" if chart["complete"] else "未完成")}')
        for key in ("error", "comparison_warning"):
            if chart.get(key):
                lines.append("  " + str(chart[key]))
    entries = report["entries"]
    grouped = defaultdict(list)
    for row in entries:
        for pos in row["positions"]:
            grouped[pos["kind"], pos["chart_id"]].append((pos, row))
    for kind, title in (("new", "新上榜"), ("reentry", "重回榜单")):
        lines.extend(["", f"## {title}", ""])
        for chart in report["coverage"]:
            hits = grouped[kind, chart["rank_id"]]
            heading = f'### {chart["name"]}'
            if not hits and (not chart["complete"] or chart.get("status") in ("unchanged_issue", "baseline")):
                observation = {"unchanged_issue": "榜期尚未更新", "baseline": "首次建立基线"}.get(chart.get("status"), "本榜未能完成核验")
                lines.extend([heading, "", observation, ""])
                continue
            lines.extend([f"{heading} · {len(hits)} 首", ""])
            for pos, row in sorted(hits, key=lambda pair: pair[0]["rank"]):
                status = STATUS.get(row["ingest_status"], row["ingest_status"])
                prior = ""
                if kind == "reentry" and pos.get("last_seen_rank") is not None:
                    prior = f'；上次记录 {pos["last_seen_issue"]} 第 {pos["last_seen_rank"]} 名'
                lines.append(f'- 第 {pos["rank"]} 名 · {row["artist"]}《{row["title"]}》 · {LABELS[row["decision"]]} · {status}{prior}。{row["reason"]}')
            lines.append("")
    if report["backlog"]:
        lines.extend(["## 以往待办", ""])
        for row in report["backlog"]:
            status = STATUS.get(row["ingest_status"], row["ingest_status"])
            lines.append(f'- {position_text(row)} · {row["artist"]}《{row["title"]}》 · {LABELS[row["decision"]]} · {status}。{row["reason"]}')
    return "\n".join(lines) + "\n"


def screen(root, day, *, decisions=None, source_dir=None, write=False, materials=False, only=None):
    root = Path(root)
    day = date.fromisoformat(day).isoformat()
    base = root / "local_data/chart_daily"
    folder = base / day
    report = load(folder / "report.json")
    if report["date"] != day:
        raise ValueError("报告日期与目录不一致")
    current = appearances(report, day)
    refs = LocalEvidence(root)
    ledger_path = base / "screen-ledger.json"
    with (base / ".screen.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = load(ledger_path) if ledger_path.exists() else {}
        open_items = {key:r["candidate"] for key,r in ledger.items() if
                      r["decision"]=="pending" or (r["decision"]=="selected" and r["ingest_status"] not in TERMINAL)}
        active = {**open_items, **current}
        focus = set(only or ())
        if focus - active.keys():
            raise ValueError("取词指定了未列入候选的录音 " + ", ".join(sorted(focus - active.keys())))
        choices = {}
        for item in decisions or []:
            key, value, reason = item["key"], item["decision"], item["reason"].strip()
            if key not in active or value not in LABELS or not reason or key in choices:
                raise ValueError(f"无效、未知或重复的审查记录 {key}")
            choices[key] = {"decision":value,"reason":reason}
        prior_material = {}
        for previous_path in (folder / "screen.json", folder / "screen-preview.json"):
            if previous_path.exists():
                previous_report = load(previous_path)
                for old in previous_report["entries"] + previous_report["backlog"]:
                    material = old["evidence"].get("review_material")
                    if material and old["key"] in active and old["hash"] == active[old["key"]]["hash"]:
                        prior_material[old["key"]] = material
        rows = []
        for key,c in active.items():
            evidence, choice = refs.inspect(c)
            prior = ledger.get(key,{})
            previous_metadata = prior.get("candidate", {})
            same_identity = not prior or (previous_metadata.get("hash") == c["hash"] and
                            normalized(previous_metadata.get("title")) == normalized(c["title"]) and
                            artist_names(previous_metadata.get("artist")) == artist_names(c["artist"]))
            if not same_identity:
                evidence["identity_conflict"] = True
                choice = {"decision":"pending","reason":"同一录音编号的歌手、版本或哈希发生变化，须重新核实。"}
                prior = {}
            if key in prior_material:
                evidence["review_material"] = prior_material[key]
            elif prior.get("material_reference"):
                evidence["last_review_reference"] = prior["material_reference"]
            if prior and prior["decision"] != "pending":
                choice = {"decision":prior["decision"],"reason":prior["reason"]}
            elif prior and choice["decision"] == "pending":
                choice = {"decision": "pending", "reason": prior["reason"]}
            choice = choices.get(key, choice)
            previous_status = prior.get("ingest_status","not_submitted")
            if previous_status == "added" and prior["candidate"]["observed_date"] != c["observed_date"]:
                previous_status = "existing"
            rows.append({**c,"evidence":evidence,**choice,"ingest_status":previous_status,
                         "ingest_detail":prior.get("ingest_detail")})
        refs.add_excerpts(rows)
        if materials:
            from chart_lyric_ingest import review_material
            targets = [r for r in rows if r["decision"] == "pending" and (not focus or r["key"] in focus)
                       and r["evidence"].get("review_material",{}).get("status") != "ok"]
            def get_material(row):
                meta = {**row, **row["positions"][0]}
                try:
                    material = review_material(root, meta, source_dir=source_dir, fetch=True)
                except (OSError, ValueError, KeyError) as exc:
                    material = {"status": "source_error", "reason": f"{type(exc).__name__}: {exc}"}
                return {k: material[k] for k in ("status","reason","source_ref","evidence","body_sha256","lines") if k in material}
            with ThreadPoolExecutor(max_workers=3) as pool:
                for row, material in zip(targets, pool.map(get_material,targets)):
                    row["evidence"]["review_material"] = material
        requested = []
        for row in rows:
            if row["decision"] != "selected" or row["ingest_status"] in TERMINAL:
                continue
            if not row.get("mixsongid"):
                row["ingest_status"] = "identity_conflict"
                row["ingest_detail"] = {"reason": "缺少可核对的录音 ID"}
                continue
            requested.extend({**active[row["key"]], **pos} for pos in row["positions"])
        added_songs = added_lines = 0
        if requested:
            from chart_lyric_ingest import ingest
            response = ingest(root, requested, write=write, source_dir=source_dir, fetch=write)
            replies = {recording_key(item):item for item in response["results"]}
            for row in rows:
                item = replies.get(row["key"])
                if item is not None:
                    row["ingest_status"] = item["status"]
                    row["ingest_detail"] = {k:item.get(k) for k in ("reason","library_source","library_song")}
            if set(replies) != {recording_key(c) for c in requested}:
                raise RuntimeError("入库明细与提交的候选不一致，请按记录复查")
            added_songs, added_lines = response["added_songs"], response["added_lines"]
        for row in rows:
            key = row["key"]
            ledger[key] = {k:row[k] for k in ("decision","reason","ingest_status","ingest_detail")}
            material = row["evidence"].get("review_material") or row["evidence"].get("last_review_reference")
            if material:
                ledger[key]["material_reference"] = {k:v for k,v in material.items() if k != "lines"}
            previous = open_items.get(key)
            ledger[key]["candidate"] = previous if previous and previous["observed_date"] > active[key]["observed_date"] else active[key]
        coverage = [{k:c.get(k) for k in ("rank_id","name","issue_date","comparison_issue_date","status","complete","error","comparison_warning")}
                    for c in report["charts"]]
        output = {"date":day,"write":write,"criteria":CRITERIA,"coverage":coverage,
                  "entries":[r for r in rows if r["key"] in current],
                  "backlog":[r for r in rows if r["key"] not in current],
                  "added_songs":added_songs,"added_lines":added_lines}
        output["counts"] = dict(Counter(r["decision"] for r in output["entries"]))
        if write:
            save(ledger_path, ledger)
        name = "screen" if write else "screen-preview"
        save(folder / (name+".json"), output)
        save(folder / (name+".md"), markdown(output))
        return output


def main():
    p=argparse.ArgumentParser(description="审查每日酷狗新进榜和重回的歌曲")
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--date",default=datetime.now(TZ).date().isoformat())
    p.add_argument("--decisions",type=Path,help="JSON 列表，每首填写 key、decision、reason")
    p.add_argument("--source-dir",type=Path)
    p.add_argument("--materials",action="store_true",help="对待核录音读取经身份验证的可用正文，供筛选后再入库")
    p.add_argument("--only",action="append",help="限定本次读正文的录音 key，可重复")
    p.add_argument("--write",action="store_true",help="保存判定并尝试入库；默认生成预览")
    args=p.parse_args()
    result=screen(args.root,args.date,decisions=load(args.decisions) if args.decisions else None,
                  source_dir=args.source_dir,write=args.write,materials=args.materials,only=args.only)
    print(json.dumps({k:result[k] for k in ("date","write","counts","added_songs","added_lines")},ensure_ascii=False))
    print(args.root/"local_data/chart_daily"/args.date/("screen.md" if args.write else "screen-preview.md"))


if __name__ == "__main__":
    main()
