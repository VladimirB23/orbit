/** Projects as planets around today: the nearer the deadline, the nearer; the more attention, the bigger. */
import type { FocusRow } from '@/api/types';
import { type Day, formatDay, MONTHS, toDate } from '@/lib/dates';
import {
  BELT,
  CENTER,
  labelBox,
  orbitRadius,
  type Planet,
  planetsOf,
  RINGS,
  TODAY_RING,
} from '@/lib/orbits';
import { STATUS_LABEL } from '@/lib/status';
import type { TreeItem } from '@/lib/tree';
import { cn } from '@/lib/utils';

interface Props {
  rows: FocusRow[];
  items: TreeItem[];
  today: Day;
  onOpen: (key: string) => void;
}

const percent = (share: number) => `${Math.round(share * 100)}%`;
/** The map is a square container: a thousandth of its side in container units. */
const cq = (units: number) => `${units / 10}cqw`;

function when(planet: Planet, today: Day): string {
  if (planet.days === null) return planet.due ? 'закрыт' : 'без срока';
  if (planet.days < 0) return 'срок прошел';
  return planet.due ? formatDay(planet.due, today) : '';
}

const RING_ANGLES = [-90, -62, -118, -35, -145, 90, 62, 118];

/** The name of a ring goes where no planet and no name of a planet lies. */
function ringLabel(radius: number, planets: Planet[]): { x: number; y: number } {
  for (const degrees of RING_ANGLES) {
    const angle = (degrees * Math.PI) / 180;
    const x = CENTER + radius * Math.cos(angle);
    const y = CENTER + radius * Math.sin(angle);
    const free = planets.every((planet) => {
      const box = labelBox(planet);
      const inBox =
        x > box.left - 60 && x < box.right + 60 && y > box.top - 20 && y < box.bottom + 20;
      return !inBox && Math.hypot(planet.x - x, planet.y - y) > planet.size + 70;
    });
    if (free) return { x, y };
  }
  return { x: CENTER, y: CENTER - radius };
}

export function OrbitMap({ rows, items, today, onOpen }: Props) {
  const planets = planetsOf(rows, items, today);
  if (planets.length === 0) return null;
  const date = toDate(today);
  return (
    <div className="@container relative mx-auto aspect-square w-full max-w-[38rem]">
      <svg
        viewBox="0 0 1000 1000"
        aria-hidden="true"
        className="absolute inset-0 size-full overflow-visible"
      >
        <defs>
          <radialGradient id="orbit-today">
            <stop offset="0" stopColor="var(--sun)" stopOpacity="0.34" />
            <stop offset="1" stopColor="var(--sun)" stopOpacity="0" />
          </radialGradient>
        </defs>
        <circle
          cx={CENTER}
          cy={CENTER}
          r={BELT}
          fill="none"
          stroke="var(--line)"
          strokeWidth="30"
        />
        {RINGS.map(({ days, label }) => {
          const at = ringLabel(orbitRadius(days), planets);
          return (
            <g key={days}>
              <circle
                cx={CENTER}
                cy={CENTER}
                r={orbitRadius(days)}
                fill="none"
                stroke="var(--border)"
                strokeDasharray={days === 28 ? '3 9' : undefined}
              />
              <text
                x={at.x}
                y={at.y + 8}
                textAnchor="middle"
                paintOrder="stroke"
                stroke="var(--card)"
                strokeWidth="10"
                className="fill-muted-foreground text-[24px]"
              >
                {label}
              </text>
            </g>
          );
        })}
        <circle cx={CENTER} cy={CENTER} r={TODAY_RING * 1.7} fill="url(#orbit-today)" />
        <circle cx={CENTER} cy={CENTER} r={TODAY_RING} fill="none" stroke="var(--border)" />
      </svg>
      <div className="pointer-events-none absolute inset-0 grid place-items-center">
        <div className="text-center leading-none">
          <div className="font-semibold text-[2rem] tracking-tight">{date.getDate()}</div>
          <div className="mt-1 text-muted-foreground text-xs">{MONTHS[date.getMonth()]}</div>
        </div>
      </div>
      {planets.map((planet, index) => (
        <PlanetButton
          key={planet.key}
          planet={planet}
          order={index}
          today={today}
          onOpen={onOpen}
        />
      ))}
    </div>
  );
}

