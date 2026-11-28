"""The digest of the day: what burns, where every project stands, what comes next (ADR 0012)."""

from datetime import UTC, datetime, timedelta

import pytest

from orbit.domain.commits import CommitRecord
from orbit.domain.digest import Digest, ProjectDigest, build_digest
from orbit.domain.enums import Status
from orbit.domain.errors import ValidationError
from orbit.domain.service import Orbit
from orbit.domain.sessions import SessionRecord
from tests.conftest import NOW, TODAY, FakeClock


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def project(digest: Digest, slug: str) -> ProjectDigest:
    return next(p for p in digest.projects if p.slug == slug)


def session(orbit: Orbit, slug: str, days_ago: int, title: str = "work", **more: object) -> None:
    at = NOW - timedelta(days=days_ago)
    orbit.import_sessions(
        [
            SessionRecord(
                external_id=f"{slug}-{days_ago}-{title}",
                project=slug,
                started_at=at - timedelta(hours=1),
                ended_at=at,
                title=title,
                prompts=1,
                files=0,
                commits=0,
                folder=None,
            )
        ]
    )
    for key, value in more.items():
        setattr(orbit.sessions(slug, limit=1)[0], key, value)


# --- which projects -----------------------------------------------------------


def test_only_active_projects_get_a_row(orbit: Orbit) -> None:
    orbit.add_project("run", name="Run", status=Status.IN_PROGRESS)
    orbit.add_project("plan", name="Plan", status=Status.PLANNED)
    orbit.add_project("stuck", name="Stuck", status=Status.BLOCKED)
    orbit.add_project("idea", name="Idea")
    orbit.add_project("rest", name="Rest", status=Status.PAUSED)
    orbit.add_project("over", name="Over", status=Status.DONE)
    orbit.add_project("old", name="Old", status=Status.IN_PROGRESS)
    orbit.archive_project("old")

    digest = build_digest(orbit)

    assert {p.slug for p in digest.projects} == {"run", "plan", "stuck"}
    assert digest.today == TODAY


def test_an_empty_database_gives_an_empty_digest(orbit: Orbit) -> None:
    digest = build_digest(orbit)
    assert digest.projects == []
    assert digest.hot == digest.later == digest.owner == []
    assert digest.start is None


def test_the_horizon_must_be_positive(orbit: Orbit) -> None:
    with pytest.raises(ValidationError):
        build_digest(orbit, days=-1)


# --- where a project stands -----------------------------------------------------


