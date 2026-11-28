/** The one floating control of the app: screens, search, the order of rows, a new project. */
import { Link, useSearch } from '@tanstack/react-router';
import { ChartColumn, ChartGantt, ListTree, Plus, Search, Sun } from 'lucide-react';
import { createContext, useContext } from 'react';
import { emitNewProject } from '@/lib/app-events';
import { cn } from '@/lib/utils';

/** Opens the command palette; the shell owns it. */
export const FindContext = createContext<() => void>(() => {});

/** A control inside the dock: round, no frame, lit on hover. */
export const dockButton =
  'flex h-9 shrink-0 items-center gap-2 rounded-full px-3 text-sm font-normal text-foreground hover:bg-glass data-[state=open]:bg-glass';

/** Lies over the bottom of the content; the content keeps room for it below its last row. */
export function Dock({ children }: { children?: React.ReactNode }) {
  const find = useContext(FindContext);
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-3 z-30 flex justify-center px-3">
      <div className="glass pointer-events-auto flex max-w-full items-center gap-1 overflow-x-auto rounded-full p-1.5">
        <ScreenSwitch />
        <span aria-hidden="true" className="mx-1 h-5 w-px shrink-0 bg-foreground/15 max-sm:mx-0" />
        <button
          type="button"
          title="Найти или открыть (Ctrl+K)"
          className={dockButton}
          onClick={find}
        >
          <Search className="size-4" />
          <span className="max-sm:sr-only">Найти</span>
          <kbd className="rounded-md bg-foreground/8 px-1.5 font-sans text-muted-foreground text-xs leading-5 max-md:hidden">
            Ctrl K
          </kbd>
        </button>
        {children}
        <button
          type="button"
          title="Новый проект (P)"
          className="ml-1 flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-primary px-3.5 font-semibold text-primary-foreground text-sm shadow-[inset_0_1px_0_rgb(255_255_255/0.2)] hover:opacity-90"
          onClick={emitNewProject}
        >
          <Plus className="size-4" />
          <span className="max-sm:sr-only">Новый проект</span>
        </button>
      </div>
    </div>
  );
}

/** Looks at the same projects: the project filter and the open panel stay. */
function ScreenSwitch() {
  const { screen } = useSearch({ strict: false });
  const screens = [
    { value: 'day' as const, label: 'День', key: 'D', Icon: Sun },
    { value: undefined, label: 'Дерево', key: 'G', Icon: ListTree },
    { value: 'timeline' as const, label: 'Таймлайн', key: 'G', Icon: ChartGantt },
    { value: 'analytics' as const, label: 'Аналитика', key: 'A', Icon: ChartColumn },
  ];
  return (
    <nav aria-label="Экран" className="flex shrink-0 gap-0.5 rounded-full bg-foreground/6 p-0.5">
      {screens.map(({ value, label, key, Icon }) => (
        <Link
          key={label}
          to="/"
          search={(now) => ({ ...now, screen: value })}
          aria-current={screen === value ? 'page' : undefined}
          title={`${label} (${key})`}
          className={cn(
            'flex h-8 items-center gap-1.5 rounded-full px-3 text-muted-foreground text-sm hover:text-foreground max-sm:px-2',
            screen === value &&
              'bg-card font-medium text-foreground shadow-[0_1px_3px_rgb(22_30_50/0.14)] dark:bg-white/14',
          )}
        >
          <Icon aria-hidden="true" className="size-4" />
          <span className="max-lg:sr-only">{label}</span>
        </Link>
      ))}
    </nav>
  );
}
