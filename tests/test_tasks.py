import json
import random

import pytest

from src.tasks import load_tasks, draw_task


def test_supplied_bank_has_250_tasks_per_mode():
    bank = load_tasks()
    assert {mode: len(tasks) for mode, tasks in bank.items()} == {"general": 250, "ielts_task2": 250}
    assert len({task["task_id"] for tasks in bank.values() for task in tasks}) == 500


def test_deck_exhaustion_does_not_repeat_and_modes_are_independent():
    bank = load_tasks()
    remaining = []
    seen = [draw_task(bank["general"], remaining, random.Random(i))["task_id"] for i in range(250)]
    assert len(set(seen)) == 250
    assert not remaining
    assert draw_task(bank["general"], remaining)["rubric_type"] == "general"
    assert len(remaining) == 249
    assert draw_task(bank["ielts_task2"], [])["rubric_type"] == "ielts_task2"


def test_invalid_task_data_is_reported(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps({"General": ["ok"], "IELTS": [""]}), encoding="utf-8")
    with pytest.raises(ValueError, match="IELTS"):
        load_tasks(path)


def test_task_ids_survive_reordering(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps({"General": ["a", "b"], "IELTS": ["c"]}), encoding="utf-8")
    before = {t["prompt"]: t["task_id"] for t in load_tasks(path)["general"]}
    path.write_text(json.dumps({"General": ["b", "a"], "IELTS": ["c"]}), encoding="utf-8")
    assert before == {t["prompt"]: t["task_id"] for t in load_tasks(path)["general"]}