def test_the_stage_is_the_milestone_in_progress(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_milestone("a", "One", status=Status.DONE)
    orbit.add_milestone("a", "Two", status=Status.PLANNED)
    running = orbit.add_milestone("a", "Three", status=Status.IN_PROGRESS)
    orbit.add_task("a", "t", milestone_id=running.id, status=Status.DONE)
    orbit.add_task("a", "u", milestone_id=running.id, status=Status.PLANNED)

    stage = project(build_digest(orbit), "a").stage

    assert stage is not None
    assert (stage.name, stage.kind, stage.progress) == ("Three", "current", 0.5)


def test_without_a_running_milestone_the_stage_is_the_next_open_one(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.PLANNED)
    orbit.add_milestone("a", "One", status=Status.DONE)
    orbit.add_milestone("a", "Two", status=Status.PLANNED)

    stage = project(build_digest(orbit), "a").stage

    assert stage is not None
    assert (stage.name, stage.kind) == ("Two", "next")


def test_a_project_without_milestones_has_no_stage(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "t", status=Status.PLANNED)
    row = project(build_digest(orbit), "a")
    assert row.stage is None
    assert row.next_step is not None and row.next_step.title == "t"


# --- next step ------------------------------------------------------------------


def test_next_step_comes_from_the_current_stage_first(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "loose", status=Status.PLANNED, due_date=day(1))
    later = orbit.add_milestone("a", "Later", status=Status.PLANNED)
    orbit.add_task("a", "later", milestone_id=later.id, status=Status.PLANNED, due_date=day(0))
    now = orbit.add_milestone("a", "Now", status=Status.IN_PROGRESS)
    orbit.add_task("a", "in stage", milestone_id=now.id, status=Status.PLANNED, due_date=day(9))

    step = project(build_digest(orbit), "a").next_step

    assert step is not None and step.title == "in stage"


def test_loose_tasks_come_before_the_other_stages(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    now = orbit.add_milestone("a", "Now", status=Status.IN_PROGRESS)
    orbit.add_task("a", "stuck", milestone_id=now.id, status=Status.BLOCKED)
    later = orbit.add_milestone("a", "Later", status=Status.PLANNED)
    orbit.add_task("a", "later", milestone_id=later.id, status=Status.PLANNED)
    orbit.add_task("a", "loose", status=Status.PLANNED)

    step = project(build_digest(orbit), "a").next_step

    assert step is not None and step.title == "loose"


def test_what_is_running_goes_before_an_earlier_deadline(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "soon", status=Status.PLANNED, due_date=day(0))
    orbit.add_task("a", "running", status=Status.IN_PROGRESS, due_date=day(5))

    step = project(build_digest(orbit), "a").next_step

    assert step is not None and step.title == "running"


def test_then_by_deadline_then_priority_then_order(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "no date", status=Status.PLANNED, priority=4)
    orbit.add_task("a", "later", status=Status.PLANNED, due_date=day(4))
    orbit.add_task("a", "first low", status=Status.PLANNED, due_date=day(2), priority=1)
    orbit.add_task("a", "first high", status=Status.PLANNED, due_date=day(2), priority=3)

    step = project(build_digest(orbit), "a").next_step

    assert step is not None and step.title == "first high"


def test_blocked_and_paused_tasks_are_no_next_step(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "stuck", status=Status.BLOCKED)
    orbit.add_task("a", "resting", status=Status.PAUSED)

    row = project(build_digest(orbit), "a")

    assert row.next_step is None
    assert row.open_tasks == 2


def test_an_idea_is_the_next_step_only_when_nothing_else_is_there(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    m = orbit.add_milestone("a", "M", status=Status.IN_PROGRESS)
    orbit.add_task("a", "idea in stage", milestone_id=m.id)
    orbit.add_task("a", "planned loose", status=Status.PLANNED)
    step = project(build_digest(orbit), "a").next_step
    assert step is not None and step.title == "planned loose"

    orbit.update_task(step.id, status=Status.DONE)
    step = project(build_digest(orbit), "a").next_step
    assert step is not None and step.title == "idea in stage"


def test_a_subtask_is_the_step_rather_than_its_parent(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    parent = orbit.add_task("a", "parent", status=Status.IN_PROGRESS)
    orbit.add_task("a", "done child", parent_id=parent.id, status=Status.DONE)
    orbit.add_task("a", "open child", parent_id=parent.id, status=Status.PLANNED)

    step = project(build_digest(orbit), "a").next_step

    assert step is not None and step.title == "open child"


def test_a_stage_without_open_tasks_is_the_step_itself(orbit: Orbit) -> None:
    """Its work is not written down yet: that comes before tasks on the side."""
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_milestone("a", "Done", status=Status.DONE)
    next_one = orbit.add_milestone("a", "Next", status=Status.PLANNED, due_date=day(2))
    orbit.add_task("a", "on the side", status=Status.PLANNED)

    step = project(build_digest(orbit), "a").next_step

    assert step is not None
    assert (step.entity, step.id, step.title) == ("milestone", next_one.id, "Next")


def test_a_running_stage_with_all_tasks_done_is_the_step(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    now = orbit.add_milestone("a", "Now", status=Status.IN_PROGRESS)
    orbit.add_task("a", "done", milestone_id=now.id, status=Status.DONE)
    orbit.add_task("a", "loose", status=Status.PLANNED)

    step = project(build_digest(orbit), "a").next_step

    assert step is not None and (step.entity, step.title) == ("milestone", "Now")


def test_when_everything_is_done_there_is_no_step(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    m = orbit.add_milestone("a", "M", status=Status.DONE)
    orbit.add_task("a", "t", milestone_id=m.id, status=Status.DONE)
    orbit.add_task("a", "dropped", status=Status.CANCELED)

    row = project(build_digest(orbit), "a")

    assert row.next_step is None
    assert row.open_tasks == 0
    assert row.progress == 1.0


# --- what burns -----------------------------------------------------------------


def test_overdue_blocked_and_close_deadlines_burn_in_that_order(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "in two days", status=Status.PLANNED, due_date=day(2))
    orbit.add_task("a", "today", status=Status.PLANNED, due_date=day(0))
    orbit.add_task("a", "stuck", status=Status.BLOCKED)
    orbit.add_task("a", "late a day", status=Status.IN_PROGRESS, due_date=day(-1))
    orbit.add_task("a", "late a week", status=Status.PLANNED, due_date=day(-7))
    orbit.add_task("a", "far", status=Status.PLANNED, due_date=day(4))
    orbit.add_task("a", "closed late", status=Status.DONE, due_date=day(-3))

    hot = build_digest(orbit, days=3).hot

    assert [(h.title, h.reason, h.days) for h in hot] == [
        ("late a week", "overdue", -7),
        ("late a day", "overdue", -1),
        ("stuck", "blocked", None),
        ("today", "due", 0),
        ("in two days", "due", 2),
    ]


def test_the_horizon_widens_what_burns(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "far", status=Status.PLANNED, due_date=day(6))
    assert build_digest(orbit, days=3).hot == []
    assert [h.title for h in build_digest(orbit, days=7).hot] == ["far"]


def test_milestones_and_projects_burn_too(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS, due_date=day(1))
    orbit.add_milestone("a", "M", status=Status.PLANNED, due_date=day(-2))

    hot = build_digest(orbit).hot

    assert [(h.entity, h.title) for h in hot] == [("milestone", "M"), ("project", "A")]


def test_equal_deadlines_go_by_priority(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "low", status=Status.PLANNED, due_date=day(1), priority=1)
    orbit.add_task("a", "urgent", status=Status.PLANNED, due_date=day(1), priority=4)
    assert [h.title for h in build_digest(orbit).hot] == ["urgent", "low"]


def test_projects_with_fire_come_first(orbit: Orbit) -> None:
    orbit.add_project("calm", name="Calm", status=Status.IN_PROGRESS, priority=4)
    orbit.add_project("soon", name="Soon", status=Status.IN_PROGRESS)
    orbit.add_task("soon", "t", status=Status.PLANNED, due_date=day(2))
    orbit.add_project("late", name="Late", status=Status.IN_PROGRESS)
    orbit.add_task("late", "t", status=Status.PLANNED, due_date=day(-1))
    orbit.add_project("low", name="Low", status=Status.IN_PROGRESS, priority=1)

    digest = build_digest(orbit)

    assert [p.slug for p in digest.projects] == ["late", "soon", "calm", "low"]
    assert [h.title for h in project(digest, "late").hot] == ["t"]


def test_ideas_and_pauses_do_not_burn_but_their_dates_are_to_check(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "idea with a date", due_date=day(1))
    orbit.add_task("a", "paused and late", status=Status.PAUSED, due_date=day(-2))
    orbit.add_task("a", "idea far away", due_date=day(30))
    orbit.add_project("dream", name="Dream", due_date=day(2))
    orbit.add_task("dream", "planned in an idea", status=Status.PLANNED, due_date=day(1))

    digest = build_digest(orbit)

    assert digest.hot == []
    assert [(c.project, c.title) for c in digest.dates_to_check] == [
        ("a", "paused and late"),
        ("a", "idea with a date"),
        ("dream", "planned in an idea"),
        ("dream", "Dream"),
    ]


# --- who does it ----------------------------------------------------------------


def test_waiting_for_the_owner_and_what_claude_can_do(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "mine later", status=Status.PLANNED, assignee="owner", due_date=day(5))
    orbit.add_task("a", "mine first", status=Status.BLOCKED, assignee="owner", due_date=day(1))
    orbit.add_task("a", "mine done", status=Status.DONE, assignee="owner")
    orbit.add_task("a", "for claude", status=Status.PLANNED, assignee="claude")
    orbit.add_task("a", "nobody", status=Status.PLANNED)
    orbit.add_project("rest", name="Rest", status=Status.PAUSED)
    orbit.add_task("rest", "mine in a pause", assignee="owner")

    digest = build_digest(orbit)

    assert [t.title for t in digest.owner] == ["mine first", "mine later", "mine in a pause"]
    assert [t.title for t in digest.claude] == ["for claude"]
    assert [t.title for t in project(digest, "a").owner] == ["mine first", "mine later"]
    assert [t.title for t in project(digest, "a").claude] == ["for claude"]


def test_start_is_the_first_fire_that_the_owner_can_put_out(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    orbit.add_task("a", "stuck", status=Status.BLOCKED, due_date=day(-3))
    orbit.add_task("a", "claude's", status=Status.PLANNED, assignee="claude", due_date=day(-2))
    orbit.add_task("a", "mine", status=Status.PLANNED, due_date=day(1))

    start = build_digest(orbit).start

    assert start is not None and start.title == "mine"


def test_without_fire_start_is_the_next_step_of_the_first_project(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS, priority=3)
    orbit.add_task("a", "step a", status=Status.PLANNED)
    orbit.add_project("b", name="B", status=Status.IN_PROGRESS, priority=1)
    orbit.add_task("b", "step b", status=Status.PLANNED)

    digest = build_digest(orbit)

    assert digest.start is not None and digest.start.title == "step a"
    assert [s.title for s in digest.later] == ["step a", "step b"]


def test_later_holds_next_steps_of_projects_where_nothing_burns(orbit: Orbit) -> None:
    orbit.add_project("hot", name="Hot", status=Status.IN_PROGRESS)
    orbit.add_task("hot", "fire", status=Status.PLANNED, due_date=day(0))
    orbit.add_project("calm", name="Calm", status=Status.IN_PROGRESS)
    orbit.add_task("calm", "step", status=Status.PLANNED)

    assert [(s.project, s.title) for s in build_digest(orbit).later] == [("calm", "step")]


# --- what was last --------------------------------------------------------------


def test_last_session_commit_and_closed_thing(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    session(orbit, "a", 5, "older")
    session(orbit, "a", 2, "latest")
    orbit.import_commits("a", [CommitRecord("abc", NOW - timedelta(days=1))])
    task = orbit.add_task("a", "closed", status=Status.PLANNED)
    orbit.update_task(task.id, status=Status.DONE)

    row = project(build_digest(orbit), "a")

    assert row.last_session is not None
    assert (row.last_session.title, row.last_session.day) == ("latest", TODAY - timedelta(days=2))
    assert row.last_commit == TODAY - timedelta(days=1)
    assert row.last_done is not None and row.last_done.title == "closed"
    assert row.quiet_days == 1


def test_a_session_about_a_project_counts_for_it_and_not_where_it_ran(orbit: Orbit) -> None:
    orbit.add_project("hq", name="HQ", status=Status.IN_PROGRESS)
    future = orbit.add_project("future", name="Future", status=Status.PLANNED)
    session(orbit, "hq", 1, "about the future", topic_id=future.id)

    digest = build_digest(orbit)

    last = project(digest, "future").last_session
    assert last is not None and last.title == "about the future"
    assert project(digest, "hq").last_session is None


def test_a_running_project_without_sessions_and_commits_for_a_week_is_quiet(
    orbit: Orbit,
) -> None:
    orbit.add_project("old", name="Old", status=Status.IN_PROGRESS)
    session(orbit, "old", 9)
    orbit.add_project("fresh", name="Fresh", status=Status.IN_PROGRESS)
    session(orbit, "fresh", 1)
    orbit.add_project("never", name="Never", status=Status.IN_PROGRESS)
    orbit.add_project("planned", name="Planned", status=Status.PLANNED)

    digest = build_digest(orbit)

    assert [(q.project, q.days) for q in digest.quiet] == [("never", None), ("old", 9)]


def test_a_day_is_a_local_day(orbit: Orbit, clock: FakeClock) -> None:
    """A session that ended late in the evening belongs to that evening, not to UTC."""
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    clock.offset = timedelta(hours=3)
    late = datetime(2026, 11, 23, 22, 30, tzinfo=UTC)  # 01:30 of the 24th locally
    orbit.import_commits("a", [CommitRecord("abc", late)])
    assert project(build_digest(orbit), "a").last_commit == TODAY


def test_start_is_a_task_rather_than_its_late_milestone(orbit: Orbit) -> None:
    orbit.add_project("a", name="A", status=Status.IN_PROGRESS)
    m = orbit.add_milestone("a", "M", status=Status.IN_PROGRESS, due_date=day(-3))
    orbit.add_task("a", "task", milestone_id=m.id, status=Status.PLANNED, due_date=day(-1))
    start = build_digest(orbit).start
    assert start is not None and start.title == "task"


def test_later_goes_on_with_what_follows_the_steps(orbit: Orbit) -> None:
    orbit.add_project("hot", name="Hot", status=Status.IN_PROGRESS)
    orbit.add_task("hot", "fire", status=Status.PLANNED, due_date=day(0))
    orbit.add_task("hot", "after the fire", status=Status.PLANNED)
    orbit.add_task("hot", "an idea", status=Status.BACKLOG)
    orbit.add_project("calm", name="Calm", status=Status.IN_PROGRESS)
    for n in range(6):
        orbit.add_task("calm", f"calm {n}", status=Status.PLANNED)

    later = build_digest(orbit).later

    assert [s.title for s in later] == [
        "calm 0",
        "after the fire",
        "calm 1",
        "calm 2",
        "calm 3",
    ]
