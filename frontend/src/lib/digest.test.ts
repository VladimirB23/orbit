import { describe, expect, it } from 'vitest';
import type { DigestItem, ProjectDigest } from '@/api/types';
import {
  byProject,
  checkText,
  isFirstLookToday,
  itemKey,
  itemNotes,
  itemTitle,
  lastFacts,
  nextText,
  silenceText,
  stepTitle,
  whereText,
} from './digest';

const TODAY = '2026-11-28';

const item = (data: Partial<DigestItem>): DigestItem => ({
  entity: 'task',
  id: 1,
  project: 'a',
  title: 'T',
  status: 'planned',
  priority: 0,
  due_date: null,
  days: null,
  reason: null,
  assignee: null,
  ...data,
});

describe('digest words', () => {
  it('names a row and keys it like the tree', () => {
    expect(itemKey(item({ entity: 'milestone', id: 7 }))).toBe('milestone-7');
    expect(itemTitle(item({ title: 'Fix it' }))).toBe('Fix it');
    expect(itemTitle(item({ entity: 'milestone', title: 'Cart' }))).toBe('этап Cart');
    expect(itemTitle(item({ entity: 'milestone', title: 'Этап 7. MCP' }))).toBe('Этап 7. MCP');
    expect(itemTitle(item({ entity: 'project', title: 'Shop' }))).toBe('проект Shop');
  });

  it('says why a row burns', () => {
    expect(itemNotes(item({ days: -2 }))).toEqual(['просрочено на 2 дня']);
    expect(itemNotes(item({ days: 0 }))).toEqual(['срок сегодня']);
    expect(itemNotes(item({ days: 1 }))).toEqual(['срок завтра']);
    expect(itemNotes(item({ days: 5 }))).toEqual(['срок через 5 дней']);
    expect(itemNotes(item({ status: 'blocked', days: -21 }))).toEqual([
      'заблокировано',
      'просрочено на 21 день',
    ]);
    expect(itemNotes(item({}))).toEqual([]);
  });

  it('turns a milestone into a step', () => {
    const stage = item({ entity: 'milestone', title: 'Cart' });
    expect(stepTitle(stage)).toBe('Начать: этап Cart');
    expect(stepTitle({ ...stage, status: 'in_progress' })).toBe(
      'этап Cart: закрыть или дописать задачи',
    );
    expect(stepTitle(item({ title: 'Pay' }))).toBe('Pay');
  });

  it('tells where a project stands and what was last', () => {
    const stage = {
      id: 1,
      name: 'Cart',
      status: 'in_progress',
      progress: 0.25,
      kind: 'current',
    } as const;
    const project: Pick<ProjectDigest, 'stage' | 'progress'> = { progress: 0.5, stage };
    expect(whereText(project)).toBe('Cart: 25%, всего готово 50%');
    expect(whereText({ ...project, stage: { ...stage, kind: 'next' } })).toBe(
      'дальше Cart, всего готово 50%',
    );
    expect(whereText({ progress: 1, stage: null })).toBe('без этапов, готово 100%');
    expect(
      lastFacts(
        {
          last_session: { external_id: 's', title: 'Plan', day: TODAY },
          last_commit: '2026-11-27',
          last_done: null,
        },
        TODAY,
      ),
    ).toEqual(['сессия сегодня: Plan', 'коммит вчера']);
  });

  it('says when there is no step', () => {
    expect(nextText({ next_step: null, open_tasks: 0 })).toBe('все готово');
    expect(nextText({ next_step: null, open_tasks: 2 })).toBe(
      'открытое заблокировано или на паузе',
    );
    expect(nextText({ next_step: item({ title: 'Go' }), open_tasks: 1 })).toBe('Go');
    expect(silenceText(null)).toBe('в работе, но ни одной сессии и коммита');
    expect(silenceText(9)).toBe('в работе, но сессий и коммитов нет 9 дней');
  });

  it('keeps the hot rows of a project together', () => {
    const groups = byProject([
      item({ id: 1, project: 'a' }),
      item({ id: 2, project: 'b' }),
      item({ id: 3, project: 'a' }),
    ]);
    expect(groups.map((g) => [g.project, g.items.map((i) => i.id)])).toEqual([
      ['a', [1, 3]],
      ['b', [2]],
    ]);
  });

  it('says why a close deadline is odd', () => {
    expect(checkText(item({ status: 'backlog' }), {})).toBe('идея, а срок уже есть');
    expect(checkText(item({ status: 'paused' }), {})).toBe('на паузе, а срок идет');
    expect(checkText(item({ project: 'x' }), { x: 'paused' })).toBe('в проекте на паузе');
    expect(checkText(item({ project: 'x' }), { x: 'backlog' })).toBe('в проекте-идее');
  });

  it('opens the day once a day', () => {
    expect(isFirstLookToday(null, TODAY)).toBe(true);
    expect(isFirstLookToday('2026-11-27', TODAY)).toBe(true);
    expect(isFirstLookToday(TODAY, TODAY)).toBe(false);
    expect(isFirstLookToday(42, TODAY)).toBe(true);
  });
});
