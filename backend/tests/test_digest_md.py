"""The digest as markdown: the file in the vault and the console output (ADR 0012)."""

from datetime import timedelta

from orbit.digest_md import cell, days_word, markdown
from orbit.domain.digest import build_digest
from orbit.domain.enums import Status
from orbit.domain.service import Orbit
from orbit.domain.sessions import SessionRecord
from tests.conftest import NOW, TODAY


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def test_days_are_said_in_russian() -> None:
    assert [days_word(n) for n in (1, 2, 5, 11, 21, 22, 25, 101)] == [
        "1 день",
        "2 дня",
        "5 дней",
        "11 дней",
        "21 день",
        "22 дня",
        "25 дней",
        "101 день",
    ]


def test_a_cell_keeps_the_table_whole() -> None:
    assert cell("a | b\nc") == "a \\| b c"
    assert cell("x" * 100, 10) == "xxxxxxxxx…"


def test_an_empty_digest_says_so(orbit: Orbit) -> None:
    text = markdown(build_digest(orbit))
    assert text.startswith("# Сводка 24.11.2026\n")
    assert "Ничего не горит." in text
    assert "Активных проектов нет." in text


def test_the_whole_digest(orbit: Orbit) -> None:
    orbit.add_project("shop", name="Shop", status=Status.IN_PROGRESS, priority=3)
    stage = orbit.add_milestone("shop", "Stage 2. Cart", status=Status.IN_PROGRESS)
    orbit.add_task(
        "shop", "Pay | refund", milestone_id=stage.id, status=Status.PLANNED, due_date=day(-2)
    )
    orbit.add_task(
        "shop", "Write the README", status=Status.PLANNED, assignee="claude", due_date=day(1)
    )
    orbit.add_task("shop", "Review the design", status=Status.PLANNED, assignee="owner")
    orbit.add_project("blog", name="Blog", status=Status.IN_PROGRESS)
    orbit.add_task("blog", "First post", status=Status.PLANNED)
    orbit.import_sessions(
        [
            SessionRecord(
                external_id="s1",
                project="blog",
                started_at=NOW - timedelta(days=9, hours=1),
                ended_at=NOW - timedelta(days=9),
                title="An outline",
                prompts=3,
                files=1,
                commits=0,
                folder=None,
            )
        ]
    )
    orbit.add_project("dream", name="Dream", due_date=day(2))

    text = markdown(build_digest(orbit))

    assert "## С чего начать\n\n- **shop**: Pay | refund (#1), просрочено на 2 дня (22.11)" in text
    assert "- **shop**: Pay | refund (#1), просрочено на 2 дня (22.11); Write the README" in text
    assert "| Pay \\| refund (#1), просрочено" in text
    assert "Write the README (#2), срок завтра (25.11), Claude" in text
    assert "| shop | в работе: Stage 2. Cart (0%); всего 0% |" in text
    assert "| blog | без этапов; всего 0% | сессия 15.11: An outline |" in text
    assert "- [ ] **shop**: Review the design (#3)" in text
    assert (
        "## Можно поручить Claude\n\n- **shop**: Write the README (#2), срок завтра (25.11)\n"
        in text
    )
    assert "## Если все сделано\n\n- **blog**: First post (#4)" in text
    assert "- **dream**: проект Dream - идея, но срок через 2 дня (26.11)" in text
    assert "- **blog**: в работе, но сессий и коммитов нет 9 дней" in text
    assert "\n- **shop**: в работе, но ни одной сессии и коммита" in text
    assert "|" not in text.split("## Ждет тебя")[1]
    assert text.endswith("\n")


def test_the_text_depends_only_on_data_and_day(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    first = markdown(build_digest(orbit))
    orbit.clock.advance(minutes=30)  # type: ignore[attr-defined]
    assert markdown(build_digest(orbit)) == first


def test_a_closed_stage_and_a_reopened_task(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    m = orbit.add_milestone("a", "One", status=Status.DONE)
    orbit.add_milestone("a", "Two", status=Status.PLANNED)
    orbit.add_task("a", "Done one", milestone_id=m.id, status=Status.DONE)
    orbit.add_task("a", "Stuck", status=Status.BLOCKED)

    text = markdown(build_digest(orbit))

    assert "дальше: Two;" in text
    assert "| начать этап Two |" in text
    assert "закрыто 24.11: " in text


def test_nothing_to_do_but_stuck_things(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "Stuck", status=Status.BLOCKED)
    assert "нет: открытое заблокировано или на паузе" in markdown(build_digest(orbit))


def test_a_name_that_already_says_what_it_is(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_milestone("a", "Этап 0. Start", status=Status.PLANNED, due_date=day(1))
    text = markdown(build_digest(orbit))
    assert "- **a**: Этап 0. Start, срок завтра (25.11)" in text
    assert "этап Этап" not in text


def test_a_running_stage_without_open_tasks_is_to_be_closed(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_milestone("a", "M", status=Status.IN_PROGRESS)
    text = markdown(build_digest(orbit))
    assert "- **a**: этап M: задачи кончились, закрыть этап или дописать" in text


def test_a_burning_milestone_is_put_out_by_its_next_step(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    m = orbit.add_milestone("a", "M", status=Status.IN_PROGRESS, due_date=day(-3))
    orbit.add_task("a", "step", milestone_id=m.id, status=Status.PLANNED)

    digest = build_digest(orbit)

    assert digest.start is not None and digest.start.title == "step"
    assert digest.start_for is not None and digest.start_for.title == "M"
    assert "- **a**: step (#1); так закрывается этап M, просрочено на 3 дня (21.11)" in markdown(
        digest
    )
