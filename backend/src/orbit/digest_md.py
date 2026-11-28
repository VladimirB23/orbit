"""The digest as markdown in Russian, like the interface: the file in the vault and the console.

Only the date is written, no time of day: the same data on the same day gives the same text,
so the file is rewritten only when something has really changed.
"""

import os
from datetime import date
from pathlib import Path

from orbit.domain.digest import Digest, DigestItem, ProjectDigest, Quiet
from orbit.domain.enums import Entity, Status
from orbit.domain.errors import ValidationError
from orbit.journal import INBOX

FILE_NAME = "Сводка.md"

CELL_MAX = 60
IN_CELL = 3  # tasks named in one cell of the table

STATUS_WORDS = {
    Status.BACKLOG: "идея",
    Status.PLANNED: "запланировано",
    Status.IN_PROGRESS: "в работе",
    Status.PAUSED: "на паузе",
    Status.BLOCKED: "заблокировано",
    Status.DONE: "готово",
    Status.CANCELED: "отменено",
}


def days_word(n: int) -> str:
    tail, tens = n % 10, n % 100
    if tail == 1 and tens != 11:
        word = "день"
    elif 2 <= tail <= 4 and not 12 <= tens <= 14:
        word = "дня"
    else:
        word = "дней"
    return f"{n} {word}"


def short(day: date) -> str:
    return day.strftime("%d.%m")


def cell(text: str, limit: int = CELL_MAX) -> str:
    """One cell of a markdown table: no pipes, no line breaks, not too long."""
    flat = " ".join(text.split())
    if len(flat) > limit:
        flat = flat[: limit - 1].rstrip() + "…"
    return flat.replace("|", "\\|")


def what(item: DigestItem, limit: int | None = None) -> str:
    title = item.title if limit is None else cell(item.title, limit).replace("\\|", "|")
    kind = {Entity.MILESTONE: "этап", Entity.PROJECT: "проект"}.get(Entity(item.entity))
    if kind is None:
        return f"{title} (#{item.id})"
    # "Этап 7. MCP" says it itself; "этап Этап 7. MCP" would not read well.
    return title if title.lower().startswith(kind) else f"{kind} {title}"


def when(item: DigestItem) -> str:
    assert item.due_date is not None and item.days is not None
    day = short(item.due_date)
    if item.days < 0:
        return f"просрочено на {days_word(-item.days)} ({day})"
    if item.days == 0:
        return f"срок сегодня ({day})"
    if item.days == 1:
        return f"срок завтра ({day})"
    return f"срок через {days_word(item.days)} ({day})"


def line(item: DigestItem, limit: int | None = None, who: bool = True) -> str:
    parts = [what(item, limit)]
    if item.status == Status.BLOCKED:
        parts.append("заблокировано")
    if item.due_date is not None:
        parts.append(when(item))
    if who and item.assignee == "claude":
        parts.append("Claude")
    return ", ".join(parts)


def step(item: DigestItem, limit: int | None = None) -> str:
    """A milestone as a step means its work has not been written down yet."""
    if item.entity != Entity.MILESTONE:
        return line(item, limit)
    if item.status == Status.IN_PROGRESS:
        return line(item, limit) + ": задачи кончились, закрыть этап или дописать"
    return "начать " + line(item, limit)


def _bullet(item: DigestItem, text: str, box: bool = False) -> str:
    return f"- {'[ ] ' if box else ''}**{item.project}**: {text}"


# --- sections -------------------------------------------------------------------


def _start(d: Digest) -> list[str]:
    if d.start is None:
        return ["Ничего не горит и следующих шагов нет."]
    text = line(d.start) if d.start.reason else step(d.start)
    if d.start_for is not None:
        text += f"; так закрывается {line(d.start_for)}"
    return [_bullet(d.start, text)]


def _hot(d: Digest) -> list[str]:
    if not d.hot:
        return ["Ничего не горит."]
    by_project: dict[str, list[DigestItem]] = {}
    for item in d.hot:
        by_project.setdefault(item.project, []).append(item)
    return [
        f"- **{slug}**: " + "; ".join(line(item) for item in items)
        for slug, items in by_project.items()
    ]


def _where(p: ProjectDigest) -> str:
    total = f"всего {round(p.progress * 100)}%"
    if p.stage is None:
        return f"без этапов; {total}"
    name = cell(p.stage.name, 40)
    if p.stage.kind == "current":
        return f"в работе: {name} ({round(p.stage.progress * 100)}%); {total}"
    return f"дальше: {name}; {total}"


