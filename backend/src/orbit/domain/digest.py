"""The digest of the day, built from the data alone: no AI, the same input gives the same text.

What burns, where every active project stands, what was last, what comes next and who does it
(ADR 0012). Reasoning about it (decisions, prompts) is left to Claude, who reads the json.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import and_, func, or_, select

from orbit.db.models import Commit, Milestone, Project, Task, WorkSession
from orbit.domain.enums import CLOSED_STATUSES, Entity, Status
from orbit.domain.errors import ValidationError
from orbit.domain.service import FocusKind, MilestoneNode, Orbit, ProjectNode, TaskNode

HORIZON_DAYS = 3  # "burns" is the next days; a week is already a plan
LATER_MAX = 5  # "when everything is done": a short list, not the whole backlog
QUIET_DAYS = 7  # a running project without sessions and commits for so long is worth a look
# Statuses of a project that is worked on, and of a row that has promised something or is stuck.
ACTIVE = frozenset({Status.PLANNED, Status.IN_PROGRESS, Status.BLOCKED})
STEPS = frozenset({Status.IN_PROGRESS, Status.PLANNED})  # can be done next
ENTITY_ORDER = {Entity.TASK: 0, Entity.MILESTONE: 1, Entity.PROJECT: 2}


class Reason(StrEnum):
    OVERDUE = "overdue"
    BLOCKED = "blocked"
    DUE = "due"


REASON_ORDER = {Reason.OVERDUE: 0, Reason.BLOCKED: 1, Reason.DUE: 2}


@dataclass
class DigestItem:
    """A project, milestone or task with what the digest says about it."""

    entity: str
    id: int
    project: str  # slug
    title: str
    status: str
    priority: int
    due_date: date | None
    days: int | None  # till the deadline; below zero: overdue
    reason: str | None = None  # why it burns
    assignee: str | None = None


@dataclass
class Stage:
    id: int
    name: str
    status: str
    progress: float
    kind: str  # current: in progress; next: the first open one


@dataclass
class LastSession:
    external_id: str
    title: str
    day: date


@dataclass
class LastDone:
    entity: str
    id: int
    title: str
    day: date


@dataclass
class Quiet:
    project: str
    name: str
    days: int | None  # since the last session or commit; None: there was none


@dataclass
class ProjectDigest:
    id: int
    slug: str
    name: str
    status: str
    priority: int
    progress: float
    due_date: date | None
    future: bool
    stage: Stage | None
    next_step: DigestItem | None
    open_tasks: int
    last_session: LastSession | None
    last_commit: date | None
    last_done: LastDone | None
    quiet_days: int | None
    hot: list[DigestItem] = field(default_factory=list)
    owner: list[DigestItem] = field(default_factory=list)
    claude: list[DigestItem] = field(default_factory=list)


@dataclass
class Digest:
    today: date
    days: int
    start: DigestItem | None  # where to begin
    start_for: DigestItem | None  # the burning milestone or project that the start puts out
    hot: list[DigestItem]
    projects: list[ProjectDigest]  # active ones, those with fire first
    owner: list[DigestItem]  # waits for the owner
    claude: list[DigestItem]  # can be given to Claude
    later: list[DigestItem]  # next steps where nothing burns: when the rest is done
    dates_to_check: list[DigestItem]  # an idea or a pause with a close deadline
    quiet: list[Quiet]
    resting: dict[str, str]  # slug -> status of open projects that are not active: ideas, pauses


def _open(status: str) -> bool:
    return Status(status) not in CLOSED_STATUSES


def _walk(nodes: Sequence[TaskNode]) -> Iterator[TaskNode]:
    for node in nodes:
        yield node
        yield from _walk(node.children)


def _leaves(nodes: Sequence[TaskNode]) -> list[Task]:
    """Open tasks without open subtasks, in the order of the tree: what can be done itself."""
    found: list[Task] = []
    for node in nodes:
        if not _open(node.task.status):
            continue
        if any(_open(child.task.status) for child in node.children):
            found += _leaves(node.children)
        else:
            found.append(node.task)
    return found


def _stage(node: ProjectNode) -> MilestoneNode | None:
    """The milestone in progress, else the first open one."""
    milestones = node.milestones
    running = next((m for m in milestones if m.milestone.status == Status.IN_PROGRESS), None)
    return running or next((m for m in milestones if _open(m.milestone.status)), None)


class _Builder:
    def __init__(self, orbit: Orbit, days: int) -> None:
        self.orbit = orbit
        self.days = days
        self.today = orbit.clock.today()
        self.order: dict[str, int] = {}
        self.tree_index: dict[int, int] = {}
        self.candidates: dict[str, list[DigestItem]] = {}

    # --- items ----------------------------------------------------------------

    def item(self, entity: Entity, row: Project | Milestone | Task, slug: str) -> DigestItem:
        if isinstance(row, Task):
            title, priority, assignee = row.title, row.priority, row.assignee
        elif isinstance(row, Project):
            title, priority, assignee = row.name, row.priority, None
        else:
            title, priority, assignee = row.name, 0, None
        due = row.due_date
        return DigestItem(
            entity=entity.value,
            id=row.id,
            project=slug,
            title=title,
            status=row.status,
            priority=priority,
            due_date=due,
            days=None if due is None else (due - self.today).days,
            assignee=assignee,
        )

    def rows(self, node: ProjectNode) -> Iterator[DigestItem]:
        """Every open row of a project: itself, its milestones and all tasks."""
        slug = node.project.slug
        if _open(node.project.status):
            yield self.item(Entity.PROJECT, node.project, slug)
        for m in node.milestones:
            if _open(m.milestone.status):
                yield self.item(Entity.MILESTONE, m.milestone, slug)
        for t in self.tasks(node):
            if _open(t.task.status):
                yield self.item(Entity.TASK, t.task, slug)

    @staticmethod
    def tasks(node: ProjectNode) -> Iterator[TaskNode]:
        for m in node.milestones:
            yield from _walk(m.tasks)
        yield from _walk(node.tasks)

    def reason(self, item: DigestItem) -> Reason | None:
        if Status(item.status) not in ACTIVE:
            return None
        if item.days is not None and item.days < 0:
            return Reason.OVERDUE
        if item.status == Status.BLOCKED:
            return Reason.BLOCKED
        if item.days is not None and item.days <= self.days:
            return Reason.DUE
        return None

    def close(self, item: DigestItem) -> bool:
        return item.days is not None and item.days <= self.days

    # --- order ----------------------------------------------------------------

    def by_date(self, item: DigestItem) -> tuple[date, int, int, int, int]:
        return (
            item.due_date or date.max,
            -item.priority,
            self.order[item.project],
            ENTITY_ORDER[Entity(item.entity)],
            self.tree_index.get(item.id, 0) if item.entity == Entity.TASK else item.id,
        )

    def by_fire(self, item: DigestItem) -> tuple[int, tuple[date, int, int, int, int]]:
        assert item.reason is not None
        return REASON_ORDER[Reason(item.reason)], self.by_date(item)

    # --- facts ----------------------------------------------------------------

    def last_session(self, project_id: int) -> LastSession | None:
        """Of the project it was about (ADR 0010): one session counts for one project."""
        about = or_(
            WorkSession.topic_id == project_id,
            and_(WorkSession.project_id == project_id, WorkSession.topic_id.is_(None)),
        )
        row = self.orbit.session.scalar(
            select(WorkSession)
            .where(about)
            .order_by(WorkSession.ended_at.desc(), WorkSession.id.desc())
            .limit(1)
        )
        if row is None:
            return None
        return LastSession(row.external_id, row.title, self.orbit.clock.day_of(row.ended_at))

    def last_commit(self, project_id: int) -> date | None:
        at = self.orbit.session.scalar(
            select(func.max(Commit.committed_at)).where(Commit.project_id == project_id)
        )
        return None if at is None else self.orbit.clock.day_of(at)

    def last_done(self, node: ProjectNode) -> LastDone | None:
        """done_at is kept only while a row is done: what was reopened is not counted."""
        rows: list[tuple[datetime | None, Entity, int, str]] = [
            (m.milestone.done_at, Entity.MILESTONE, m.milestone.id, m.milestone.name)
            for m in node.milestones
        ] + [(t.task.done_at, Entity.TASK, t.task.id, t.task.title) for t in self.tasks(node)]
        best: tuple[datetime, Entity, int, str] | None = None
        for at, entity, id_, title in rows:
            if at is not None and (best is None or at > best[0]):
                best = (at, entity, id_, title)
        if best is None:
            return None
        at, entity, id_, title = best
        return LastDone(entity.value, id_, title, self.orbit.clock.day_of(at))

    # --- next step ------------------------------------------------------------

    def steps(self, node: ProjectNode) -> list[DigestItem]:
        """What can be done in a project, best first; the first one is the next step (ADR 0012)."""
        stage = _stage(node)
        slug = node.project.slug
        found: list[DigestItem] = []
        if stage is not None and not _leaves(stage.tasks):
            # The work of the stage is not written down yet, or it is all done: the stage itself.
            found.append(self.item(Entity.MILESTONE, stage.milestone, slug))
        scopes: list[Sequence[TaskNode]] = [stage.tasks] if stage else []
        scopes.append(node.tasks)
        scopes += [m.tasks for m in node.milestones if m is not stage and _open(m.milestone.status)]
        for fits in (STEPS, frozenset({Status.BACKLOG})):
            for scope in scopes:
                fitting = [t for t in _leaves(scope) if Status(t.status) in fits]
                fitting.sort(
                    key=lambda t: (
                        t.status != Status.IN_PROGRESS,
                        t.due_date or date.max,
                        -t.priority,
                        self.tree_index[t.id],
                    )
                )
                found += [self.item(Entity.TASK, t, slug) for t in fitting]
        return found

    def later(self, rows: list[ProjectDigest], hot: list[DigestItem]) -> list[DigestItem]:
        """When the rest is done: next steps of calm projects, then what follows the steps."""
        later = [r.next_step for r in rows if not r.hot and r.next_step is not None]
        taken = {(i.entity, i.id) for i in hot}
        taken |= {(r.next_step.entity, r.next_step.id) for r in rows if r.next_step}
        queues = [
            [
                c
                for c in self.candidates[r.slug]
                if c.entity == Entity.TASK
                and Status(c.status) in STEPS
                and (c.entity, c.id) not in taken
            ]
            for r in rows
        ]
        while len(later) < LATER_MAX and any(queues):
            for queue in queues:  # one from every project in turn
                if queue and len(later) < LATER_MAX:
                    later.append(queue.pop(0))
        return later

    def start(
        self, rows: list[ProjectDigest], hot: list[DigestItem]
    ) -> tuple[DigestItem | None, DigestItem | None]:
        """A task first: a whole milestone or project is put out through its next step."""
        free = [h for h in hot if h.status != Status.BLOCKED and h.assignee != "claude"]
        task = next((h for h in free if h.entity == Entity.TASK), None)
        if task is not None:
            return task, None
        for burning in free:
            row = next(r for r in rows if r.slug == burning.project)
            step = row.next_step
            if step is not None and step.assignee != "claude" and step.entity == Entity.TASK:
                return step, burning
            return burning, None
        calm = (r.next_step for r in rows if r.next_step and r.next_step.assignee != "claude")
        return next(calm, None), None

    # --- the whole --------------------------------------------------------------

    def build(self) -> Digest:
        nodes = [n for n in self.orbit.tree() if _open(n.project.status)]
        self.order = {n.project.slug: i for i, n in enumerate(nodes)}
        for n in nodes:
            for i, t in enumerate(self.tasks(n)):
                self.tree_index[t.task.id] = i

        hot: list[DigestItem] = []
        to_check: list[DigestItem] = []
        owner: list[DigestItem] = []
        claude: list[DigestItem] = []
        rows: list[ProjectDigest] = []
        for n in nodes:
            active = Status(n.project.status) in ACTIVE
            mine_hot: list[DigestItem] = []
            for item in self.rows(n):
                item.reason = self.reason(item) if active else None
                if item.reason is not None:
                    mine_hot.append(item)
                elif self.close(item) and (not active or Status(item.status) not in ACTIVE):
                    to_check.append(item)
                if item.assignee == "owner":
                    owner.append(item)
                elif item.assignee == "claude":
                    claude.append(item)
            hot += mine_hot
            if active:
                rows.append(self.project(n, sorted(mine_hot, key=self.by_fire)))

        hot.sort(key=self.by_fire)
        owner.sort(key=self.by_date)
        claude.sort(key=self.by_date)
        for row in rows:
            row.owner = [t for t in owner if t.project == row.slug]
            row.claude = [t for t in claude if t.project == row.slug]
        rows.sort(
            key=lambda r: (
                (0, self.by_fire(r.hot[0]))
                if r.hot
                else (1, (date.max, -r.priority, self.order[r.slug], 0, 0))
            )
        )

        later = self.later(rows, hot)
        start, start_for = self.start(rows, hot)
        quiet = [
            Quiet(r.slug, r.name, r.quiet_days)
            for r in rows
            if r.status == Status.IN_PROGRESS
            and (r.quiet_days is None or r.quiet_days >= QUIET_DAYS)
        ]
        quiet.sort(key=lambda q: (q.days is not None, -(q.days or 0), self.order[q.project]))
        return Digest(
            today=self.today,
            days=self.days,
            start=start,
            start_for=start_for,
            hot=hot,
            projects=rows,
            owner=owner,
            claude=claude,
            later=later,
            dates_to_check=sorted(to_check, key=self.by_date),
            quiet=quiet,
            resting={
                n.project.slug: n.project.status
                for n in nodes
                if Status(n.project.status) not in ACTIVE
            },
        )

    def project(self, node: ProjectNode, hot: list[DigestItem]) -> ProjectDigest:
        p = node.project
        self.candidates[p.slug] = self.steps(node)
        stage = _stage(node)
        open_tasks = sum(_open(t.task.status) for t in self.tasks(node))
        session = self.last_session(p.id)
        commit = self.last_commit(p.id)
        seen = [d for d in (session.day if session else None, commit) if d is not None]
        return ProjectDigest(
            id=p.id,
            slug=p.slug,
            name=p.name,
            status=p.status,
            priority=p.priority,
            progress=node.progress,
            due_date=p.due_date,
            future=node.future,
            stage=None
            if stage is None
            else Stage(
                stage.milestone.id,
                stage.milestone.name,
                stage.milestone.status,
                stage.progress,
                (
                    FocusKind.CURRENT
                    if stage.milestone.status == Status.IN_PROGRESS
                    else FocusKind.NEXT
                ).value,
            ),
            next_step=next(iter(self.candidates[p.slug]), None),
            open_tasks=open_tasks,
            last_session=session,
            last_commit=commit,
            last_done=self.last_done(node),
            quiet_days=(self.today - max(seen)).days if seen else None,
            hot=hot,
        )


def build_digest(orbit: Orbit, days: int = HORIZON_DAYS) -> Digest:
    if days < 0:
        raise ValidationError("--days must be 0 or more")
    return _Builder(orbit, days).build()
