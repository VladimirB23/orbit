/** The day: where to begin, what burns, every active project in one line (ADR 0012). */
import { useDigest } from '@/api/queries';
import type { Digest, DigestItem, ProjectDigest } from '@/api/types';
import { Button } from '@/components/ui/button';
import { type Day, formatDate } from '@/lib/dates';
import {
  byProject,
  checkText,
  itemKey,
  itemNotes,
  itemTitle,
  lastFacts,
  nextText,
  silenceText,
  stepTitle,
  whereText,
} from '@/lib/digest';
import { cn } from '@/lib/utils';

interface Props {
  today: Day;
  /** slug -> name: the digest names projects by slug. */
  names: Map<string, string>;
  onOpen: (key: string) => void;
}

export function DayView({ today, names, onOpen }: Props) {
  const { data, isError, refetch } = useDigest();
  const name = (slug: string) => names.get(slug) ?? slug;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-5xl px-4 pt-5 pb-24">
        <h2 className="font-semibold text-2xl tracking-tight">План на {formatDate(today)}</h2>
        <p className="mt-1 text-muted-foreground text-sm">
          Собран из проектов, сроков, сессий и коммитов, без ИИ. Горит: просрочено, заблокировано и
          сроки на {data?.days ?? 3} дня вперед.
        </p>
        {data ? (
          <Body data={data} name={name} onOpen={onOpen} today={today} />
        ) : isError ? (
          <div className="flex flex-col items-start gap-3 py-10 text-muted-foreground">
            <p>Сводку не получилось собрать: сервер не ответил.</p>
            <Button onClick={() => void refetch()}>Собрать еще раз</Button>
          </div>
        ) : (
          <div role="status" className="mt-6 h-40 animate-pulse rounded-xl bg-raised/70">
            <span className="sr-only">Собираю сводку</span>
          </div>
        )}
      </div>
    </div>
  );
}

interface BodyProps {
  data: Digest;
  today: Day;
  name: (slug: string) => string;
  onOpen: (key: string) => void;
}

