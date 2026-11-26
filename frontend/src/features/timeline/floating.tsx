/** What floats near the pointer: facts about a bar, or the new dates while it is dragged. */
import { type RefObject, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { OrbitGlyph } from '@/components/orbit-glyph';
import { type Day, dayDiff, formatDay, plural } from '@/lib/dates';
import { STATUS_LABEL } from '@/lib/status';
import { barFacts, hint, spanOf, withDates } from '@/lib/timeline';
import type { TreeItem } from '@/lib/tree';
import { cn } from '@/lib/utils';
import type { Move } from './use-schedule';

export interface Hover {
  item: TreeItem;
  x: number;
  y: number;
}

const DELAY_MS = 350;
const card =
  'glass pointer-events-none fixed z-50 max-w-80 rounded-2xl px-4 py-3 text-popover-foreground text-sm';

function near(x: number, y: number): React.CSSProperties {
  const right = x > window.innerWidth - 340;
  const up = y > window.innerHeight - 190;
  return {
    left: right ? undefined : x + 14,
    right: right ? window.innerWidth - x + 14 : undefined,
    top: up ? undefined : y + 18,
    bottom: up ? window.innerHeight - y + 12 : undefined,
  };
}

interface Props {
  tell: RefObject<(hover: Hover | null) => void>;
  move: Move | null;
  /** The panel tells about this row already. */
  selected: string | null;
  today: Day;
  /** Name of the project a row belongs to, by its slug. */
  owner: (slug: string) => string | undefined;
}

export function Floating({ tell, move, selected, today, owner }: Props) {
  const [hover, setHover] = useState<Hover | null>(null);
  useEffect(() => {
    tell.current = setHover;
    const hide = () => setHover(null);
    const events = ['pointerdown', 'keydown', 'wheel', 'blur'] as const;
    for (const name of events) window.addEventListener(name, hide, { passive: true });
    return () => {
      for (const name of events) window.removeEventListener(name, hide);
    };
  }, [tell]);
  // Outside the screen's own containers: they would become the frame for a fixed position.
  return createPortal(
    move?.at ? (
      <NewDates move={move} today={today} />
    ) : hover && !move && hover.item.key !== selected ? (
      <Facts
        key={hover.item.key}
        hover={hover}
        today={today}
        project={hover.item.entity === 'project' ? undefined : owner(hover.item.slug)}
      />
    ) : null,
    document.body,
  );
}

function NewDates({ move, today }: { move: Move; today: Day }) {
  const { item, changes, at } = move;
  if (!at) return null;
  const shown = withDates(item, changes);
  const span = spanOf(shown, today);
  const length = span?.kind === 'bar' && !span.open ? dayDiff(span.end, span.start) + 1 : 0;
  const before = item.dueDate;
  const shift = before && shown.dueDate ? dayDiff(shown.dueDate, before) : 0;
  return (
    <div className={card} style={near(at.x, at.y)}>
      <b className="font-semibold">
        {[shown.startDate, shown.dueDate]
          .flatMap((day) => (day ? formatDay(day, today) : []))
          .join(' – ')}
      </b>
      <span className="text-muted-foreground">
        {length > 0 && `, ${length} ${plural(length, 'день', 'дня', 'дней')}`}
        {shift !== 0 && ` (срок ${shift > 0 ? '+' : '−'}${Math.abs(shift)})`}
      </span>
    </div>
  );
}

function Facts(props: { hover: Hover; today: Day; project: string | undefined }) {
  const { hover, today, project } = props;
  const { item, x, y } = hover;
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setShown(true), DELAY_MS);
    return () => clearTimeout(timer);
  }, []);
  if (!shown) return null;
  const words = hint(item, spanOf(item, today), today);
  const tells = words && (words.bad || item.actualEnd !== null) ? words : null;
  return (
    <div className={cn(card, 'w-80')} style={near(x, y)}>
      <p className="font-semibold text-[1.05rem] leading-snug">{item.title}</p>
      {project && <p className="text-muted-foreground text-xs">{project}</p>}
      <p className="mt-1.5 flex items-center gap-1.5 text-muted-foreground">
        <OrbitGlyph
          status={item.status}
          progress={item.progress ?? undefined}
          className="size-3.5 shrink-0"
        />
        <span>
          <span className="text-foreground">{STATUS_LABEL[item.status]}</span>
          {item.progress !== null && `, ${Math.round(item.progress * 100)}%`}
          {tells && <span className={tells.bad ? 'text-danger' : undefined}>, {tells.text}</span>}
        </span>
      </p>
      <dl className="mt-2.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
        {barFacts(item, today).map(({ label, value, tone }) => (
          <div key={label} className="contents">
            <dt className="text-muted-foreground">{label}</dt>
            <dd
              className={cn(
                'text-right font-medium',
                tone === 'bad' && 'text-danger',
                tone === 'soon' && 'text-sun-ink',
              )}
            >
              {value}
            </dd>
          </div>
        ))}
      </dl>
      {item.note && <p className="mt-2 line-clamp-2 text-muted-foreground">{item.note}</p>}
    </div>
  );
}
