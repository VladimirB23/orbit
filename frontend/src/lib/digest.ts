/** Words of the day screen: the digest of the server said the way the interface speaks (ADR 0012). */
import type { DigestItem, ProjectDigest } from '@/api/types';
import { type Day, formatDay, plural } from './dates';
import { type NodeKey, nodeKey } from './tree';

export const itemKey = (item: Pick<DigestItem, 'entity' | 'id'>): NodeKey =>
  nodeKey(item.entity, item.id);

const days = (n: number) => `${n} ${plural(n, 'день', 'дня', 'дней')}`;

/** "Этап 7. MCP" says itself what it is; otherwise "этап Корзина". */
export function itemTitle(item: Pick<DigestItem, 'entity' | 'title'>): string {
  if (item.entity === 'task') return item.title;
  const kind = item.entity === 'milestone' ? 'этап' : 'проект';
  return item.title.toLowerCase().startsWith(kind) ? item.title : `${kind} ${item.title}`;
}

/** What burns about a row: stuck, late, close. */
export function itemNotes(item: Pick<DigestItem, 'status' | 'days'>): string[] {
  const notes: string[] = [];
  if (item.status === 'blocked') notes.push('заблокировано');
  if (item.days !== null) {
    if (item.days < 0) notes.push(`просрочено на ${days(-item.days)}`);
    else if (item.days === 0) notes.push('срок сегодня');
    else if (item.days === 1) notes.push('срок завтра');
    else notes.push(`срок через ${days(item.days)}`);
  }
  return notes;
}

/** A milestone as a step: its work is not written down yet, or it is all done. */
export function stepTitle(item: Pick<DigestItem, 'entity' | 'title' | 'status'>): string {
  if (item.entity !== 'milestone') return itemTitle(item);
  if (item.status === 'in_progress') return `${itemTitle(item)}: закрыть или дописать задачи`;
  return `Начать: ${itemTitle(item)}`;
}

export function whereText(project: Pick<ProjectDigest, 'stage' | 'progress'>): string {
  const total = `готово ${Math.round(project.progress * 100)}%`;
  const { stage } = project;
  if (!stage) return `без этапов, ${total}`;
  if (stage.kind === 'current') {
    return `${stage.name}: ${Math.round(stage.progress * 100)}%, всего ${total}`;
  }
  return `дальше ${stage.name}, всего ${total}`;
}

export function lastFacts(
  project: Pick<ProjectDigest, 'last_session' | 'last_commit' | 'last_done'>,
  today: Day,
): string[] {
  const facts: string[] = [];
  const { last_session: session, last_commit: commit, last_done: done } = project;
  if (session) facts.push(`сессия ${formatDay(session.day, today)}: ${session.title}`);
  if (commit) facts.push(`коммит ${formatDay(commit, today)}`);
  if (done) facts.push(`закрыто ${formatDay(done.day, today)}: ${done.title}`);
  return facts;
}

export function nextText(project: Pick<ProjectDigest, 'next_step' | 'open_tasks'>): string {
  if (project.next_step) return stepTitle(project.next_step);
  return project.open_tasks === 0 ? 'все готово' : 'открытое заблокировано или на паузе';
}

export function silenceText(quiet: number | null): string {
  return quiet === null
    ? 'в работе, но ни одной сессии и коммита'
    : `в работе, но сессий и коммитов нет ${days(quiet)}`;
}

/** Why a close deadline is odd: nobody has promised the thing yet. */
export function checkText(
  item: Pick<DigestItem, 'status' | 'project'>,
  resting: Record<string, string>,
): string {
  if (item.status === 'backlog') return 'идея, а срок уже есть';
  if (item.status === 'paused') return 'на паузе, а срок идет';
  return resting[item.project] === 'paused' ? 'в проекте на паузе' : 'в проекте-идее';
}

/** The hot rows of one project together, in the order of the fire. */
export function byProject(items: DigestItem[]): { project: string; items: DigestItem[] }[] {
  const groups = new Map<string, DigestItem[]>();
  for (const item of items) groups.set(item.project, [...(groups.get(item.project) ?? []), item]);
  return [...groups].map(([project, list]) => ({ project, items: list }));
}

/** The day screen opens itself once a day, at the first look. */
export const DAY_SEEN_KEY = 'orbit.daySeen';

export function isFirstLookToday(seen: unknown, today: Day): boolean {
  return typeof seen !== 'string' || seen < today;
}
