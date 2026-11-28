"""Request and response shapes. TypeScript types of the UI are generated from them."""

from datetime import date, datetime
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, model_validator

from orbit.domain.analytics import Step
from orbit.domain.digest import Reason
from orbit.domain.enums import Action, Actor, Assignee, Entity, Status
from orbit.domain.rules import Attention
from orbit.domain.service import FocusKind

# --- responses ----------------------------------------------------------------


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectOut(Out):
    id: int
    slug: str
    name: str
    status: Status
    priority: int
    start_date: date | None
    due_date: date | None
    summary: str | None
    obsidian_path: str | None
    repo_path: str | None
    github_url: str | None
    position: int
    created_at: datetime
    updated_at: datetime
    done_at: datetime | None
    archived_at: datetime | None


class MilestoneOut(Out):
    id: int
    project_id: int
    name: str
    status: Status
    start_date: date | None
    due_date: date | None
    summary: str | None
    position: int
    created_at: datetime
    updated_at: datetime
    done_at: datetime | None


class TaskOut(Out):
    id: int
    project_id: int
    milestone_id: int | None
    parent_id: int | None
    title: str
    status: Status
    priority: int
    start_date: date | None
    due_date: date | None
    comment: str | None
    position: int
    created_at: datetime
    updated_at: datetime
    done_at: datetime | None
    assignee: Assignee | None


class SignalsOut(Out):
    in_progress: int
    blocked: int
    overdue: int
    upcoming: int


class ActualOut(Out):
    """Dates from the journal, not from the plan."""

    start: date | None
    end: date | None


class FocusOut(Out):
    entity: Entity
    id: int
    title: str
    kind: FocusKind


class TaskNodeOut(Out):
    task: TaskOut
    overdue: bool
    upcoming: bool
    actual: ActualOut
    signals: SignalsOut
    children: list["TaskNodeOut"]


class MilestoneNodeOut(Out):
    milestone: MilestoneOut
    progress: float
    overdue: bool
    upcoming: bool
    actual: ActualOut
    signals: SignalsOut
    tasks: list[TaskNodeOut]


class ProjectNodeOut(Out):
    project: ProjectOut
    progress: float
    overdue: bool
    upcoming: bool
    actual: ActualOut
    focus: FocusOut | None
    future: bool  # only talked about, no folder yet
    signals: SignalsOut
    milestones: list[MilestoneNodeOut]
    tasks: list[TaskNodeOut]


class TreeOut(Out):
    today: date
    projects: list[ProjectNodeOut]


class EventOut(Out):
    id: int
    at: datetime
    actor: Actor
    entity: Entity
    entity_id: int
    action: Action
    field: str | None
    old_value: str | None
    new_value: str | None


class UndoneOut(Out):
    """What has been taken back or brought back, as it was done."""

    entity: Entity
    id: int
    title: str
    action: Action
    fields: list[str]
    count: int


class SessionOut(Out):
    id: int
    external_id: str
    project_id: int
    started_at: datetime
    ended_at: datetime
    title: str
    prompts: int
    files: int
    commits: int
    folder: str | None
    topic_id: int | None  # the project it was about, when not the one it ran in


class MeasureOut(Out):
    value: int
    before: int | None  # null: there was no journal of it in the period before


class TotalsOut(Out):
    sessions: MeasureOut
    commits: MeasureOut
    closed: MeasureOut
    prompts: int
    born_closed: int


class FocusRowOut(Out):
    id: int
    slug: str
    name: str
    status: Status
    priority: int
    archived: bool
    future: bool
    sessions: int
    prompts: int
    commits: int
    closed: int
    sessions_share: float
    commits_share: float
    share: float  # of attention: the mean of both
    expected: float | None  # by priority, for projects in progress
    attention: Attention
    last_day: date | None
    done: int
    working: int
    stuck: int
    ahead: int


class ActivityRowOut(Out):
    slug: str
    name: str
    sessions: list[int]
    commits: list[int]


class CycleItemOut(Out):
    task_id: int
    title: str
    project: str
    started: date
    done: date
    days: int


class CycleOut(Out):
    items: list[CycleItemOut]
    median: float | None
    p85: int | None
    needed: int
    known: int
    no_start: int
    born_closed: int


class PlanItemOut(Out):
    milestone_id: int
    name: str
    project: str
    due: date
    done: date
    days: int
    moves: int
    automatic: bool


class PlanOut(Out):
    items: list[PlanItemOut]
    needed: int
    compared: int
    late: int
    automatic: int
    no_due: int
    set_after: int
    born_closed: int


class DeadlineOut(Out):
    entity: Entity
    id: int
    project: str
    title: str
    status: Status
    due: date
    days: int


