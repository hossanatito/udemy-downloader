import {
  ArrowsClockwiseIcon as RefreshCw,
  FilmStripIcon as Film,
  FolderOpenIcon as FolderOpen,
  MagnifyingGlassIcon as Search,
  PlayIcon as Play,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useState } from "react";
import type { LibraryCourse } from "../bridge/types";
import { Button, Title } from "../components/ui";
import { t } from "../copy";
import { formatSize } from "../format";
import { useApp } from "../state/context";

export function Library() {
  const { bridge, state, dispatch } = useApp();
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  async function refresh() {
    if (!bridge.get_library) return;
    setLoading(true);
    try {
      const items = await bridge.get_library();
      dispatch({ type: "library", library: items });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, [bridge]);

  const continueCourse = useMemo(() => {
    const withProgress = state.library.find((c) => c.last_watched_at > 0);
    return withProgress ?? null;
  }, [state.library]);

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return state.library;
    return state.library.filter((c) => c.title.toLowerCase().includes(query));
  }, [state.library, search]);

  function openCourse(course: LibraryCourse) {
    dispatch({ type: "open_player", courseId: course.id });
  }

  return (
    <main aria-label={t("library.title")} className="scroll-region flex-1 overflow-y-auto px-6 py-7 sm:px-9">
      <div className="screen-enter mx-auto flex w-full max-w-[1040px] flex-col gap-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-1">
            <Title>{t("library.title")}</Title>
            <p className="text-caption text-muted">{t("library.subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            {state.library.length > 0 && (
              <div className="relative w-56">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder={t("library.search_placeholder")}
                  aria-label={t("library.search_placeholder")}
                  className="h-9 w-full rounded-control border border-divider bg-surface pr-3 pl-9 text-caption text-text placeholder:text-muted/70 focus:border-accent"
                />
              </div>
            )}
            <Button variant="secondary" onClick={() => void refresh()} disabled={loading}>
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
              {t("library.refresh")}
            </Button>
          </div>
        </header>

        {/* Continue watching hero card */}
        {continueCourse && !search.trim() && (
          <section aria-label={t("library.continue")} className="flex flex-col gap-2.5">
            <h2 className="text-[13px] font-semibold uppercase tracking-wider text-muted">{t("library.continue")}</h2>
            <div className="card-elevated flex flex-col gap-5 overflow-hidden p-4 sm:flex-row sm:items-center">
              <button
                type="button"
                onClick={() => openCourse(continueCourse)}
                className="group relative aspect-video w-full shrink-0 cursor-pointer overflow-hidden rounded-control border border-divider bg-surface sm:w-[260px]"
              >
                {continueCourse.image && !brokenImages[continueCourse.id] ? (
                  <img
                    src={continueCourse.image}
                    alt=""
                    onError={() => setBrokenImages((prev) => ({ ...prev, [continueCourse.id]: true }))}
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                  />
                ) : (
                  <div className="flex h-full w-full items-center justify-center text-muted">
                    <Film className="h-8 w-8 opacity-50" aria-hidden="true" />
                  </div>
                )}
                <div className="absolute inset-0 flex items-center justify-center bg-black/25 opacity-0 transition-opacity group-hover:opacity-100">
                  <span className="flex h-11 w-11 items-center justify-center rounded-full bg-accent text-on-accent shadow-md">
                    <Play className="ml-0.5 h-5 w-5" aria-hidden="true" />
                  </span>
                </div>
              </button>

              <div className="flex min-w-0 flex-1 flex-col gap-2">
                <h3 className="truncate text-[18px] font-semibold text-text">{continueCourse.title}</h3>
                {continueCourse.last_lecture && (
                  <p className="truncate text-caption text-muted">
                    {continueCourse.last_lecture
                      .split("/")
                      .pop()
                      ?.replace(/\.[^.]+$/, "")}
                  </p>
                )}
                <div className="mt-1 flex items-center gap-3">
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-track">
                    <div
                      className="h-full rounded-full bg-accent transition-[width] duration-300"
                      style={{
                        width: `${continueCourse.lecture_count ? Math.round((continueCourse.watched_count / continueCourse.lecture_count) * 100) : 0}%`,
                      }}
                    />
                  </div>
                  <span className="shrink-0 font-mono text-[12px] text-muted tabular-nums">
                    {t("library.watched_progress", {
                      watched: continueCourse.watched_count,
                      total: continueCourse.lecture_count,
                    })}
                  </span>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <Button variant="primary" onClick={() => openCourse(continueCourse)}>
                    <Play className="h-4 w-4" aria-hidden="true" />
                    {t("library.resume")}
                  </Button>
                  <Button variant="secondary" onClick={() => void bridge.open_folder(continueCourse.folder)}>
                    <FolderOpen className="h-4 w-4" aria-hidden="true" />
                    {t("done.open_folder")}
                  </Button>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* Course grid */}
        {filtered.length > 0 ? (
          <section aria-label={t("library.title")} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((course) => {
              const pct = course.lecture_count ? Math.round((course.watched_count / course.lecture_count) * 100) : 0;
              return (
                <article
                  key={course.id}
                  className="card-elevated group flex flex-col overflow-hidden transition-colors hover:border-strong"
                >
                  <button
                    type="button"
                    onClick={() => openCourse(course)}
                    className="relative aspect-video w-full cursor-pointer overflow-hidden border-b border-divider bg-surface"
                  >
                    {course.image && !brokenImages[course.id] ? (
                      <img
                        src={course.image}
                        alt=""
                        onError={() => setBrokenImages((prev) => ({ ...prev, [course.id]: true }))}
                        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                      />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center text-muted">
                        <Film className="h-8 w-8 opacity-50" aria-hidden="true" />
                      </div>
                    )}
                    <div className="absolute right-2.5 bottom-2.5 rounded-full bg-black/75 px-2.5 py-0.5 font-mono text-[11px] font-medium text-white tabular-nums">
                      {course.lecture_count} lectures
                    </div>
                  </button>

                  <div className="flex flex-1 flex-col justify-between gap-3 p-4">
                    <div className="flex flex-col gap-1">
                      <button
                        type="button"
                        onClick={() => openCourse(course)}
                        className="cursor-pointer text-left text-[15px] font-semibold leading-snug text-text line-clamp-2 hover:text-accent-text"
                      >
                        {course.title}
                      </button>
                      <div className="flex items-center justify-between text-[12px] text-muted">
                        <span className="font-mono tabular-nums">
                          {t("library.watched_progress", {
                            watched: course.watched_count,
                            total: course.lecture_count,
                          })}
                        </span>
                        <span className="font-mono tabular-nums">{formatSize(course.total_bytes)}</span>
                      </div>
                    </div>

                    <div className="flex flex-col gap-3">
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-track">
                        <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
                      </div>
                      <div className="flex items-center justify-between gap-2">
                        <Button variant="primary" className="flex-1" onClick={() => openCourse(course)}>
                          <Play className="h-3.5 w-3.5" aria-hidden="true" />
                          {t("dash.watch")}
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() => void bridge.open_folder(course.folder)}
                          aria-label={t("done.open_folder")}
                        >
                          <FolderOpen className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  </div>
                </article>
              );
            })}
          </section>
        ) : (
          <div className="card-panel flex flex-col items-center gap-3 px-6 py-14 text-center">
            <Film className="h-9 w-9 text-muted/60" aria-hidden="true" />
            <h2 className="text-[16px] font-semibold text-text">{t("library.empty_title")}</h2>
            <p className="max-w-[420px] text-caption text-muted">{t("library.empty_body")}</p>
            <Button variant="primary" onClick={() => dispatch({ type: "tab", tab: "courses" })}>
              {t("library.go_courses")}
            </Button>
          </div>
        )}
      </div>
    </main>
  );
}
