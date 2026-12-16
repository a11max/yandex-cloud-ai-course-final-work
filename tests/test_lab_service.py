from app.lab_service import list_labs, read_lab, search_labs


def test_lab_folder_is_indexed():
    labs = list_labs()
    assert any(item["filename"] == "Lab 1.txt" for item in labs)


def test_lab_can_be_found_by_number():
    result = search_labs(query="пропущенные строки", lab_number="1")
    assert result["count"] == 1
    assert result["items"][0]["filename"] == "Lab 1.txt"


def test_lab_file_is_read_exactly_and_not_executed():
    result = read_lab("Lab 1.txt")
    assert result["found"] is True
    assert "def oval_for" in result["content"]
    assert "def line_for" in result["content"]
    assert "pass" in result["content"]
    assert "Код не исполнялся" in result["note"]


def test_lab_catalog_title_uses_filename_when_file_starts_with_import():
    lab = next(item for item in list_labs() if item["filename"] == "Lab 1.txt")
    assert lab["title"] == "Lab 1"