def _last(p: ProjectDigest) -> str:
    parts: list[str] = []
    if p.last_session is not None:
        parts.append(f"сессия {short(p.last_session.day)}: {cell(p.last_session.title, 40)}")
    if p.last_commit is not None:
        parts.append(f"коммит {short(p.last_commit)}")
    if p.last_done is not None:
        parts.append(f"закрыто {short(p.last_done.day)}: {cell(p.last_done.title, 40)}")
    return "; ".join(parts) or "ничего"


def _next(p: ProjectDigest) -> str:
    if p.next_step is not None:
        return cell(step(p.next_step, 40), 90)
    if p.open_tasks == 0:
        return "все готово"
    return "нет: открытое заблокировано или на паузе"


def _few(items: list[DigestItem]) -> str:
    named = "; ".join(cell(what(item, 40), 50) for item in items[:IN_CELL])
    more = len(items) - IN_CELL
    return f"{named} и еще {more}" if more > 0 else named


def _table(d: Digest) -> list[str]:
    if not d.projects:
        return ["Активных проектов нет."]
    rows = [
        "| Проект | Где сейчас | Последнее | Следующий шаг | Ждет тебя | Можно Claude |",
        "|---|---|---|---|---|---|",
    ]
    for p in d.projects:
        cells = [p.slug, _where(p), _last(p), _next(p), _few(p.owner), _few(p.claude)]
        rows.append("| " + " | ".join(cells) + " |")
    return rows


def _list(items: list[DigestItem], empty: str, box: bool = False) -> list[str]:
    return [_bullet(item, line(item, who=False), box) for item in items] or [empty]


def _later(d: Digest) -> list[str]:
    return [_bullet(item, step(item)) for item in d.later] or ["Других следующих шагов нет."]


def _date_to_check(item: DigestItem, project_status: str | None) -> str:
    if Status(item.status) in {Status.BACKLOG, Status.PAUSED}:
        return f"{what(item)} - {STATUS_WORDS[Status(item.status)]}, но {when(item)}"
    word = STATUS_WORDS[Status(project_status)] if project_status else "не в работе"
    return f"{what(item)} - {when(item)}, а проект: {word}"


def _quiet(q: Quiet) -> str:
    if q.days is None:
        return f"- **{q.project}**: в работе, но ни одной сессии и коммита"
    return f"- **{q.project}**: в работе, но сессий и коммитов нет {days_word(q.days)}"


def _check(d: Digest) -> list[str]:
    lines = [_bullet(i, _date_to_check(i, d.resting.get(i.project))) for i in d.dates_to_check]
    lines += [_quiet(q) for q in d.quiet]
    return lines or ["Все в порядке."]


def markdown(d: Digest) -> str:
    sections = [
        (
            None,
            [
                f"# Сводка {d.today.strftime('%d.%m.%Y')}",
                "",
                "Собрана orbit из базы без ИИ: проекты, этапы, задачи, сроки, сессии и коммиты."
                f" Горит: просрочено, заблокировано и сроки на {days_word(d.days)} вперед.",
            ],
        ),
        ("С чего начать", _start(d)),
        ("Горит", _hot(d)),
        ("По проектам", _table(d)),
        (
            "Ждет тебя",
            _list(d.owner, "Задач с пометкой нет: `orbit set task <id> --assignee owner`.", True),
        ),
        (
            "Можно поручить Claude",
            _list(d.claude, "Задач с пометкой нет: `orbit set task <id> --assignee claude`."),
        ),
        ("Если все сделано", _later(d)),
        ("Проверить", _check(d)),
    ]
    out: list[str] = []
    for title, body in sections:
        if title is not None:
            out += ["", f"## {title}", ""]
        out += body
    return "\n".join(out) + "\n"


# --- the file -------------------------------------------------------------------


def digest_path(vault: Path) -> Path:
    return vault / INBOX / FILE_NAME


def write_digest(path: Path, text: str) -> bool:
    """The whole file at once, and only when the text differs; True when it was written.

    A half-written file is never seen: the text goes to a neighbor first and replaces it.
    """
    try:
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = path.with_name(path.name + ".tmp")
        fresh.write_text(text, encoding="utf-8", newline="\n")
        os.replace(fresh, path)
    except OSError as exc:
        raise ValidationError(f"the digest was not written to {path}: {exc.strerror}") from None
    return True
