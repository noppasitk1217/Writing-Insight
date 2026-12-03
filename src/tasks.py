"""Load and shuffle the supplied task bank without model requests."""

import hashlib
import json
import random
from pathlib import Path

from src.config import FIXTURES_DIR


def load_tasks(path: Path | None = None) -> dict[str, list[dict]]:
    source = path or FIXTURES_DIR / "writing_tasks_500.json"
    bank = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(bank, dict):
        raise ValueError("The task bank must contain General and IELTS lists.")
    result = {}
    for group, mode in (("General", "general"), ("IELTS", "ielts_task2")):
        prompts = bank.get(group)
        if not isinstance(prompts, list) or not prompts:
            raise ValueError(f"{group} must be a nonempty list.")
        if any(not isinstance(p, str) or not p.strip() for p in prompts):
            raise ValueError(f"{group} contains an empty or invalid task.")
        result[mode] = [
            dict(task_id=f"{mode}-{hashlib.sha256(p.encode()).hexdigest()[:16]}",
                 prompt=p, rubric_type=mode)
            for p in dict.fromkeys(prompts)
        ]
    return result


def draw_task(tasks: list[dict], remaining: list[str], rng=None) -> dict:
    """Consume a shuffled deck, rebuilding it when empty or when the bank changes."""
    by_id = {task["task_id"]: task for task in tasks}
    remaining[:] = [key for key in remaining if key in by_id]
    if not remaining:
        remaining.extend(by_id)
        (rng or random.SystemRandom()).shuffle(remaining)
    return by_id[remaining.pop()]
