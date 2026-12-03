"""The picker must use the editable text files as its essay source."""

import json

import src.rubrics as rubrics


def test_loading_samples_reads_current_txt_content(tmp_path, monkeypatch):
    essay = tmp_path / "samples" / "general" / "G01" / "sample_essay.txt"
    essay.parent.mkdir(parents=True)
    metadata = {"cases": [{"case_id": "G01", "essay_file": "samples/general/G01/sample_essay.txt"}]}
    (tmp_path / "writing_samples.json").write_text(json.dumps(metadata), encoding="utf-8")
    monkeypatch.setattr(rubrics, "FIXTURES_DIR", tmp_path)
    essay.write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")
    assert rubrics.load_sample_cases()[0]["student_writing"] == "First paragraph.\n\nSecond paragraph."
    essay.write_text("Revised essay from the text file.", encoding="utf-8-sig")
    assert rubrics.load_sample_cases()[0]["student_writing"] == "Revised essay from the text file."
