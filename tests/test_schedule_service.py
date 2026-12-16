from app.schedule_service import get_schedule, load_schedule


def test_schedule_loads_teacher_sections_and_records():
    records = load_schedule()
    assert len(records) > 150
    assert any(r["section_teacher"] == "Максименко Александр Николаевич" for r in records)


def test_current_user_abbreviation_matches_schedule_teacher():
    result = get_schedule(current_user="Максименко А.Н.")
    assert result["count"] > 0
    assert all("Максименко" in r["section_teacher"] for r in result["records"])
    assert any("Разработка конструкций изделий в САПР" in r["subject"] for r in result["records"])


def test_group_filter_can_find_group_without_teacher_filter():
    result = get_schedule(group="МАГ-К-125")
    assert result["count"] > 0
    assert all("МАГ-К-125" in r["group"] for r in result["records"])


def test_parity_is_not_collapsed_when_subjects_differ():
    records = load_schedule()
    assert any(r["parity"] == "нечётная" for r in records)
    assert any(r["parity"] == "чётная" for r in records)
    assert all("календарных дат" in get_schedule(day="Понедельник")["note"] for _ in range(1))


def test_adjacent_time_slots_of_one_pair_are_merged():
    result = get_schedule(
        current_user="Максименко А.Н.",
        day="Вторник",
        subject="Цифровая трансформация предприятий",
    )
    pair_two = [record for record in result["records"] if record["pair"] == "2"]
    assert len(pair_two) == 1
    assert pair_two[0]["time"] == "10:50-12:10"
    assert pair_two[0]["source_row_start"] < pair_two[0]["source_row_end"]