function Body({ data, today, name, onOpen }: BodyProps) {
  const open = (item: DigestItem) => onOpen(itemKey(item));
  return (
    <>
      <section aria-label="С чего начать" className="mt-5 rounded-xl bg-sun-wash px-5 py-4">
        <p className="text-sm text-sun-ink">С чего начать</p>
        {data.start ? (
          <p className="mt-1 text-lg leading-snug">
            <span className="text-muted-foreground">{name(data.start.project)}: </span>
            <ItemButton item={data.start} step={!data.start.reason} onOpen={open} big />
            {data.start_for && (
              <span className="block text-muted-foreground text-sm">
                так закрывается {itemTitle(data.start_for)}, {itemNotes(data.start_for).join(', ')}
              </span>
            )}
          </p>
        ) : (
          <p className="mt-1 text-lg">Ничего не горит, и следующих шагов нет.</p>
        )}
      </section>

      <Section title="Горит" empty="Ничего не горит." count={data.hot.length}>
        <ul className="space-y-2">
          {byProject(data.hot).map(({ project, items }) => (
            <li key={project}>
              <span className="font-semibold">{name(project)}</span>
              <ul className="mt-0.5 space-y-0.5 pl-4">
                {items.map((item) => (
                  <li key={itemKey(item)}>
                    <ItemButton item={item} onOpen={open} />
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </Section>

      <div className="grid gap-x-8 md:grid-cols-2">
        <Section
          title="Ждет тебя"
          empty="Задач с пометкой нет: orbit set task <id> --assignee owner."
          count={data.owner.length}
        >
          <Items items={data.owner} name={name} onOpen={open} />
        </Section>
        <Section
          title="Можно поручить Claude"
          empty="Задач с пометкой нет: orbit set task <id> --assignee claude."
          count={data.claude.length}
        >
          <Items items={data.claude} name={name} onOpen={open} />
        </Section>
      </div>

      <Section title="По проектам" empty="Активных проектов нет." count={data.projects.length}>
        <div className="grid gap-3 md:grid-cols-2">
          {data.projects.map((project) => (
            <ProjectCard
              key={project.slug}
              project={project}
              today={today}
              onOpen={open}
              onProject={onOpen}
            />
          ))}
        </div>
      </Section>

      <Section
        title="Если все сделано"
        empty="Других следующих шагов нет."
        count={data.later.length}
      >
        <Items items={data.later} name={name} onOpen={open} step />
      </Section>

      <Section
        title="Проверить"
        empty="Все в порядке."
        count={data.dates_to_check.length + data.quiet.length}
      >
        <ul className="space-y-1">
          {data.dates_to_check.map((item) => (
            <li key={itemKey(item)}>
              <span className="text-muted-foreground">{name(item.project)}: </span>
              <ItemButton item={item} onOpen={open} />
              <span className="text-muted-foreground"> · {checkText(item, data.resting)}</span>
            </li>
          ))}
          {data.quiet.map((quiet) => (
            <li key={quiet.project}>
              <span className="font-medium">{quiet.name}</span>
              <span className="text-muted-foreground">: {silenceText(quiet.days)}</span>
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}

function Section({
  title,
  empty,
  count,
  children,
}: {
  title: string;
  empty: string;
  count: number;
  children: React.ReactNode;
}) {
  return (
    <section aria-label={title} className="mt-7">
      <h3 className="mb-2 font-semibold">
        {title}
        {count > 0 && <span className="ml-2 font-normal text-muted-foreground">{count}</span>}
      </h3>
      {count > 0 ? children : <p className="text-muted-foreground">{empty}</p>}
    </section>
  );
}

function Items({
  items,
  name,
  onOpen,
  step = false,
}: {
  items: DigestItem[];
  name: (slug: string) => string;
  onOpen: (item: DigestItem) => void;
  step?: boolean;
}) {
  return (
    <ul className="space-y-1">
      {items.map((item) => (
        <li key={itemKey(item)}>
          <span className="text-muted-foreground">{name(item.project)}: </span>
          <ItemButton item={item} step={step} onOpen={onOpen} />
        </li>
      ))}
    </ul>
  );
}

/** A row of the digest opens the same panel as in the tree. */
function ItemButton({
  item,
  onOpen,
  step = false,
  big = false,
}: {
  item: DigestItem;
  onOpen: (item: DigestItem) => void;
  step?: boolean;
  big?: boolean;
}) {
  const notes = itemNotes(item);
  const late = item.days !== null && item.days < 0;
  return (
    <>
      <button
        type="button"
        className={cn('text-left hover:underline', big ? 'font-semibold' : 'font-medium')}
        onClick={() => onOpen(item)}
      >
        {step ? stepTitle(item) : itemTitle(item)}
      </button>
      {notes.length > 0 && (
        <span className={cn('text-sm', late ? 'text-danger' : 'text-muted-foreground')}>
          {' '}
          {notes.join(', ')}
        </span>
      )}
      {item.assignee === 'claude' && <span className="text-muted-foreground text-sm"> Claude</span>}
    </>
  );
}

function ProjectCard({
  project,
  today,
  onOpen,
  onProject,
}: {
  project: ProjectDigest;
  today: Day;
  onOpen: (item: DigestItem) => void;
  onProject: (key: string) => void;
}) {
  const facts = lastFacts(project, today);
  const step = project.next_step;
  return (
    <article
      aria-label={project.name}
      className={cn(
        'rounded-xl border border-border bg-card px-4 py-3',
        project.hot.length > 0 && 'border-l-4 border-l-sun',
      )}
    >
      <button
        type="button"
        className="text-left font-semibold hover:underline"
        onClick={() => onProject(itemKey({ entity: 'project', id: project.id }))}
      >
        {project.name}
      </button>
      <p className="text-muted-foreground text-sm">{whereText(project)}</p>
      <p className="mt-2 text-sm">
        <span className="text-muted-foreground">Дальше: </span>
        {step ? <ItemButton item={step} step onOpen={onOpen} /> : <span>{nextText(project)}</span>}
      </p>
      <p className="mt-1 text-muted-foreground text-sm">
        {facts.length > 0 ? facts.join(' · ') : 'ни сессий, ни коммитов, ничего не закрыто'}
      </p>
    </article>
  );
}
