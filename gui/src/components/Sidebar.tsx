import {
  BookOpenIcon,
  DownloadSimpleIcon,
  FilmStripIcon,
  GearSixIcon,
  MagnifyingGlassIcon,
  ScrollIcon,
  UserCheckIcon,
} from "@phosphor-icons/react";
import { t } from "../copy";
import { useApp } from "../state/context";
import { finishedCount, type Tab } from "../state/store";
import { AppLogo } from "./AppLogo";

export function Sidebar() {
  const { state, dispatch } = useApp();
  const activeCount = state.courses.filter((c) => c.status === "downloading" || c.status === "queued").length;
  const issueLogs = state.logs.filter((l) => l.level === "WARNING" || l.level === "ERROR").length;
  const isDownloading = state.download != null && state.result == null;
  const downloadDone = state.download ? finishedCount(state.download) : 0;
  const downloadTotal = state.download ? state.download.lectures.length : 0;

  function selectTab(tab: Tab) {
    if (tab === "courses") {
      // Return to the courses dashboard (keep active download running in background)
      dispatch({ type: "tab", tab: "courses" });
      if (state.signedInAs && state.step !== "course") {
        dispatch({ type: "step", step: "course" });
      }
      return;
    }
    dispatch({ type: "tab", tab });
  }

  const navItems: {
    id: Tab;
    label: string;
    icon: typeof BookOpenIcon;
    badge?: number;
    activeDot?: boolean;
  }[] = [
    {
      id: "courses",
      label: t("nav.courses"),
      icon: BookOpenIcon,
      badge: state.courses.length || undefined,
      activeDot: activeCount > 0 || isDownloading,
    },
    {
      id: "library",
      label: t("nav.library"),
      icon: FilmStripIcon,
      badge: state.library.length || undefined,
    },
    {
      id: "settings",
      label: t("nav.settings"),
      icon: GearSixIcon,
    },
  ];

  return (
    <aside
      aria-label={t("app.name")}
      className="flex w-[224px] shrink-0 flex-col justify-between px-3 py-4 select-none"
    >
      <div className="flex flex-col gap-4">
        {/* Brand */}
        <div className="flex items-center gap-2.5 px-2.5 pt-1">
          <AppLogo size={26} />
          <div className="min-w-0">
            <div className="truncate text-[15px] font-semibold tracking-[-0.015em] text-text">{t("app.name")}</div>
            {state.signedInAs && (
              <button
                type="button"
                onClick={() => dispatch({ type: "tab", tab: "settings" })}
                className="mt-0.5 flex max-w-full cursor-pointer items-center gap-1 truncate text-[12px] text-muted transition-colors duration-[var(--duration)] hover:text-text"
                title={t("sign_in.signed_in_as", { name: state.signedInAs })}
              >
                <UserCheckIcon className="h-3 w-3 shrink-0 text-accent-text" aria-hidden="true" />
                <span className="truncate">{state.signedInAs}</span>
              </button>
            )}
          </div>
        </div>

        {/* Quick Search / Command Palette trigger */}
        <button
          type="button"
          onClick={() => dispatch({ type: "palette", open: true })}
          className="flex h-9 w-full cursor-pointer items-center justify-between gap-2 rounded-control border border-divider bg-surface/70 px-3 text-[13px] text-muted transition-colors duration-[var(--duration)] hover:border-line-hover hover:text-text"
        >
          <span className="flex items-center gap-2 truncate">
            <MagnifyingGlassIcon size={15} className="shrink-0" aria-hidden />
            <span className="truncate">{t("palette.trigger")}</span>
          </span>
          <kbd className="rounded border border-divider bg-bg px-1.5 py-0.5 font-mono text-[10px] text-muted">
            Ctrl+K
          </kbd>
        </button>

        {/* Primary navigation */}
        <nav className="flex flex-col gap-1" aria-label="Main">
          {navItems.map(({ id, label, icon: Icon, badge, activeDot }) => {
            const active = state.tab === id || (id === "settings" && state.tab === "about");
            return (
              <button
                key={id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => selectTab(id)}
                className={`flex h-10 w-full cursor-pointer items-center justify-between rounded-control px-3 text-[14px] font-medium transition-colors duration-[var(--duration)] ${
                  active
                    ? "bg-surface text-text shadow-xs ring-1 ring-divider"
                    : "text-muted hover:bg-surface/60 hover:text-text"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon
                    size={17}
                    className={`shrink-0 ${active ? "text-accent-text" : "text-muted"}`}
                    aria-hidden="true"
                  />
                  <span>{label}</span>
                </span>
                <span className="flex items-center gap-1.5">
                  {activeDot && <span className="h-2 w-2 rounded-full bg-accent animate-pulse" aria-hidden="true" />}
                  {badge != null && (
                    <span className="rounded-full bg-bg px-2 py-0.5 font-mono text-[12px] text-muted tabular-nums">
                      {badge}
                    </span>
                  )}
                </span>
              </button>
            );
          })}
        </nav>

        {/* Active download indicator when navigated away */}
        {isDownloading && state.download && !(state.tab === "courses" && state.step === "download") && (
          <button
            type="button"
            onClick={() => dispatch({ type: "step", step: "download" })}
            className="mx-0.5 flex cursor-pointer flex-col gap-1.5 rounded-panel border border-divider bg-surface p-3 text-left transition-colors duration-[var(--duration)] hover:border-line-hover"
          >
            <div className="flex items-center justify-between gap-2 text-[12px] font-medium text-accent-text">
              <span className="flex items-center gap-1.5">
                <DownloadSimpleIcon className="h-3.5 w-3.5" aria-hidden="true" />
                {state.download.paused ? t("download.paused_title") : t("download.title")}
              </span>
              <span className="font-mono tabular-nums">
                {downloadDone}/{downloadTotal}
              </span>
            </div>
            <p className="truncate text-[13px] font-medium text-text">
              {state.download.courseTitle ?? state.course?.title ?? t("steps.course")}
            </p>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-track">
              <div
                className="h-full rounded-full bg-accent transition-[width] duration-300"
                style={{ width: `${downloadTotal ? Math.round((downloadDone / downloadTotal) * 100) : 0}%` }}
              />
            </div>
          </button>
        )}
      </div>

      {/* Bottom footer: Activity log + version */}
      <div className="flex flex-col gap-1 border-t border-divider pt-3">
        <button
          type="button"
          aria-current={state.tab === "activity" ? "page" : undefined}
          onClick={() => dispatch({ type: "tab", tab: "activity" })}
          className={`flex h-9 w-full cursor-pointer items-center justify-between rounded-control px-3 text-[13.5px] font-medium transition-colors duration-[var(--duration)] ${
            state.tab === "activity"
              ? "bg-surface text-text ring-1 ring-divider"
              : "text-muted hover:bg-surface/60 hover:text-text"
          }`}
        >
          <span className="flex items-center gap-2.5">
            <ScrollIcon
              size={16}
              className={`shrink-0 ${state.tab === "activity" ? "text-accent-text" : "text-muted"}`}
              aria-hidden="true"
            />
            <span>{t("nav.activity")}</span>
          </span>
          {issueLogs > 0 && (
            <span className="rounded-full bg-warning-soft px-1.5 py-0.5 font-mono text-[11px] font-medium text-warning tabular-nums">
              {issueLogs}
            </span>
          )}
        </button>

        {state.app && (
          <button
            type="button"
            onClick={() => dispatch({ type: "tab", tab: "about" })}
            className="flex items-center justify-between rounded-control px-3 py-1.5 text-[12px] text-muted transition-colors duration-[var(--duration)] hover:text-text cursor-pointer"
          >
            <span>{t("nav.about")}</span>
            <span className="font-mono tabular-nums">v{state.app.version}</span>
          </button>
        )}
      </div>
    </aside>
  );
}
