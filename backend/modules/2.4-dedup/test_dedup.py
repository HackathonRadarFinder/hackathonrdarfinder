"""Standalone regression tests for Module 2.4 dedup.py, integrate_pipeline.py, and master_db.py."""
import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

_MODULE_DIR = Path(__file__).resolve().parent
if str(_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(_MODULE_DIR))

import dedup  # noqa: E402
from dedup import (  # noqa: E402
    cluster,
    compare,
    edition_markers,
    has_edition_conflict,
    map_record,
    merge_group,
    normalize_link,
)
from integrate_pipeline import run_pipeline  # noqa: E402
from master_db import save_master  # noqa: E402


class StandaloneDedupTests(unittest.TestCase):
    def test_edition_markers_extracts_years_versions_and_seasons(self):
        self.assertEqual(edition_markers("Plain AI Hackathon"), {})
        markers = edition_markers("HackFest v2.0 Spring 2026")
        self.assertEqual(markers["years"], {"2026"})
        self.assertEqual(markers["versions"], {"2.0"})
        self.assertEqual(markers["seasons"], {"spring"})
        self.assertEqual(edition_markers("Buildathon Autumn 2026")["seasons"], {"fall"})
        self.assertEqual(edition_markers("CodeSprint 3rd Edition")["versions"], {"3.0"})

    def test_edition_boundary_guards_run_before_url_and_source_id(self):
        # Different years with identical URL and (source, source_id) must never merge.
        a = {
            "source": "unstop",
            "source_id": "annual-1",
            "url": "https://unstop.com/hackathons/annual-hack",
            "registration_link": "https://example.test/register",
            "title": "Annual Hack 2026",
            "organizer": "Tech Club",
            "start_date": "2026-05-10",
            "location": "Bengaluru",
        }
        b = {
            "source": "unstop",
            "source_id": "annual-1",
            "url": "https://unstop.com/hackathons/annual-hack",
            "registration_link": "https://example.test/register",
            "title": "Annual Hack 2027",
            "organizer": "Tech Club",
            "start_date": "2026-05-10",
            "location": "Bengaluru",
        }
        self.assertTrue(has_edition_conflict(a, b))
        self.assertEqual(compare(a, b)[0], "not_duplicate")

        # Different version numbers (2.0 vs 3.0) with identical URL must never merge.
        v2 = {**a, "title": "HackFest 2.0", "start_date": "2026-05-10"}
        v3 = {**a, "title": "HackFest 3.0", "start_date": "2026-05-10"}
        self.assertTrue(has_edition_conflict(v2, v3))
        self.assertEqual(compare(v2, v3)[0], "not_duplicate")

        # Different seasons (Spring vs Fall) with identical URL must never merge.
        spring = {**a, "title": "Campus Hack Spring", "start_date": "2026-05-10"}
        fall = {**a, "title": "Campus Hack Fall", "start_date": "2026-05-10"}
        self.assertTrue(has_edition_conflict(spring, fall))
        self.assertEqual(compare(spring, fall)[0], "not_duplicate")

        # Dates > 7 days apart with identical URL must never merge.
        early = {**a, "title": "Campus Hack", "start_date": "2026-05-01"}
        late = {**a, "title": "Campus Hack", "start_date": "2026-05-20"}
        self.assertTrue(has_edition_conflict(early, late))
        self.assertEqual(compare(early, late)[0], "not_duplicate")

    def test_multi_key_matching_levels(self):
        # Level 1: exact normalized canonical URL (source_url / url)
        a = {
            "source": "unstop",
            "source_id": "u-1",
            "url": "https://www.unstop.com/hackathons/ai-sprint/?utm_source=feed",
            "title": "AI Sprint",
            "organizer": "Club A",
            "start_date": "2026-09-01",
            "location": "Online",
        }
        b = {
            "source": "devfolio",
            "source_id": "d-2",
            "source_url": "http://unstop.com/hackathons/ai-sprint",
            "title": "AI Sprint India",
            "organizer": "Club B",
            "start_date": "2026-09-02",
            "location": "Online",
        }
        label, reason, score = compare(a, b)
        self.assertEqual(label, "duplicate")
        self.assertIn("L1", reason)
        self.assertEqual(score, 100)

        # Level 1: exact normalized registration link
        reg_a = {
            "title": "Open Build",
            "registration_url": "https://apply.example.test/form/?fbclid=abc",
            "start_date": "2026-09-10",
        }
        reg_b = {
            "title": "Open Buildathon",
            "registration_link": "https://www.apply.example.test/form",
            "start_date": "2026-09-11",
        }
        self.assertEqual(compare(reg_a, reg_b)[0], "duplicate")

        # Level 1a: exact (source, source_id) when URL hosts do not conflict
        sid_a = {
            "source": "devfolio",
            "source_id": "df-77",
            "url": "https://devfolio.co/hack-one",
            "title": "Hack One",
            "start_date": "2026-10-01",
        }
        sid_b = {
            "source": "devfolio",
            "source_id": "df-77",
            "url": "https://devfolio.co/hack-one-updated",
            "title": "Hack One Updated",
            "start_date": "2026-10-01",
        }
        label, reason, _ = compare(sid_a, sid_b)
        self.assertEqual(label, "duplicate")
        self.assertIn("L1a", reason)

        # Level 1a must NOT merge when URL hosts conflict
        sid_conflict = {**sid_b, "url": "https://unstop.com/hack-one"}
        self.assertNotEqual(compare(sid_a, sid_conflict)[0], "duplicate")

        # Level 1b: matching numeric trailing ID on the same host with title similarity >= 60
        num_a = {
            "url": "https://unstop.com/hackathons/ai-challenge-1752595",
            "title": "AI Challenge",
            "start_date": "2026-10-05",
        }
        num_b = {
            "url": "https://unstop.com/competitions/ai-challenge-1752595",
            "title": "AI Challenge 2026",
            "start_date": "2026-10-06",
        }
        label, reason, _ = compare(num_a, num_b)
        self.assertEqual(label, "duplicate")
        self.assertIn("L1b", reason)

        # Level 2: normalized title + organizer + start date + location
        l2_a = {
            "title": "ML Hack",
            "organizer": "IIT Delhi",
            "start_date": "2026-11-10",
            "location": "New Delhi",
            "url": "https://unstop.com/h/ml-hack",
        }
        l2_b = {
            "title": "Machine Learning Hack",
            "organizer": "IIT Delhi",
            "start_date": "2026-11-11",
            "location": "Delhi",
            "url": "https://devfolio.co/ml-hack",
        }
        label, reason, score = compare(l2_a, l2_b)
        self.assertEqual(label, "duplicate")
        self.assertIn("L2", reason)
        self.assertGreaterEqual(score, 80)

    def test_rapidfuzz_fallback_works_without_rapidfuzz_installed(self):
        orig_rapidfuzz = sys.modules.get("rapidfuzz")
        sys.modules["rapidfuzz"] = None
        try:
            spec = importlib.util.spec_from_file_location(
                "dedup_fallback_test", _MODULE_DIR / "dedup.py"
            )
            fallback_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(fallback_mod)
            self.assertEqual(
                fallback_mod.compare(
                    {
                        "title": "ML Hack",
                        "organizer": "IIT Delhi",
                        "start_date": "2026-11-10",
                        "location": "New Delhi",
                    },
                    {
                        "title": "Machine Learning Hack",
                        "organizer": "IIT Delhi",
                        "start_date": "2026-11-11",
                        "location": "Delhi",
                    },
                )[0],
                "duplicate",
            )
        finally:
            if orig_rapidfuzz is None:
                sys.modules.pop("rapidfuzz", None)
            else:
                sys.modules["rapidfuzz"] = orig_rapidfuzz

    def test_cluster_and_pipeline_preserve_editions_and_merge_multi_key(self):
        rows = [
            map_record(
                {
                    "source": "unstop",
                    "source_id": "s-1",
                    "source_url": "https://unstop.com/hackathons/nexus-2026",
                    "title": "Nexus 2.0",
                    "organizer": "Nexus Club",
                    "start_date": "2026-10-10",
                    "location": "Hyderabad",
                },
                0,
            ),
            map_record(
                {
                    "source": "devfolio",
                    "source_id": "d-1",
                    "source_url": "https://unstop.com/hackathons/nexus-2026?utm_source=partner",
                    "title": "Nexus 2.0",
                    "organizer": "Nexus Club",
                    "start_date": "2026-10-10",
                    "location": "Hyderabad",
                },
                1,
            ),
            map_record(
                {
                    "source": "unstop",
                    "source_id": "s-1",
                    "source_url": "https://unstop.com/hackathons/nexus-2026",
                    "title": "Nexus 3.0",
                    "organizer": "Nexus Club",
                    "start_date": "2026-10-10",
                    "location": "Hyderabad",
                },
                2,
            ),
        ]
        groups, uncertain = cluster(rows)
        self.assertEqual(len(groups), 2)
        self.assertEqual(uncertain, [])
        self.assertEqual(normalize_link("https://www.Example.COM/a/?utm_source=1"), "example.com/a")

    def test_master_db_and_pipeline_idempotent_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "in"
            incoming.mkdir()
            payload = [
                {
                    "source": "unstop",
                    "source_id": "u-50",
                    "source_url": "https://unstop.com/hackathons/clean-50",
                    "title": "Clean Tech Hack 2026",
                    "organizer": "Green Lab",
                    "start_date": "2026-11-15",
                    "location": "Pune",
                    "registration_link": "https://greentech.test/apply",
                },
                {
                    "source": "devfolio",
                    "source_id": "d-50",
                    "source_url": "https://devfolio.co/clean-tech-50",
                    "title": "Clean Tech Hack 2026",
                    "organizer": "Green Lab",
                    "start_date": "2026-11-15",
                    "location": "Pune",
                    "registration_link": "https://greentech.test/apply?utm_source=devfolio",
                },
            ]
            (incoming / "valid_events.json").write_text(json.dumps(payload), encoding="utf-8")
            db_path = root / "master.db"
            out_dir = root / "out"
            first = run_pipeline(incoming, out_dir, db_path)
            second = run_pipeline(incoming, out_dir, db_path)
            self.assertEqual(first["canonical"], 1)
            self.assertEqual(second["stats"]["total"], 1)
            with closing(sqlite3.connect(db_path)) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM canonical_events").fetchone()[0], 1)

            # Direct master_db.save_master verification
            standalone_db = root / "direct.db"
            rec = map_record(payload[0], 0)
            stats = save_master([merge_group([rec], 1)], db_path=str(standalone_db))
            self.assertEqual(stats["new"], 1)


if __name__ == "__main__":
    unittest.main()
