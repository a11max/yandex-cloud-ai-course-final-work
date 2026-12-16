from app.document_ingestion import discover_knowledge_files


def test_recursive_ingestion_excludes_lab_repository_and_non_pdf_txt(tmp_path):
    knowledge = tmp_path / "knowledge"
    labs = tmp_path / "labs"
    nested = knowledge / "nested"
    nested.mkdir(parents=True)
    labs.mkdir()
    (knowledge / "paper.pdf").write_text("pdf")
    (nested / "notes.txt").write_text("text")
    (knowledge / "schedule.xlsx").write_text("xlsx")
    (labs / "Lab 1.txt").write_text("student code")

    found = discover_knowledge_files(knowledge, recursive=True, labs_dir=labs)
    assert {path.name for path in found} == {"paper.pdf", "notes.txt"}