class AnalyticsOut(Out):
    today: date
    start: date
    end: date
    step: Step
    steps: list[date]
    totals: TotalsOut
    focus: list[FocusRowOut]
    activity: list[ActivityRowOut]
    closed: list[int]
    born_closed: list[int]
    cycle: CycleOut
    plan: PlanOut
    deadlines: list[DeadlineOut]


class DigestItemOut(Out):
    entity: Entity
    id: int
    project: str
    title: str
    status: Status
    priority: int
    due_date: date | None
    days: int | None
    reason: Reason | None
    assignee: Assignee | None


class StageOut(Out):
    id: int
    name: str
    status: Status
    progress: float
    kind: FocusKind


class LastSessionOut(Out):
    external_id: str
    title: str
    day: date


class LastDoneOut(Out):
    entity: Entity
    id: int
    title: str
    day: date


class QuietOut(Out):
    project: str
    name: str
    days: int | None


class ProjectDigestOut(Out):
    id: int
    slug: str
    name: str
    status: Status
    priority: int
    progress: float
    due_date: date | None
    future: bool
    stage: StageOut | None
    next_step: DigestItemOut | None
    open_tasks: int
    last_session: LastSessionOut | None
    last_commit: date | None
    last_done: LastDoneOut | None
    quiet_days: int | None
    hot: list[DigestItemOut]
    owner: list[DigestItemOut]
    claude: list[DigestItemOut]


class DigestOut(Out):
    today: date
    days: int
    start: DigestItemOut | None
    start_for: DigestItemOut | None
    hot: list[DigestItemOut]
    projects: list[ProjectDigestOut]
    owner: list[DigestItemOut]
    claude: list[DigestItemOut]
    later: list[DigestItemOut]
    dates_to_check: list[DigestItemOut]
    quiet: list[QuietOut]
    resting: dict[str, Status]


class LimitsOut(BaseModel):
    name: int
    title: int
    summary: int
    comment: int


class DatabaseOut(BaseModel):
    name: str
    demo: bool


class MetaOut(BaseModel):
    version: str
    database: DatabaseOut
    limits: LimitsOut
    upcoming_days: int
    vault: str | None  # name of the Obsidian vault, for links; its path stays here


class ErrorBody(BaseModel):
    type: str
    message: str


class ErrorOut(BaseModel):
    error: ErrorBody


# --- requests -----------------------------------------------------------------


class In(BaseModel):
    """Only shape and types; business rules live in the domain layer."""

    model_config = ConfigDict(extra="forbid")


class ProjectCreate(In):
    slug: str
    name: str
    status: Status = Status.BACKLOG
    priority: int = 0
    start_date: date | None = None
    due_date: date | None = None
    summary: str | None = None
    obsidian_path: str | None = None
    repo_path: str | None = None
    github_url: str | None = None


class MilestoneCreate(In):
    name: str
    status: Status = Status.PLANNED
    start_date: date | None = None
    due_date: date | None = None
    summary: str | None = None


class TaskCreate(In):
    title: str
    milestone_id: int | None = None
    parent_id: int | None = None
    status: Status = Status.BACKLOG
    priority: int = 0
    start_date: date | None = None
    due_date: date | None = None
    comment: str | None = None
    assignee: Assignee | None = None


class SessionTopic(In):
    topic: str | None  # slug of a project; null: it was about the one it ran in


class Patch(In):
    """A field that is not sent stays as is; null clears an optional field."""

    REQUIRED: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _required_fields_are_not_null(self) -> Self:
        for name in sorted(self.model_fields_set & self.REQUIRED):
            if getattr(self, name) is None:
                raise ValueError(f"{name} must not be null")
        return self

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class ProjectPatch(Patch):
    REQUIRED: ClassVar[frozenset[str]] = frozenset(
        {"slug", "name", "status", "priority", "position"}
    )

    slug: str | None = None
    name: str | None = None
    status: Status | None = None
    priority: int | None = None
    start_date: date | None = None
    due_date: date | None = None
    summary: str | None = None
    obsidian_path: str | None = None
    repo_path: str | None = None
    github_url: str | None = None
    position: int | None = None


class MilestonePatch(Patch):
    REQUIRED: ClassVar[frozenset[str]] = frozenset({"name", "status", "position"})

    name: str | None = None
    status: Status | None = None
    start_date: date | None = None
    due_date: date | None = None
    summary: str | None = None
    position: int | None = None


class TaskPatch(Patch):
    REQUIRED: ClassVar[frozenset[str]] = frozenset({"title", "status", "priority", "position"})

    title: str | None = None
    status: Status | None = None
    priority: int | None = None
    start_date: date | None = None
    due_date: date | None = None
    comment: str | None = None
    milestone_id: int | None = None
    parent_id: int | None = None
    position: int | None = None
    assignee: Assignee | None = None
