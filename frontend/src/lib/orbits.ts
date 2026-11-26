/**
 * The orbit map of the analytics: every project is a planet around today. The nearer its
 * deadline, the nearer the orbit; the more attention it got, the bigger the planet. Numbers are
 * in a 1000 x 1000 square with today in the middle. No React.
 */
import type { FocusRow, Status } from '@/api/types';
import { type Day, dayDiff } from './dates';
import { isClosed } from './status';
import { type NodeKey, nodeKey, type TreeItem } from './tree';

export const CENTER = 500;
/** The circle of today: a missed deadline is inside it. */
export const TODAY_RING = 92;
/** Days that the rings show; a later deadline waits at the edge. */
export const HORIZON = 28;
const EDGE = 360;
const LATER = 395;
/** No deadline or already closed: the outer belt. */
export const BELT = 440;
const MIN_SIZE = 13;
const MAX_SIZE = 46;
const GAP = 10;

export const RINGS = [
  { days: 7, label: 'неделя' },
  { days: 14, label: '2 недели' },
  { days: 28, label: '4 недели' },
] as const;

export interface Planet {
  key: NodeKey;
  name: string;
  status: Status;
  /** Share of attention and what the priority asked for, 0..1. */
  share: number;
  expected: number | null;
  low: boolean;
  progress: number;
  due: Day | null;
  /** Days to the deadline; null for the belt. */
  days: number | null;
  x: number;
  y: number;
  /** Radius. */
  size: number;
  /** Where the name goes, so it points away from the middle. */
  side: 'left' | 'right';
  /** Color of the planet: who it is, not how it is. */
  hue: number;
}

export function orbitRadius(days: number | null): number {
  if (days === null) return BELT;
  if (days < 0) return TODAY_RING * 0.55;
  if (days > HORIZON) return LATER;
  return TODAY_RING + ((EDGE - TODAY_RING) * days) / HORIZON;
}

const sizeOf = (share: number) => Math.min(MAX_SIZE, MIN_SIZE + Math.sqrt(Math.max(0, share)) * 52);

const GOLDEN = (137.508 * Math.PI) / 180;

export function planetsOf(rows: FocusRow[], items: TreeItem[], today: Day): Planet[] {
  const bySlug = new Map(items.map((item) => [item.slug, item]));
  const placed = rows
    .filter((row) => !row.future && !row.archived)
    .map((row) => {
      const item = bySlug.get(row.slug);
      const due = item?.dueDate ?? null;
      const days = due && !isClosed(row.status) ? dayDiff(due, today) : null;
      return {
        key: item?.key ?? nodeKey('project', row.id),
        name: row.name,
        status: row.status,
        share: row.share,
        expected: row.expected,
        low: row.attention === 'low',
        progress: item?.progress ?? 0,
        due,
        days,
        orbit: orbitRadius(days),
        size: sizeOf(row.share),
        angle: 0,
        hue: (row.id * 137.508 + 25) % 360,
      };
    })
    // Inner orbits first: they have the least room.
    .sort((a, b) => a.orbit - b.orbit || b.share - a.share || a.name.localeCompare(b.name));

  placed.forEach((planet, index) => {
    planet.angle = -Math.PI / 2 + index * GOLDEN;
  });
  const at = (p: (typeof placed)[number]) => ({
    x: CENTER + p.orbit * Math.cos(p.angle),
    y: CENTER + p.orbit * Math.sin(p.angle),
  });
  // Planets that touch slide apart along their orbits, a little at a time.
  for (let round = 0; round < 400; round++) {
    let moved = false;
    for (let i = 0; i < placed.length; i++) {
      for (let j = i + 1; j < placed.length; j++) {
        const a = placed[i];
        const b = placed[j];
        if (!a || !b) continue;
        const pa = at(a);
        const pb = at(b);
        const need = a.size + b.size + GAP;
        const distance = Math.hypot(pa.x - pb.x, pa.y - pb.y);
        if (distance >= need) continue;
        moved = true;
        const turn = Math.atan2(Math.sin(b.angle - a.angle), Math.cos(b.angle - a.angle));
        const way = turn >= 0 ? 1 : -1;
        const push = (need - distance) / 2 + 1;
        a.angle -= (way * push) / Math.max(a.orbit, 30);
        b.angle += (way * push) / Math.max(b.orbit, 30);
      }
    }
    if (!moved) break;
  }

  const planets: Planet[] = placed.map(({ orbit, angle, ...planet }) => {
    const x = CENTER + orbit * Math.cos(angle);
    const y = CENTER + orbit * Math.sin(angle);
    const side: Planet['side'] = x >= CENTER ? 'right' : 'left';
    return { ...planet, x, y, side };
  });
  // Bigger planets choose first: the outward side, unless the other one covers less.
  const order = [...planets].sort((a, b) => b.size - a.size);
  const taken: Box[] = [];
  for (const planet of order) {
    const other: Planet['side'] = planet.side === 'right' ? 'left' : 'right';
    const cost = (side: Planet['side']) => {
      const box = labelBox({ ...planet, side });
      const planetsHit = planets
        .filter((p) => p !== planet)
        .reduce((sum, p) => sum + circleOverlap(box, p), 0);
      return planetsHit * 4 + taken.reduce((sum, t) => sum + boxOverlap(box, t), 0);
    };
    if (cost(other) < cost(planet.side)) planet.side = other;
    taken.push(labelBox(planet));
  }
  return planets;
}

export interface Box {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

/** Where the name of a planet is drawn, in the same units: a guess by its length. */
export function labelBox(planet: Pick<Planet, 'x' | 'y' | 'size' | 'side' | 'name'>): Box {
  const width = planet.name.length * 13 + 16;
  const from = planet.side === 'right' ? planet.x + planet.size + 10 : planet.x - planet.size - 10;
  const [left, right] = planet.side === 'right' ? [from, from + width] : [from - width, from];
  return { left, right, top: planet.y - 34, bottom: planet.y + 34 };
}

/** How deep a planet goes into a box; 0 when apart. */
function circleOverlap(box: Box, planet: Pick<Planet, 'x' | 'y' | 'size'>): number {
  const nearX = Math.max(box.left, Math.min(planet.x, box.right));
  const nearY = Math.max(box.top, Math.min(planet.y, box.bottom));
  return Math.max(0, planet.size - Math.hypot(planet.x - nearX, planet.y - nearY));
}

function boxOverlap(a: Box, b: Box): number {
  const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return x > 0 && y > 0 ? (x * y) / 100 : 0;
}
