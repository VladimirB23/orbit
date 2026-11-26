import { describe, expect, it } from 'vitest';
import { focusRow, project, tree } from '@/test-data';
import { BELT, labelBox, orbitRadius, planetsOf, TODAY_RING } from './orbits';
import { buildItems } from './tree';

const TODAY = '2026-11-24';

function setup(list: { id: number; due?: string; share?: number; status?: 'done' | 'paused' }[]) {
  const items = buildItems(
    tree(
      list.map(({ id, due, status }) =>
        project(id, { slug: `p${id}`, due_date: due ?? null, status: status ?? 'in_progress' }),
      ),
      TODAY,
    ),
  );
  const rows = list.map(({ id, share, status }) =>
    focusRow({
      id,
      slug: `p${id}`,
      name: `P${id}`,
      share: share ?? 0.1,
      status: status ?? 'in_progress',
    }),
  );
  return { items, rows };
}
const byName = (planets: ReturnType<typeof planetsOf>) =>
  Object.fromEntries(planets.map((planet) => [planet.name, planet]));

describe('orbitRadius', () => {
  it('grows with the days left and stops at the edge', () => {
    expect(orbitRadius(0)).toBe(TODAY_RING);
    expect(orbitRadius(7)).toBeLessThan(orbitRadius(14));
    expect(orbitRadius(-3)).toBeLessThan(TODAY_RING);
    expect(orbitRadius(60)).toBeLessThan(BELT);
    expect(orbitRadius(60)).toBe(orbitRadius(90));
    expect(orbitRadius(null)).toBe(BELT);
  });
});

describe('planetsOf', () => {
  it('puts nearer deadlines nearer; late inside today; no deadline and closed on the belt', () => {
    const { items, rows } = setup([
      { id: 1, due: '2026-11-27' },
      { id: 2, due: '2026-12-10' },
      { id: 3, due: '2026-11-20' },
      { id: 4 },
      { id: 5, due: '2026-11-30', status: 'done' },
    ]);
    const planets = byName(planetsOf(rows, items, TODAY));
    const distance = (name: string) => {
      const planet = planets[name];
      return planet ? Math.hypot(planet.x - 500, planet.y - 500) : Number.NaN;
    };
    expect(distance('P1')).toBeLessThan(distance('P2'));
    expect(distance('P3')).toBeLessThan(TODAY_RING);
    expect(planets.P3?.days).toBe(-4);
    expect(distance('P4')).toBeCloseTo(BELT, 0);
    expect(distance('P5')).toBeCloseTo(BELT, 0);
    expect(planets.P1?.key).toBe('project-1');
  });

  it('gives more attention a bigger planet, never too small to point at', () => {
    const { items, rows } = setup([
      { id: 1, share: 0.4 },
      { id: 2, share: 0.05 },
      { id: 3, share: 0 },
    ]);
    const planets = byName(planetsOf(rows, items, TODAY));
    expect(planets.P1?.size).toBeGreaterThan(planets.P2?.size ?? 0);
    expect(planets.P3?.size).toBeGreaterThanOrEqual(12);
  });

  it('keeps planets apart even when deadlines are the same', () => {
    const list = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((id) => ({
      id,
      due: '2026-11-28',
      share: id / 50,
    }));
    const { items, rows } = setup(list);
    const planets = planetsOf(rows, items, TODAY);
    for (const a of planets) {
      for (const b of planets) {
        if (a === b) continue;
        expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(a.size + b.size);
      }
    }
    expect(planetsOf(rows, items, TODAY)).toEqual(planets);
  });

  it('leaves out future and archived projects and marks low attention', () => {
    const { items } = setup([{ id: 1 }, { id: 2 }, { id: 3 }]);
    const rows = [
      focusRow({ id: 1, slug: 'p1', name: 'P1', attention: 'low', expected: 0.2 }),
      focusRow({ id: 2, slug: 'p2', name: 'P2', future: true }),
      focusRow({ id: 3, slug: 'p3', name: 'P3', archived: true }),
    ];
    const planets = planetsOf(rows, items, TODAY);
    expect(planets.map((planet) => planet.name)).toEqual(['P1']);
    expect(planets[0]?.low).toBe(true);
    expect(planets[0]?.side).toMatch(/left|right/);
  });
});

describe('labels', () => {
  it('put a name on the side where it covers no other planet', () => {
    const list = [
      { id: 1, due: '2026-12-01', share: 0.25 },
      { id: 2, due: '2026-12-09', share: 0.14 },
      { id: 3, due: '2026-12-03', share: 0.21 },
      { id: 4, due: '2026-12-15', share: 0.15 },
      { id: 5, due: '2026-11-29', share: 0.09 },
      { id: 6, share: 0.03 },
      { id: 7, due: '2026-12-20', share: 0.04 },
    ];
    const { items, rows } = setup(list);
    const named = rows.map((row) => ({ ...row, name: `Project number ${row.id} with a name` }));
    const planets = planetsOf(named, items, TODAY);
    for (const planet of planets) {
      const box = labelBox(planet);
      for (const other of planets) {
        if (other === planet) continue;
        const nearX = Math.max(box.left, Math.min(other.x, box.right));
        const nearY = Math.max(box.top, Math.min(other.y, box.bottom));
        expect(Math.hypot(other.x - nearX, other.y - nearY)).toBeGreaterThanOrEqual(other.size);
      }
    }
  });
});
