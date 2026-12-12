import {
  ArrowsClockwiseIcon as RefreshCw,
  ClosedCaptioningIcon,
  FilmStripIcon as Film,
  FolderOpenIcon as FolderOpen,
  MagnifyingGlassIcon as Search,
  PlayIcon as Play,
  TrashIcon,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useState } from "react";
import type { LibraryCourse, TranscriptHit } from "../bridge/types";
import { Button, Dialog, Select, Title } from "../components/ui";
import { t } from "../copy";
import { formatSize } from "../format";
import { useApp } from "../state/context";

type LibraryFilter = "all" | "in_progress" | "unwatched" | "completed";
type LibrarySort = "recent" | "size" | "progress" | "title";

function formatTs(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

type Progress = "in_progress" | "unwatched" | "completed";

/** Which Library section a course belongs to, from how many of its lectures were watched. */
export function progressOf(course: LibraryCourse): Progress {
  if (course.lecture_count > 0 && course.watched_count >= course.lecture_count) return "completed";
  if (course.watched_count > 0) return "in_progress";
  return "unwatched";
}

const SECTIONS: { id: Progress; label: string }[] = [
  { id: "in_progress", label: "library.filter_in_progress" },
  { id: "unwatched", label: "library.filter_unwatched" },
  { id: "completed", label: "library.filter_completed" },
];

export function Library() {
  const { bridge, state, dispatch } = useApp();
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<LibraryFilter>("all");
  const [sort, setSort] = useState<LibrarySort>("recent");
  const [hits, setHits] = useState<TranscriptHit[]>([]);
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});
  const [deleteTarget, setDeleteTarget] = useState<LibraryCourse | null>(null);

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

  // Cross-library transcript & lecture search when typing 2+ chars
  useEffect(() => {
    const query = search.trim();
    if (query.length < 2 || !bridge.search_transcripts) {
      setHits([]);
      return;
    }
    let active = true;
    const timer = setTimeout(() => {
      void bridge.search_transcripts?.(query).then((results) => {
        if (active) setHits(results);
      });
    }, 220);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [search, bridge]);

  const continueCourse = useMemo(() => {
    // The most recently watched course that isn't finished yet
    const unfinished = state.library.filter((c) => c.last_watched_at > 0 && progressOf(c) !== "completed");
    return unfinished.sort((a, b) => b.last_watched_at - a.last_watched_at)[0] ?? null;
  }, [state.library]);

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    const list = state.library.filter((c) => {
      if (query && !c.title.toLowerCase().includes(query)) return false;
      return filter === "all" || progressOf(c) === filter;
    });
    return [...list].sort((a, b) => {
      if (sort === "size") return b.total_bytes - a.total_bytes;
      if (sort === "progress") {
        const pa = a.lecture_count ? a.watched_count / a.lecture_count : 0;
        const pb = b.lecture_count ? b.watched_count / b.lecture_count : 0;
        return pb - pa;
      }
      if (sort === "title") return a.title.localeCompare(b.title);
      return (b.last_watched_at || b.updated_at) - (a.last_watched_at || a.updated_at);
    });
  }, [state.library, search, filter, sort]);

  // "All" shows the courses in sections; a single filter is already one section
  const sections = useMemo(
    () =>
      filter === "all"
        ? SECTIONS.map((section) => ({
            ...section,
            courses: filtered.filter((course) => progressOf(course) === section.id),
          })).filter((section) => section.courses.length > 0)
        : null,
    [filtered, filter],
  );

  const totalBytes = useMemo(() => state.library.reduce((sum, c) => sum + c.total_bytes, 0), [state.library]);

  function openCourse(course: LibraryCourse) {
    dispatch({ type: "open_player", courseId: course.id });
  }

  function renderCard(course: LibraryCourse) {
    const pct = course.lecture_count ? Math.round((course.watched_count / course.lecture_count) * 100) : 0;
    return (
      <article
        key={course.id}
        className="card-elevated group flex flex-col overflow-hidden transition-colors hover:border-line-hover"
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
            {course.lecture_count} {course.lecture_count === 1 ? "lecture" : "lectures"}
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
              {bridge.delete_course_files && (
                <button
                  type="button"
                  onClick={() => setDeleteTarget(course)}
                  aria-label={t("library.delete_files")}
                  title={t("library.delete_files")}
                  className="flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-control border border-divider text-muted transition-colors hover:border-danger hover:text-danger"
                >
                  <TrashIcon size={16} aria-hidden />
                </button>
              )}
            </div>
          </div>
        </div>
      </article>
    );
  }

  async function confirmDelete() {
    if (!deleteTarget || !bridge.delete_course_files) return;
    const target = deleteTarget;
    setDeleteTarget(null);
    const res = await bridge.delete_course_files(target.id);
    if (res.ok) {
      dispatch({ type: "library", library: res.library });
      dispatch({ type: "courses", courses: res.courses });
    }
  }

  return (
    <main aria-label={t("library.title")} className="scroll-region flex-1 overflow-y-auto px-6 py-7 sm:px-9">
      <div className="screen-enter mx-auto flex w-full max-w-[1040px] flex-col gap-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-1">
            <Title>{t("library.title")}</Title>
            <p className="text-caption text-muted">{t("library.subtitle")}</p>
          </div>
          <div className="flex items-center gap-3">
            {totalBytes > 0 && (
              <span className="font-mono text-caption text-muted tabular-nums">{formatSize(totalBytes)}</span>
            )}
            <Button variant="ghost" onClick={() => void refresh()} disabled={loading}>
              <RefreshCw className={`h-4 w-4 ${loading ? "motion-safe:animate-spin" : ""}`} aria-hidden="true" />
              {t("library.refresh")}
            </Button>
          </div>
        </header>

        {/* Cross-library transcript & lecture search hits */}
        {search.trim().length >= 2 && hits.length > 0 && (
          <section aria-label={t("library.transcript_hits")} className="card-panel flex flex-col gap-2 p-4">
            <h2 className="flex items-center gap-2 text-caption font-medium text-text">
              <ClosedCaptioningIcon size={15} aria-hidden />
              {t("library.transcript_hits")} ({hits.length})
            </h2>
            <ul className="flex max-h-[220px] flex-col divide-y divide-divider overflow-y-auto">
              {hits.slice(0, 15).map((hit, idx) => (
                <li key={`${hit.course_id}-${hit.lecture_id}-${hit.timestamp}-${idx}`}>
                  <button
                    type="button"
                    onClick={() =>
                      dispatch({
                        type: "open_player",
                        courseId: hit.course_id,
                        lectureId: hit.lecture_id,
                        timestamp: hit.timestamp,
                      })
                    }
                    className="flex w-full cursor-pointer items-start justify-between gap-3 rounded-control px-2.5 py-2 text-left transition-colors hover:bg-bg/80"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[13px] font-medium text-text">
                        {hit.course_title} · {hit.lecture_title}
                      </p>
                      <p className="mt-0.5 line-clamp-1 text-[12px] text-muted">{hit.snippet}</p>
                    </div>
                    {hit.match_in === "transcript" && (
                      <span className="shrink-0 rounded-full bg-accent-soft px-2 py-0.5 font-mono text-[11px] font-medium text-accent-text tabular-nums">
                        {formatTs(hit.timestamp)}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* Continue watching hero card */}
        {continueCourse && !search.trim() && filter === "all" && (
          <section aria-label={t("library.continue")} className="flex flex-col gap-2.5">
            <h2 className="font-medium text-text">{t("library.continue")}</h2>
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

        {/* Filter & Sort controls */}
        {state.library.length > 0 && (
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative min-w-[200px] flex-1">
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
                className="h-9 w-full rounded-control border border-line bg-panel pr-3 pl-9 text-caption text-text placeholder:text-muted transition-colors hover:border-line-hover focus:border-accent"
              />
            </div>
            <div className="flex flex-wrap items-center gap-1 rounded-control bg-surface p-0.5">
              {(
                [
                  ["all", t("library.filter_all")],
                  ["in_progress", t("library.filter_in_progress")],
                  ["unwatched", t("library.filter_unwatched")],
                  ["completed", t("library.filter_completed")],
                ] as [LibraryFilter, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={filter === id}
                  onClick={() => setFilter(id)}
                  className={`h-8 cursor-pointer rounded-[6px] px-3 text-[13px] font-medium transition-colors ${
                    filter === id
                      ? "bg-panel text-text shadow-[0_1px_2px_rgb(9_9_11/0.08)]"
                      : "text-muted hover:text-text"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <Select
              label="Sort library"
              value={sort}
              onChange={(v) => setSort(v as LibrarySort)}
              className="h-9 text-caption"
              options={[
                { value: "recent", label: t("library.sort_recent") },
                { value: "size", label: t("library.sort_size") },
                { value: "progress", label: t("library.sort_progress") },
                { value: "title", label: t("library.sort_title") },
              ]}
            />
          </div>
        )}

        {/* Course grid, in sections under "All" */}
        {filtered.length > 0 ? (
          sections ? (
            sections.map((section) => (
              <section key={section.id} aria-labelledby={`library-${section.id}`} className="flex flex-col gap-3">
                <h2 id={`library-${section.id}`} className="flex items-baseline gap-2 font-medium text-text">
                  {t(section.label)}
                  <span className="font-mono text-caption text-muted tabular-nums">{section.courses.length}</span>
                </h2>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {section.courses.map(renderCard)}
                </div>
              </section>
            ))
          ) : (
            <section aria-label={t("library.title")} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {filtered.map(renderCard)}
            </section>
          )
        ) : state.library.length > 0 ? (
          <p className="card-panel px-6 py-10 text-center text-caption text-muted">{t("library.no_matches")}</p>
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

      <Dialog
        open={deleteTarget != null}
        title={t("library.delete_title")}
        body={t("library.delete_body", { title: deleteTarget?.title ?? "" })}
        confirm={t("library.delete_confirm")}
        keep={t("dialog.many_back")}
        onConfirm={() => void confirmDelete()}
        onKeep={() => setDeleteTarget(null)}
      />
    </main>
  );
}
