import {
  BookOpenIcon,
  FilmStripIcon,
  GearSixIcon,
  KeyboardIcon,
  MagnifyingGlassIcon,
  MoonIcon,
  PauseIcon,
  PlayIcon,
  ScrollIcon,
  SunIcon,
  XIcon,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { t } from "../copy";
import { useApp } from "../state/context";

type PaletteItem = {
  id: string;
  label: string;
  hint?: string;
  group: string;
  icon: typeof BookOpenIcon;
  run: () => void;
};

export function CommandPalette() {
  const { bridge, state, dispatch } = useApp();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (state.paletteOpen) {
      setQuery("");
      setSelected(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [state.paletteOpen]);

  const items = useMemo<PaletteItem[]>(() => {
    const list: PaletteItem[] = [
      {
        id: "nav-courses",
        label: t("nav.courses"),
        group: "Navigate",
        icon: BookOpenIcon,
        run: () => {
          dispatch({ type: "tab", tab: "courses" });
          if (state.signedInAs) dispatch({ type: "step", step: "course" });
        },
      },
      {
        id: "nav-library",
        label: t("nav.library"),
        group: "Navigate",
        icon: FilmStripIcon,
        run: () => dispatch({ type: "tab", tab: "library" }),
      },
      {
        id: "nav-settings",
        label: t("nav.settings"),
        group: "Navigate",
        icon: GearSixIcon,
        run: () => dispatch({ type: "tab", tab: "settings" }),
      },
      {
        id: "nav-activity",
        label: t("nav.activity"),
        group: "Navigate",
        icon: ScrollIcon,
        run: () => dispatch({ type: "tab", tab: "activity" }),
      },
    ];

    if (state.download && !state.result) {
      list.push({
        id: "action-pause-resume",
        label: state.download.paused ? t("download.resume") : t("download.pause"),
        hint: state.download.courseTitle ?? undefined,
        group: "Download",
        icon: state.download.paused ? PlayIcon : PauseIcon,
        run: () => {
          void (state.download?.paused ? bridge.resume() : bridge.pause());
        },
      });
    }

    const isDark = document.documentElement.dataset.theme === "dark";
    list.push({
      id: "action-theme",
      label: isDark ? t("settings.theme_light") : t("settings.theme_dark"),
      hint: t("settings.theme"),
      group: "Appearance",
      icon: isDark ? SunIcon : MoonIcon,
      run: () => {
        const nextTheme = isDark ? "light" : "dark";
        void bridge.save_settings({ theme: nextTheme }).then((res) => {
          dispatch({ type: "settings", settings: res.settings });
        });
      },
    });

    list.push({
      id: "action-shortcuts",
      label: t("shortcuts.trigger"),
      hint: "?",
      group: "Help",
      icon: KeyboardIcon,
      run: () => dispatch({ type: "shortcuts", open: true }),
    });

    for (const course of state.library) {
      list.push({
        id: `library-${course.id}`,
        label: course.title,
        hint: t("library.watched_progress", { watched: course.watched_count, total: course.lecture_count }),
        group: t("nav.library"),
        icon: FilmStripIcon,
        run: () => dispatch({ type: "open_player", courseId: course.id }),
      });
    }

    for (const item of state.courses) {
      if (state.library.some((l) => l.id === item.id)) continue;
      list.push({
        id: `course-${item.id}`,
        label: item.title,
        hint: item.status,
        group: t("nav.courses"),
        icon: BookOpenIcon,
        run: () => {
          dispatch({ type: "tab", tab: "courses" });
          if (item.status === "downloading") dispatch({ type: "step", step: "download" });
          else dispatch({ type: "step", step: "course" });
        },
      });
    }

    return list;
  }, [bridge, dispatch, state.courses, state.download, state.library, state.result, state.signedInAs]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items.slice(0, 12);
    return items
      .filter((item) => item.label.toLowerCase().includes(q) || (item.hint ?? "").toLowerCase().includes(q))
      .slice(0, 12);
  }, [items, query]);

  useEffect(() => {
    setSelected(0);
  }, [query]);

  if (!state.paletteOpen) return null;

  function close() {
    dispatch({ type: "palette", open: false });
  }

  function runItem(item: PaletteItem | undefined) {
    if (!item) return;
    close();
    item.run();
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("palette.trigger")}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/45 px-4 pt-[14vh] backdrop-blur-[2px]"
    >
      <div className="card-elevated flex w-full max-w-[540px] flex-col overflow-hidden shadow-xl">
        <div className="flex items-center gap-2.5 border-b border-divider px-4 py-3">
          <MagnifyingGlassIcon size={18} className="shrink-0 text-muted" aria-hidden />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                e.preventDefault();
                close();
              } else if (e.key === "ArrowDown") {
                e.preventDefault();
                setSelected((i) => Math.min(Math.max(filtered.length - 1, 0), i + 1));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setSelected((i) => Math.max(0, i - 1));
              } else if (e.key === "Enter") {
                e.preventDefault();
                runItem(filtered[selected]);
              }
            }}
            placeholder={t("palette.placeholder")}
            aria-label={t("palette.placeholder")}
            className="min-w-0 flex-1 bg-transparent text-[15px] text-text placeholder:text-muted/70 focus:outline-none"
          />
          <button
            type="button"
            onClick={close}
            aria-label="Close"
            className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-control text-muted hover:text-text"
          >
            <XIcon size={16} aria-hidden />
          </button>
        </div>

        <div className="scroll-region max-h-[340px] overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <p className="px-4 py-8 text-center text-caption text-muted">{t("palette.empty")}</p>
          ) : (
            <ul className="flex flex-col gap-0.5">
              {filtered.map((item, idx) => {
                const Icon = item.icon;
                const active = idx === selected;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onMouseEnter={() => setSelected(idx)}
                      onClick={() => runItem(item)}
                      className={`flex w-full cursor-pointer items-center justify-between gap-3 rounded-control px-3 py-2.5 text-left text-[14px] transition-colors ${
                        active ? "bg-accent-soft text-accent-text" : "text-text hover:bg-surface"
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <Icon size={17} className="shrink-0" aria-hidden />
                        <span className="truncate font-medium">{item.label}</span>
                      </span>
                      <span className="shrink-0 text-[12px] text-muted">{item.hint ?? item.group}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
