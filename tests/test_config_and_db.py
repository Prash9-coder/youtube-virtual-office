"""Tests for OfficeConfig and OfficeDatabase persistence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from virtual_office.config import OfficeConfig
from virtual_office.db import OfficeDatabase
from virtual_office.models import CourseProject, ModulePlan, SceneSpec


class TestConfigAndDB(unittest.TestCase):
    def test_db_crud_and_desks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = OfficeConfig(project_root=Path(tmp), workspace_dir=Path(tmp) / "ws")
            cfg.ensure_dirs()
            db = OfficeDatabase(cfg.db_path)
            try:
                desks = db.list_desks()
                self.assertEqual(len(desks), 5)
                self.assertEqual([d["agent_id"] for d in desks], [
                    "strategist", "tutor", "cameraman", "editor", "channel_manager"
                ])

                course = CourseProject(
                    course_id="course_test1",
                    topic="AsyncIO",
                    title="AsyncIO Masterclass",
                    subtitle="Deep Dive",
                    language="tenglish",
                    niche="Python",
                    target_minutes=18,
                    modules=[
                        ModulePlan(
                            module_index=1,
                            title="Module 1",
                            learning_objective="Event loop",
                            target_minutes=4.0,
                            scenes=[
                                SceneSpec(
                                    scene_id="course_test1_m1_s1",
                                    module_index=1,
                                    scene_index=1,
                                    title="Intro",
                                    visual_type="title_card",
                                    language="tenglish",
                                    narration_script="Hello",
                                )
                            ],
                        )
                    ],
                )
                db.save_course(course)
                loaded = db.get_course("course_test1")
                self.assertIsNotNone(loaded)
                assert loaded is not None
                self.assertEqual(loaded.title, "AsyncIO Masterclass")
                self.assertEqual(len(loaded.modules), 1)

                db.set_setting("default_language", "te")
                self.assertEqual(db.get_all_settings()["default_language"], "te")

                db.update_desk("tutor", "working", "Testing code", 55, "OK")
                tutor_desk = next(d for d in db.list_desks() if d["agent_id"] == "tutor")
                self.assertEqual(tutor_desk["status"], "working")
                self.assertEqual(tutor_desk["progress_pct"], 55)

                self.assertTrue(db.delete_course("course_test1"))
                self.assertIsNone(db.get_course("course_test1"))
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