interface PlanetProps {
  planet: Planet;
  order: number;
  today: Day;
  onOpen: (key: string) => void;
}

function PlanetButton({ planet, order, today, onOpen }: PlanetProps) {
  const { x, y, size, side, hue, low, share, expected, progress } = planet;
  const right = side === 'right';
  const color = `oklch(0.72 0.14 ${hue})`;
  const late = planet.days !== null && planet.days < 0;
  const about = [
    `${percent(share)} внимания${low && expected !== null ? `, ждали ${percent(expected)}` : ''}`,
    STATUS_LABEL[planet.status].toLowerCase(),
    `готово ${percent(progress)}`,
    when(planet, today),
  ].join(', ');
  const style = {
    top: cq(y - size),
    height: cq(size * 2),
    [right ? 'left' : 'right']: cq(right ? x - size : 1000 - x - size),
    // On a phone the map is as wide as the card: a long name is cut at its edge.
    '--room': cq(right ? 1000 - x + size : x + size),
    // Where the flight starts: from today, in the middle of the map.
    '--fx': (CENTER - x) / 10,
    '--fy': (CENTER - y) / 10,
    animationDelay: `${order * 45}ms`,
  } as React.CSSProperties;
  return (
    <button
      type="button"
      title={`${planet.name}: ${about}`}
      onClick={() => onOpen(planet.key)}
      className={cn(
        'group absolute flex animate-arrive items-center gap-2 rounded-full text-left outline-none @max-[38rem]:max-w-(--room)',
        !right && 'flex-row-reverse text-right',
      )}
      style={style}
    >
      <span
        className="relative block shrink-0 rounded-full group-focus-visible:outline-2 group-focus-visible:outline-ring group-focus-visible:outline-offset-4"
        style={{
          width: cq(size * 2),
          height: cq(size * 2),
          background: `radial-gradient(circle at 32% 28%, oklch(0.93 0.06 ${hue}), ${color} 52%, oklch(0.52 0.14 ${hue}))`,
          boxShadow: `0 0 0 ${cq(size * 0.42)} color-mix(in oklch, ${color} 16%, transparent)`,
        }}
      >
        <svg
          viewBox="0 0 100 100"
          aria-hidden="true"
          className="absolute -inset-[22%] size-[144%] -rotate-90 overflow-visible"
        >
          <circle cx="50" cy="50" r="47" fill="none" stroke="var(--border)" strokeWidth="3" />
          <circle
            cx="50"
            cy="50"
            r="47"
            fill="none"
            stroke="var(--foreground)"
            strokeWidth="3.5"
            strokeLinecap="round"
            pathLength={100}
            strokeDasharray={`${Math.round(progress * 100)} 100`}
          />
        </svg>
        {low && (
          <span className="absolute -inset-[58%] rounded-full border-2 border-sun border-dashed" />
        )}
        {late && <span className="absolute -inset-[30%] rounded-full border-2 border-danger" />}
      </span>
      <span className="min-w-0 whitespace-nowrap leading-tight">
        <span className="block truncate font-medium text-sm group-hover:underline">
          {planet.name}
        </span>
        <span className="block truncate text-muted-foreground text-xs">
          <b className={cn('font-semibold', low ? 'text-sun-ink' : 'text-foreground')}>
            {percent(share)}
          </b>
          {low && expected !== null ? `, ждали ${percent(expected)}` : `, ${when(planet, today)}`}
        </span>
        <span className="sr-only">
          {`, ${STATUS_LABEL[planet.status].toLowerCase()}, готово ${percent(progress)}`}
        </span>
      </span>
    </button>
  );
}
