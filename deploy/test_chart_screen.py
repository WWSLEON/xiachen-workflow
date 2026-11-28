"""Small offline regression tests for chart classification, backfill and mixed chart periods."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chart_screen import screen


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lib = self.root / "data/library"
        self.lib.mkdir(parents=True)
        (self.lib/"library_state.json").write_text('{"source_lines":{"歌手甲":5}}')
        (self.lib/"zhongxiacheng_selection.csv").write_text("rank,title,singer,tags,lyrics_ok\n1,老歌,歌手甲,家乡,yes\n")
        (self.lib/"zhongxiacheng_lyrics_library.jsonl").touch()
        (self.lib/"song_grades.jsonl").touch()

    def day(self, day, one, two):
        folder = self.root / "local_data/chart_daily" / day
        folder.mkdir(parents=True)
        charts = []
        for chart_id, tuples in [(8888, one),(6666,two)]:
            rows = [{"mixsongid":i,"songname":title,"artist":artist,"hash":str(i)*5,"duration":218,
                     "rank":rank,"kind":"new","official_new":True} for rank,(i,title,artist) in enumerate(tuples,1)]
            charts.append({"rank_id":chart_id,"name":str(chart_id),"issue_date":day,"complete":True,"entrants":rows})
        (folder/"report.json").write_text(json.dumps({"date":day,"charts":charts}))

    def fake(self, status):
        def ingester(root, candidates, **kwargs):
            return {"results":[dict(row,status=status,reason="已验证") for row in candidates],
                    "added_songs":int(status=="added"),"added_lines":4 if status=="added" else 0}
        return ingester

    def test_two_chart_recording_and_retries(self):
        day = "2026-11-24"
        selected, new, another = (100,"老歌","歌手甲"),(200,"新歌","歌手甲"),(300,"待看","新人甲")
        self.day(day, [selected,new], [selected,another])
        with patch('chart_lyric_ingest.ingest',side_effect=self.fake('pending_source')) as ingester:
            out = screen(self.root, day, write=True)
        self.assertEqual(out["counts"],{"selected":1,"pending":2})
        self.assertEqual(len(ingester.call_args.args[1]),2)
        self.assertEqual(len(out["entries"][0]["positions"]),2)
        self.assertEqual(out["entries"][2]["evidence"]["known_artist_hints"],[])
        self.day("2026-11-25", [], [])
        decisions = [{"key":"mix:200","decision":"excluded","reason":"依据正文审核"}]
        with patch('chart_lyric_ingest.ingest',side_effect=self.fake('added')):
            out = screen(self.root,"2026-11-25",write=True,decisions=decisions)
        self.assertEqual({r["key"]:r["ingest_status"] for r in out["backlog"]}["mix:100"],"added")
        self.day("2026-11-26",[selected],[])
        with patch('chart_lyric_ingest.ingest') as ingest:
            next_run = screen(self.root,"2026-11-26",write=True)
        ingest.assert_not_called()
        self.assertEqual(next_run["entries"][0]["ingest_status"],"existing")
        self.assertEqual([x["key"] for x in next_run["backlog"]],["mix:300"])

    def test_preview_material_then_agent_decision_preserves_evidence(self):
        self.day("2026-11-27",[(99,"歌","人")],[])
        material = {"status":"ok","lines":["正文样例"],"source_ref":"local/example"}
        with patch('chart_lyric_ingest.review_material',return_value=material):
            screen(self.root,"2026-11-27",materials=True,only=["mix:99"])
        self.assertFalse((self.root/"local_data/chart_daily/screen-ledger.json").exists())
        with patch('chart_lyric_ingest.ingest',side_effect=self.fake('existing')):
            applied = screen(self.root,"2026-11-27",write=True,decisions=[
                {"key":"mix:99","decision":"selected","reason":"通读样例后入选"}])
        self.assertEqual(applied["entries"][0]["evidence"]["review_material"]["source_ref"],"local/example")
        self.assertEqual(applied["entries"][0]["ingest_status"],"existing")


if __name__=="__main__":
    unittest.main()
