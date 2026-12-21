# Orbit

[![check](https://github.com/VladimirB23/orbit/actions/workflows/check.yml/badge.svg)](https://github.com/VladimirB23/orbit/actions/workflows/check.yml)

<!-- The link to the Tableau Public dashboard goes here. -->

**Контроль всех проектов в одном месте: и тех, что в работе, и тех, что пока только идеи, вплоть до отдельных сессий с
Claude.** Orbit показывает, что в приоритете, что заброшено, а что можно удалить и забыть. Claude читает и меняет данные
через CLI, экран показывает изменение за две секунды, любую правку можно отменить. [English version](README.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/analytics-dark.png">
  <img alt="Экран аналитики: доля внимания проекта против его приоритета, просрочки, активность по неделям" src="docs/images/analytics-light.png">
</picture>

*Все данные на снимках вымышленные.*

## Для чего

Я веду несколько проектов сразу и держу очередь идей, а большая часть работы идет в сессиях с Claude. Сессии, обещания
и начатое на полпути были разбросаны по папкам и чатам. Orbit держит все на виду:

- **Все в одном дереве:** проекты, этапы и задачи; идеи без папки стоят отдельно, пока не станут проектами.
- **Сессии под контролем:** каждая сессия Claude привязана к проекту, о котором она была, с объемом и командой продолжения.
- **Что в приоритете:** доля сессий и коммитов проекта против доли, которую просит его приоритет.
- **Что можно забыть:** сколько проект стоит без движения, что просрочено, что так и осталось идеей.
- **День за минуту:** `orbit digest` говорит, что горит, где стоит каждый проект, какой следующий шаг и что ждет тебя.
  Строится из данных, без ИИ.

В демо-истории на снимке проект с высшим приоритетом получил 1 сессию из 134 за 90 дней. История сгенерирована, и этот
эффект заложен намеренно; задача экрана - его найти.

## Что посмотреть

| | Где |
| --- | --- |
| **Метрики на чистом SQL**, один файл с комментарием на шаг: оконные функции, рекурсивный календарь, медиана без `MEDIAN`, план и факт по журналу событий | [`domain/sql`](backend/src/orbit/domain/sql), [определения](docs/metrics.md) |
| **Честные пустые состояния.** Мало данных - график говорит, чего не хватает; с периодом без записей ничего не сравнивается | [`test_analytics.py`](backend/tests/test_analytics.py) |
| **Выгрузка звездой** для Tableau: 4 измерения, 4 таблицы фактов, словарь полей; выгрузка настоящих данных помечается как личная | [`export.py`](backend/src/orbit/export.py) |
| **Агент как пользователь.** `--json` у каждой команды, коды ошибок по видам, у каждого изменения есть автор | [`cli`](backend/src/orbit/cli) |
| **Отмена по журналу**, а не из памяти браузера: переживает перезагрузку, возвращает удаленный этап со всем содержимым, не затирает более новые правки | [`undo.py`](backend/src/orbit/domain/undo.py) |
| **Карта орбит.** Проект - планета: ближе к центру - раньше срок, крупнее - больше внимания. Планеты не касаются друг друга, подпись уходит туда, где не закрывает соседей; раскладку проверяют тесты | [`orbits.ts`](frontend/src/lib/orbits.ts) |
| **Сводка без ИИ.** У каждого правила (следующий шаг, что горит, тихий проект) свой тест; одни данные в один день дают один текст | [`digest.py`](backend/src/orbit/domain/digest.py), [ADR 0012](docs/adr/0012-digest.md) |
| **Безопасность без логинов:** только `127.0.0.1`, защита от DNS rebinding и межсайтовых запросов, CSP без чужих скриптов | [`security.py`](backend/src/orbit/api/security.py) |
| **Решения записаны** вместе с отвергнутыми вариантами | [`docs/adr`](docs/adr) |

<details>
<summary>Дерево, таймлайн и день</summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tree-dark.png">
  <img alt="Дерево проектов, этапов и задач со статусами и сроками" src="docs/images/tree-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/timeline-dark.png">
  <img alt="Таймлайн с планом и фактом, опоздания заштрихованы" src="docs/images/timeline-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/day-dark.png">
  <img alt="План на день: с чего начать, что горит, у каждого проекта следующий шаг" src="docs/images/day-light.png">
</picture>

</details>

## Запуск

Windows, [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) и [Node.js](https://nodejs.org) 22.12 или новее.
Python uv поставит сам. В Command Prompt, около трех минут с пустыми кэшами:

```bat
git clone https://github.com/VladimirB23/orbit.git
cd orbit\frontend
npm ci
npm run build
cd ..
bin\orbit seed --demo --half-year
bin\orbit --db data\demo-half-year.db serve
```

Браузер откроет `http://127.0.0.1:8420` на плане дня (первый взгляд за день начинается с него); `G` - дерево и
таймлайн, `A` - аналитика, `D` - снова день. `Ctrl+C` останавливает сервер. Теперь измени что-нибудь из
второго терминала в той же папке и посмотри на страницу:

```bat
bin\orbit --db data\demo-half-year.db task list --open
bin\orbit --db data\demo-half-year.db set project job-search --status paused
bin\orbit --db data\demo-half-year.db undo
bin\orbit --db data\demo-half-year.db digest
```

<details>
<summary>Сводка демо-истории, сокращенно</summary>

```text
# Сводка 28.11.2026

## С чего начать

- **portfolio-site**: Polish the colors (#153); так закрывается этап Dashboard, просрочено на 6 дней (22.11)

## Горит

- **portfolio-site**: этап Dashboard, просрочено на 6 дней (22.11)
- **loyalty-test**: этап Data collection, просрочено на 2 дня (26.11)
- **churn-analysis**: Build the trend chart (#175), заблокировано

## Проверить

- **job-search**: в работе, но сессий и коммитов нет 11 дней
```

</details>

<details>
<summary>Свои данные, ярлыки, выгрузка</summary>

```bat
bin\orbit project add my-project --name "My project" --repo C:\code\my-project
bin\orbit serve
bin\orbit --db data\demo-half-year.db export --csv out\tableau
```

Данные лежат в `data\orbit.db` и в git не попадают. Иконка на рабочем столе, отдельное окно и сервер без консоли
([ADR 0009](docs/adr/0009-desktop-launch.md)); `-WhatIf` покажет, `-Remove` уберет:

```bat
powershell -ExecutionPolicy Bypass -File bin\shortcuts.ps1 -WhatIf
powershell -ExecutionPolicy Bypass -File bin\shortcuts.ps1
```

Необязательный файл `data\orbit.toml`: `vault = 'path\to\Obsidian vault'` включает ссылки на заметки и импорт журналов
сессий, `auto_dates = true` ставит срок запланированному, `digest = true` велит запущенному серверу держать свежим
`Inbox\Сводка.md` в vault. `bin\orbit digest --write` пишет его один раз; `bin\digest-task.ps1` заводит утренний запуск
в планировщике Windows (сначала `-WhatIf`).

</details>

## Как устроено

```mermaid
flowchart LR
    person([Человек]) --> ui[React UI]
    agent([Claude]) --> cli[Typer CLI]
    ui -- REST --> api[FastAPI]
    api -. SSE: данные изменились .-> ui
    api --> domain[Домен: правила, журнал, отмена]
    cli --> domain
    domain --> db[(SQLite)]
    git[git папок проектов] --> domain
    journals[журналы сессий] --> domain
    db --> sql[Метрики на SQL] --> ui
    sql --> csv[CSV, звезда] --> tableau[Tableau]
```

У API и CLI один доменный слой, поэтому каждое правило живет в одном месте. Типы TypeScript генерируются из схемы API:
устарели - падает тест.

Python 3.13, FastAPI, SQLAlchemy 2, Alembic, SQLite · React 19, TypeScript, TanStack, Tailwind, shadcn/ui · uv, ruff,
mypy strict, pytest, Vitest, Playwright, axe.

`sh bin/check` в Git Bash (или `bin\check`) запускает то же, что CI, параллельно: линт, типы, поиск секретов, больше
650 тестов бэкенда, 230 тестов фронта и 135 сценариев в Edge, включая доступность в обеих темах. `--fast` - без браузера.
Как изменение идет от идеи до выпуска: [`docs/standard.md`](docs/standard.md).

## Ограничения

- Один человек, один компьютер. Нет учетных записей, облака и телефона.
- Разработан и проверен только на Windows. Сервер может заработать и на других системах, ярлыки - нет.
- Сессии берутся из журналов, которые ведет хук Claude Code; сам хук в репозиторий не входит, формат описан в
  [`journal.py`](backend/src/orbit/journal.py). Без журналов считаются коммиты.
- Внимание измеряется числом сессий и коммитов, а не часами: сессия может висеть открытой сутками.
- Дальше: дашборд в Tableau Public на тех же демо-данных, MCP-сервер, планер на день.

## Кто что делал

Идея, требования и выбор вариантов мои; большую часть кода написал Claude Code под моим управлением, этап за этапом,
поэтому в коммитах указан соавтор. Orbit нужен как раз для такой работы, и собственную разработку он вел сам.

[MIT](LICENSE). Компоненты в `frontend/src/components/ui` взяты из [shadcn/ui](https://ui.shadcn.com) (MIT) и изменены.
