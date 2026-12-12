import {
  ArrowDownIcon,
  ArrowUpIcon,
  ArrowsClockwiseIcon,
  BookOpenIcon as BookOpen,
  CaretDownIcon,
  CheckCircleIcon as CheckCircle2,
  ClockIcon as Clock,
  DownloadSimpleIcon,
  FolderIcon,
  FolderOpenIcon as FolderOpen,
  LinkIcon,
  ListPlusIcon,
  LockIcon,
  MagnifyingGlassIcon as Search,
  PlayIcon as Play,
  SignOutIcon,
  SquaresFourIcon,
  TrashIcon as Trash2,
  XIcon as X,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type {
  BridgeError,
  Course as CourseData,
  CourseStatus,
  DownloadOptions,
  Quality,
  Settings,
} from "../bridge/types";
import { EnrolledCoursesModal } from "../components/EnrolledCoursesModal";
import { Button, Checkbox, Dialog, ErrorMessage, Field, Select, Skeleton, Title } from "../components/ui";
import { errorText, t } from "../copy";
import { formatSize, isCourseLink, languageName } from "../format";
import { useApp } from "../state/context";
import { finishedCount } from "../state/store";

/** More than this many lectures asks first (dialog.many_*). */
export const MANY_LECTURES = 100;
const QUALITIES: Quality[] = ["best", "1080", "720", "480"];
const PARALLEL = Array.from({ length: 10 }, (_, index) => String(index + 1));
const BYTES_PER_SECOND: Record<Quality, number> = {
  best: 260_000,
  "1080": 240_000,
  "720": 140_000,
  "480": 75_000,
};

export function estimateDownloadBytes(course: CourseData, options: DownloadOptions): number | null {
  if (!options.save_videos) return null;
  const chapters = new Set(options.chapters ?? course.chapters.map((c) => c.index));
  const lectures = options.lectures ? new Set(options.lectures) : null;
  let seconds = 0;
  for (const ch of course.chapters) {
    if (!chapters.has(ch.index)) continue;
    for (const lec of ch.lectures) {
      if (lec.protected) continue;
      if (lectures && !lectures.has(lec.key)) continue;
      seconds += lec.duration || 0;
    }
  }
  if (seconds <= 0) return null;
  const factor = options.h265 ? 0.55 : 1;
  return Math.round(seconds * (BYTES_PER_SECOND[options.quality] ?? BYTES_PER_SECOND.best) * factor);
}

type FilterMode = "all" | "downloading" | "finished" | "failed";
type SortMode = "newest" | "oldest" | "title";

export function optionsFor(course: CourseData, settings: Settings): DownloadOptions {
  const codes = course.caption_languages.map((language) => language.code);
  const chosenLang =
    settings.caption_language === "all"
      ? "all"
      : settings.caption_language && codes.includes(settings.caption_language)
        ? settings.caption_language
        : (course.default_caption_language ?? codes[0] ?? null);
  return {
    course_id: course.id,
    chapters: course.chapters.map((chapter) => chapter.index),
    lectures: course.chapters.flatMap((chapter) => chapter.lectures.map((lecture) => lecture.key)),
    folder: settings.folder,
    quality: settings.quality,
    caption_language: chosenLang,
    save_videos: settings.save_videos,
    save_captions: settings.save_captions,
    save_files: settings.save_files,
    save_quizzes: settings.save_quizzes,
    h265: settings.h265,
    h265_encoder: settings.h265_encoder,
    h265_crf: settings.h265_crf,
    h265_preset: settings.h265_preset,
    parallel: settings.parallel,
    parallel_lectures: settings.parallel_lectures,
    speed_limit: settings.speed_limit,
    numbering: settings.numbering,
    keep_vtt: settings.keep_vtt,
    id_as_course_name: settings.id_as_course_name,
  };
}

export function selectedLectures(course: CourseData, chapters: number[], lectures?: string[]): number {
  const allowed = lectures ? new Set(lectures) : null;
  return course.chapters
    .filter((chapter) => chapters.includes(chapter.index))
    .reduce(
      (sum, chapter) => sum + chapter.lectures.filter((lecture) => !allowed || allowed.has(lecture.key)).length,
      0,
    );
}

export function Course() {
  const { bridge, state, dispatch } = useApp();
  const course = state.course;
  const [url, setUrl] = useState(course?.url ?? "");
  const [loading, setLoading] = useState(false);
  const [linkError, setLinkError] = useState<BridgeError | null>(null);
  const [error, setError] = useState<BridgeError | null>(null);
  const [queuedNotice, setQueuedNotice] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<FilterMode>("all");
  const [sort, setSort] = useState<SortMode>("newest");
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});
  const [busyCourseId, setBusyCourseId] = useState<string | null>(null);
  const [updatesByCourse, setUpdatesByCourse] = useState<Record<string, { newCount: number; newKeys: string[] }>>({});
  const [enrolledOpen, setEnrolledOpen] = useState(false);
  const [batchOpen, setBatchOpen] = useState(false);
  const [batchText, setBatchText] = useState("");
  const [batchBusy, setBatchBusy] = useState(false);
  const [askClear, setAskClear] = useState(false);
  const [askSignOut, setAskSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const loadedUrl = useRef(course?.url ?? "");

  async function load(link: string) {
    loadedUrl.current = link;
    setLoading(true);
    setError(null);
    setLinkError(null);
    setQueuedNotice(false);
    dispatch({ type: "course", course: null });
    const result = await bridge.load_course(link);
    if (loadedUrl.current !== link) return;
    setLoading(false);
    if (result.ok) dispatch({ type: "course", course: result.course });
    else if (result.error.id === "not_a_course_link") setLinkError(result.error);
    else setError(result.error);
  }

  // Auto-look up as soon as the field holds a valid Udemy course link
  useEffect(() => {
    const link = url.trim();
    if (!link || link === loadedUrl.current) {
      if (!link) setLinkError(null);
      return;
    }
    const timer = setTimeout(() => {
      if (isCourseLink(link)) void load(link);
      else setLinkError({ id: "not_a_course_link", params: {}, details: "" });
    }, 400);
    return () => clearTimeout(timer);
  }, [url]);

  function dismissPreview() {
    loadedUrl.current = "";
    setUrl("");
    setError(null);
    setLinkError(null);
    dispatch({ type: "course", course: null });
  }

  async function inspectSavedCourse(courseId: string, courseUrl: string) {
    setBusyCourseId(courseId);
    setError(null);
    setQueuedNotice(false);
    try {
      const res = bridge.get_course_details
        ? await bridge.get_course_details(courseId)
        : await bridge.load_course(courseUrl);
      if (res.ok) {
        loadedUrl.current = res.course.url;
        setUrl(res.course.url);
        dispatch({ type: "course", course: res.course });
      } else {
        setError(res.error);
      }
    } finally {
      setBusyCourseId(null);
    }
  }

  async function quickDownloadCourse(courseId: string, courseTitle: string, stayOnDashboard = false) {
    if (!state.settings) return;
    setBusyCourseId(courseId);
    setError(null);
    try {
      const result = await bridge.start_download({
        course_id: courseId,
        folder: state.settings.folder,
        quality: state.settings.quality,
        caption_language: state.settings.caption_language,
        save_videos: state.settings.save_videos,
        save_captions: state.settings.save_captions,
        save_files: state.settings.save_files,
        save_quizzes: state.settings.save_quizzes,
        h265: state.settings.h265,
        h265_encoder: state.settings.h265_encoder,
        h265_crf: state.settings.h265_crf,
        h265_preset: state.settings.h265_preset,
        parallel: state.settings.parallel,
        parallel_lectures: state.settings.parallel_lectures,
        speed_limit: state.settings.speed_limit,
        numbering: state.settings.numbering,
        keep_vtt: state.settings.keep_vtt,
        id_as_course_name: state.settings.id_as_course_name,
      });
      if (result.ok) {
        if (result.queued) {
          setQueuedNotice(true);
        } else {
          dispatch({
            type: "started",
            lectures: result.lectures,
            folder: result.folder,
            at: Date.now(),
            courseId: result.course_id ?? courseId,
            courseTitle,
            stayOnDashboard,
          });
        }
      } else {
        setError(result.error);
      }
    } finally {
      setBusyCourseId(null);
    }
  }

  async function importUrls(urls: string[], startDownload: boolean) {
    const valid = urls.map((u) => u.trim()).filter((u) => isCourseLink(u));
    for (const link of valid) {
      const res = await bridge.load_course(link);
      if (res.ok && startDownload && res.course.id) {
        await quickDownloadCourse(res.course.id, res.course.title, true);
      } else if (!res.ok) {
        setError(res.error);
        break;
      }
    }
  }

  async function submitBatch() {
    const lines = batchText
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    if (!lines.length) return;
    setBatchBusy(true);
    try {
      await importUrls(lines, false);
      setBatchText("");
      setBatchOpen(false);
    } finally {
      setBatchBusy(false);
    }
  }

  const readyCourses = useMemo(() => state.courses.filter((c) => c.status === "ready"), [state.courses]);
  const queuedIds = useMemo(() => state.courses.filter((c) => c.status === "queued").map((c) => c.id), [state.courses]);

  async function downloadAllReady() {
    for (const [idx, item] of readyCourses.entries()) {
      await quickDownloadCourse(item.id, item.title, true);
      if (idx === 0) setQueuedNotice(true);
    }
  }

  const stats = useMemo(() => {
    const courses = state.courses;
    const downloading = courses.filter((c) => c.status === "downloading" || c.status === "queued").length;
    const finished = courses.filter((c) => c.status === "finished").length;
    const lectures = courses.reduce((sum, c) => sum + (c.downloaded || 0) + (c.already_present || 0), 0);
    return { total: courses.length, downloading, finished, lectures };
  }, [state.courses]);

  const filteredCourses = useMemo(() => {
    const query = search.trim().toLowerCase();
    const list = state.courses.filter((item) => {
      if (query && !item.title.toLowerCase().includes(query)) return false;
      if (filter === "downloading") return item.status === "downloading" || item.status === "queued";
      if (filter === "finished") return item.status === "finished";
      if (filter === "failed") return item.status === "failed" || item.status === "stopped";
      return true;
    });
    return [...list].sort((a, b) => {
      if (sort === "oldest") return (a.added_at || 0) - (b.added_at || 0);
      if (sort === "title") return a.title.localeCompare(b.title);
      return (b.updated_at || b.added_at || 0) - (a.updated_at || a.added_at || 0);
    });
  }, [state.courses, search, filter, sort]);

  const hasClearable = state.courses.some(
    (c) => c.status !== "downloading" && c.status !== "queued" && c.status !== "ready",
  );

  async function signOut() {
    if (!bridge.sign_out) return;
    setAskSignOut(false);
    setSigningOut(true);
    try {
      const result = await bridge.sign_out();
      if (result.ok) {
        dispatch({ type: "settings", settings: result.settings });
        dispatch({ type: "course", course: null });
        dispatch({ type: "signed_out" });
      } else {
        setError(result.error);
      }
    } finally {
      setSigningOut(false);
    }
  }

  async function openInPlayer(courseId: string) {
    if (bridge.get_library) {
      const lib = await bridge.get_library();
      dispatch({ type: "library", library: lib });
    }
    dispatch({ type: "open_player", courseId });
  }

  return (
    <main aria-label={t("dash.title")} className="scroll-region flex-1 overflow-y-auto px-6 py-7 sm:px-9">
      <div className="screen-enter mx-auto flex w-full max-w-[1040px] flex-col gap-6">
        {/* Header */}
        <header className="flex flex-wrap items-end justify-between gap-4 md:flex-nowrap">
          <div className="flex min-w-0 flex-col gap-1">
            <Title>{t("dash.title")}</Title>
            <p className="max-w-[38ch] text-caption text-muted">{t("dash.subtitle")}</p>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {bridge.list_enrolled_courses && (
              <Button variant="secondary" icon={SquaresFourIcon} onClick={() => setEnrolledOpen(true)}>
                {t("dash.browse_enrolled")}
              </Button>
            )}
            <Button variant="secondary" icon={ListPlusIcon} onClick={() => setBatchOpen(true)}>
              {t("dash.batch_import")}
            </Button>
            {bridge.sign_out && (
              <Button
                variant="ghost"
                icon={SignOutIcon}
                disabled={signingOut}
                title={state.signedInAs ? t("dash.signed_in_as", { name: state.signedInAs }) : undefined}
                onClick={() => setAskSignOut(true)}
              >
                {t("dash.sign_out")}
              </Button>
            )}
          </div>
        </header>

        {/* Quick-add URL bar */}
        <section className="flex flex-col gap-2">
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <LinkIcon
                size={18}
                aria-hidden
                className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted"
              />
              <input
                id="course-link"
                type="url"
                aria-label={t("course.link_label")}
                placeholder={t("dash.paste_placeholder")}
                spellCheck={false}
                autoComplete="off"
                value={url}
                aria-invalid={Boolean(linkError)}
                onChange={(event) => setUrl(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !loading && isCourseLink(url)) void load(url.trim());
                }}
                className={`h-11 w-full rounded-control border bg-surface pr-9 pl-10 text-text placeholder:text-muted transition-colors duration-150 ease-token ${
                  linkError ? "border-danger" : "border-divider hover:border-line-hover focus:border-accent"
                }`}
              />
              {url && (
                <button
                  type="button"
                  onClick={dismissPreview}
                  aria-label="Clear link"
                  className="absolute top-1/2 right-2.5 flex h-7 w-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-control text-muted hover:text-text"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              )}
            </div>
            <Button
              variant="primary"
              disabled={loading || !url.trim()}
              onClick={() => {
                const link = url.trim();
                if (isCourseLink(link)) void load(link);
                else setLinkError({ id: "not_a_course_link", params: {}, details: "" });
              }}
            >
              {t("dash.lookup")}
            </Button>
          </div>
          {linkError && <LinkError />}
        </section>

        <div aria-live="polite" className="sr-only">
          {loading ? t("course.loading") : ""}
        </div>

        {queuedNotice && (
          <div
            role="status"
            className="flex items-center justify-between gap-3 rounded-panel border border-divider bg-accent-soft px-4 py-3 text-caption font-medium text-accent-text"
          >
            <span>{t("dash.queued_notice")}</span>
            <button
              type="button"
              onClick={() => setQueuedNotice(false)}
              className="cursor-pointer text-accent-text/80 hover:text-accent-text"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}

        {/* Inline Course Preview / Inspector */}
        {loading && <CourseSkeleton />}
        {!loading && error && <ErrorMessage error={error} onAction={() => void load(url.trim())} />}
        {!loading && course && state.settings && (
          <section aria-label={t("course.title")} className="card-elevated relative p-5 sm:p-6">
            <div className="absolute top-2 right-2">
              <button
                type="button"
                onClick={dismissPreview}
                aria-label={t("nav.back")}
                className="grid size-8 cursor-pointer place-items-center rounded-control text-muted transition-colors hover:bg-surface hover:text-text"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <CourseOptions
              key={course.url}
              course={course}
              settings={state.settings}
              onQueued={() => {
                setQueuedNotice(true);
                dismissPreview();
              }}
            />
          </section>
        )}

        {/* 4-Column Stat Strip */}
        <section aria-label="Summary" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label={t("dash.stat_courses")} value={stats.total} />
          <StatCard label={t("dash.stat_downloading")} value={stats.downloading} accent={stats.downloading > 0} />
          <StatCard label={t("dash.stat_finished")} value={stats.finished} />
          <StatCard label={t("dash.stat_lectures")} value={stats.lectures} />
        </section>

        {/* Search, Filters & Sort */}
        {state.courses.length > 0 && (
          <section className="flex flex-col gap-3">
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
                  placeholder={t("dash.search_placeholder")}
                  aria-label={t("dash.search_placeholder")}
                  className="h-9 w-full rounded-control border border-divider bg-surface pr-3 pl-9 text-caption text-text placeholder:text-muted focus:border-accent"
                />
              </div>
              <div className="flex items-center gap-1 rounded-control bg-surface p-0.5">
                {(
                  [
                    ["all", t("dash.filter_all")],
                    ["downloading", t("dash.filter_downloading")],
                    ["finished", t("dash.filter_finished")],
                    ["failed", t("dash.filter_failed")],
                  ] as [FilterMode, string][]
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setFilter(id)}
                    className={`h-8 cursor-pointer rounded-[6px] px-3 text-[13px] font-medium transition-colors duration-[var(--duration)] ${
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
                label="Sort courses"
                value={sort}
                onChange={(v) => setSort(v as SortMode)}
                className="h-9 text-caption"
                options={[
                  { value: "newest", label: t("dash.sort_newest") },
                  { value: "oldest", label: t("dash.sort_oldest") },
                  { value: "title", label: t("dash.sort_title") },
                ]}
              />
              {readyCourses.length >= 2 && (
                <Button variant="primary" onClick={() => void downloadAllReady()} disabled={busyCourseId != null}>
                  <DownloadSimpleIcon size={16} aria-hidden />
                  {t("dash.download_all")}
                </Button>
              )}
              {hasClearable && bridge.clear_history && (
                <button
                  type="button"
                  onClick={() => setAskClear(true)}
                  className="h-9 cursor-pointer rounded-control border border-divider px-3 text-[13px] font-medium text-muted transition-colors hover:border-line-hover hover:text-text"
                >
                  {t("dash.clear_history")}
                </button>
              )}
            </div>

            {/* Persistent Course List */}
            <ul className="flex flex-col gap-3">
              {filteredCourses.map((item) => {
                const isActive = item.status === "downloading" && state.download != null && state.result == null;
                const liveDone =
                  isActive && state.download ? finishedCount(state.download) : item.downloaded + item.already_present;
                const liveTotal = isActive && state.download ? state.download.lectures.length : item.total_lectures;
                const pct = liveTotal > 0 ? Math.min(100, Math.round((liveDone / liveTotal) * 100)) : 0;
                const canStart =
                  !isActive &&
                  item.url !== course?.url &&
                  (item.status === "ready" || item.status === "stopped" || item.status === "failed");
                const showQueueMove = item.status === "queued" && queuedIds.length > 1 && Boolean(bridge.move_queued);

                return (
                  <li key={item.id} className="card-elevated flex flex-col gap-4 p-4 sm:flex-row sm:items-center">
                    {/* Thumbnail with clean fallback */}
                    <div className="h-[74px] w-[132px] shrink-0 overflow-hidden rounded-control border border-divider bg-surface">
                      {item.image && !brokenImages[item.id] ? (
                        <img
                          src={item.image}
                          alt=""
                          onError={() => setBrokenImages((prev) => ({ ...prev, [item.id]: true }))}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center text-muted">
                          <BookOpen className="h-6 w-6 opacity-60" aria-hidden="true" />
                        </div>
                      )}
                    </div>

                    {/* Meta */}
                    <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="truncate text-[15px] font-semibold text-text">{item.title}</h3>
                        <StatusPill status={item.status} />
                      </div>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted">
                        <span className="font-mono tabular-nums">
                          {item.status === "ready"
                            ? `${liveTotal} ${liveTotal === 1 ? "lecture" : "lectures"}`
                            : t("download.overall", { done: liveDone, total: liveTotal })}
                        </span>
                        {item.run_bytes > 0 && (
                          <span className="font-mono tabular-nums">{formatSize(item.run_bytes)}</span>
                        )}
                        {item.folder && <span className="truncate max-w-[320px]">{item.folder}</span>}
                      </div>
                      {(item.status === "downloading" || item.status === "queued") && (
                        <div className="mt-1 h-1.5 w-full max-w-[380px] overflow-hidden rounded-full bg-track">
                          <div
                            className="h-full rounded-full bg-accent transition-[width] duration-300"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      )}
                    </div>

                    {/* Actions */}
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      {isActive && (
                        <Button variant="primary" onClick={() => dispatch({ type: "step", step: "download" })}>
                          {t("dash.details")}
                        </Button>
                      )}
                      {showQueueMove && (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => void bridge.move_queued?.(item.id, "up")}
                            aria-label={t("dash.move_up")}
                            title={t("dash.move_up")}
                            className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-control border border-divider text-muted hover:border-line-hover hover:text-text"
                          >
                            <ArrowUpIcon size={15} aria-hidden />
                          </button>
                          <button
                            type="button"
                            onClick={() => void bridge.move_queued?.(item.id, "down")}
                            aria-label={t("dash.move_down")}
                            title={t("dash.move_down")}
                            className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-control border border-divider text-muted hover:border-line-hover hover:text-text"
                          >
                            <ArrowDownIcon size={15} aria-hidden />
                          </button>
                        </div>
                      )}
                      {canStart && (
                        <>
                          <Button
                            variant="secondary"
                            disabled={busyCourseId === item.id}
                            onClick={() => void inspectSavedCourse(item.id, item.url)}
                          >
                            {t("dash.chapters")}
                          </Button>
                          <Button
                            variant="primary"
                            disabled={busyCourseId === item.id}
                            onClick={() => void quickDownloadCourse(item.id, item.title)}
                          >
                            <DownloadSimpleIcon size={16} aria-hidden />
                            {t("course.download")}
                          </Button>
                        </>
                      )}
                      {!isActive && (item.status === "finished" || item.downloaded > 0) && (
                        <>
                          {bridge.check_course_updates &&
                            (updatesByCourse[item.id] ? (
                              updatesByCourse[item.id].newCount > 0 ? (
                                <Button
                                  variant="secondary"
                                  disabled={busyCourseId === item.id}
                                  title={t("dash.new_lectures", { count: updatesByCourse[item.id].newCount })}
                                  onClick={() => void quickDownloadCourse(item.id, item.title)}
                                >
                                  <DownloadSimpleIcon size={15} aria-hidden />
                                  {t("dash.download_new")} ({updatesByCourse[item.id].newCount})
                                </Button>
                              ) : (
                                <span className="px-2 text-[12px] font-medium text-accent-text">
                                  {t("dash.up_to_date")}
                                </span>
                              )
                            ) : (
                              <Button
                                variant="secondary"
                                disabled={busyCourseId === item.id}
                                onClick={async () => {
                                  setBusyCourseId(item.id);
                                  try {
                                    const res = await bridge.check_course_updates?.(item.id);
                                    if (res && res.ok) {
                                      setUpdatesByCourse((prev) => ({
                                        ...prev,
                                        [item.id]: { newCount: res.new_count, newKeys: res.new_keys },
                                      }));
                                    } else if (res && !res.ok) {
                                      setError(res.error);
                                    }
                                  } finally {
                                    setBusyCourseId(null);
                                  }
                                }}
                              >
                                <ArrowsClockwiseIcon size={15} aria-hidden />
                                {t("dash.check_updates")}
                              </Button>
                            ))}
                          <Button variant="primary" onClick={() => void openInPlayer(item.id)}>
                            <Play className="h-3.5 w-3.5" aria-hidden="true" />
                            {t("dash.watch")}
                          </Button>
                        </>
                      )}
                      {item.folder && (
                        <Button
                          variant="secondary"
                          onClick={() => void bridge.open_folder(item.folder)}
                          aria-label={t("done.open_folder")}
                        >
                          <FolderOpen className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      )}
                      {item.status !== "downloading" && bridge.remove_course && (
                        <button
                          type="button"
                          onClick={() => void bridge.remove_course?.(item.id)}
                          aria-label={t("dash.remove")}
                          className="flex h-10 w-10 cursor-pointer items-center justify-center rounded-control border border-divider text-muted transition-colors hover:border-danger hover:text-danger"
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        {/* Empty dashboard state */}
        {state.courses.length === 0 && !loading && !course && !error && (
          <div className="card-panel flex flex-col items-center gap-2 px-6 py-12 text-center">
            <BookOpen className="h-8 w-8 text-muted/60" aria-hidden="true" />
            <h2 className="text-[16px] font-semibold text-text">{t("dash.empty_title")}</h2>
            <p className="max-w-[420px] text-caption text-muted">{t("dash.empty_body")}</p>
          </div>
        )}
      </div>

      <EnrolledCoursesModal open={enrolledOpen} onClose={() => setEnrolledOpen(false)} onImport={importUrls} />

      {batchOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t("dash.batch_title")}
          onClick={(e) => {
            if (e.target === e.currentTarget && !batchBusy) setBatchOpen(false);
          }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-[2px]"
        >
          <div className="card-elevated flex w-full max-w-[540px] flex-col gap-4 p-6 shadow-xl">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-[17px] font-semibold text-text">{t("dash.batch_title")}</h2>
              <button
                type="button"
                disabled={batchBusy}
                onClick={() => setBatchOpen(false)}
                aria-label="Close"
                className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-control text-muted hover:text-text"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <textarea
              rows={6}
              value={batchText}
              disabled={batchBusy}
              onChange={(e) => setBatchText(e.target.value)}
              placeholder={t("dash.batch_placeholder")}
              aria-label={t("dash.batch_placeholder")}
              className="w-full rounded-control border border-divider bg-surface p-3 font-mono text-caption text-text placeholder:text-muted focus:border-accent"
            />
            <div className="flex items-center justify-end gap-2">
              <Button variant="secondary" disabled={batchBusy} onClick={() => setBatchOpen(false)}>
                {t("dialog.many_back")}
              </Button>
              <Button variant="primary" disabled={batchBusy || !batchText.trim()} onClick={() => void submitBatch()}>
                {t("dash.batch_add")}
              </Button>
            </div>
          </div>
        </div>
      )}

      <Dialog
        open={askClear}
        title={t("dash.clear_confirm_title")}
        body={t("dash.clear_confirm_body")}
        confirm={t("dash.clear_confirm")}
        keep={t("dialog.many_back")}
        onConfirm={() => {
          setAskClear(false);
          void bridge.clear_history?.();
        }}
        onKeep={() => setAskClear(false)}
      />
      <Dialog
        open={askSignOut}
        title={t("dialog.sign_out_title")}
        body={t("dialog.sign_out_body")}
        confirm={t("dialog.sign_out_confirm")}
        keep={t("dialog.sign_out_keep")}
        onConfirm={() => void signOut()}
        onKeep={() => setAskSignOut(false)}
      />
    </main>
  );
}

function StatCard({ label, value, accent = false }: { label: string; value: number; accent?: boolean }) {
  return (
    <div className="card-panel flex flex-col gap-1 px-4 py-3.5">
      <span className="text-[13px] font-medium text-muted">{label}</span>
      <span
        className={`font-mono text-[22px] font-semibold leading-tight tabular-nums ${
          accent ? "text-accent-text" : "text-text"
        }`}
      >
        {value}
      </span>
    </div>
  );
}

function StatusPill({ status }: { status: CourseStatus }) {
  const styles: Record<CourseStatus, { cls: string; label: string; icon?: typeof CheckCircle2 }> = {
    ready: { cls: "bg-surface text-text ring-1 ring-divider", label: t("dash.status_ready") },
    downloading: { cls: "bg-accent-soft text-accent-text", label: t("dash.status_downloading") },
    queued: { cls: "bg-surface text-muted ring-1 ring-divider", label: t("dash.status_queued"), icon: Clock },
    finished: { cls: "bg-accent-soft text-accent-text", label: t("dash.status_finished"), icon: CheckCircle2 },
    stopped: { cls: "bg-warning-soft text-warning", label: t("dash.status_stopped") },
    failed: { cls: "bg-danger-soft text-danger", label: t("dash.status_failed") },
  };
  const { cls, label, icon: Icon } = styles[status];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-medium ${cls}`}>
      {status === "downloading" && (
        <span className="h-1.5 w-1.5 rounded-full bg-accent animate-pulse" aria-hidden="true" />
      )}
      {Icon && <Icon className="h-3 w-3" aria-hidden="true" />}
      {label}
    </span>
  );
}

function LinkError() {
  const { what, next } = errorText({ id: "not_a_course_link", params: {}, details: "" });
  return (
    <p id="course-link-error" role="alert" className="text-caption text-danger">
      <span className="font-medium">{what}</span> {next}
    </p>
  );
}

function CourseSkeleton() {
  return (
    <div className="card-elevated grid grid-cols-1 gap-8 p-6 md:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
      <div className="flex flex-col gap-5">
        <Skeleton className="aspect-video w-full rounded-control" />
        <Skeleton className="h-[180px] w-full rounded-panel" />
      </div>
      <div className="flex flex-col gap-4">
        <Skeleton className="h-[180px] w-full rounded-panel" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    </div>
  );
}

function CourseOptions({
  course,
  settings,
  onQueued,
}: {
  course: CourseData;
  settings: Settings;
  onQueued: () => void;
}) {
  const { bridge, dispatch } = useApp();
  const [options, setOptions] = useState(() => optionsFor(course, settings));
  const [free, setFree] = useState<number | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [noneSelected, setNoneSelected] = useState(false);
  const [askMany, setAskMany] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<BridgeError | null>(null);
  const [imageBroken, setImageBroken] = useState(false);

  const set = (change: Partial<DownloadOptions>) => setOptions((current) => ({ ...current, ...change }));
  const selectedSet = new Set(options.lectures ?? []);

  useEffect(() => {
    let current = true;
    void bridge.free_space(options.folder).then((result) => current && setFree(result.free));
    return () => {
      current = false;
    };
  }, [bridge, options.folder]);

  async function changeFolder() {
    const chosen = await bridge.choose_folder();
    if (!chosen) return;
    set({ folder: chosen.folder });
    setFree(chosen.free);
    setError(null);
  }

  function applyLectures(nextSet: Set<string>) {
    const nextLectures = course.chapters.flatMap((chapter) =>
      chapter.lectures.filter((lecture) => nextSet.has(lecture.key)).map((lecture) => lecture.key),
    );
    const nextChapters = course.chapters
      .filter((chapter) => chapter.lectures.some((lecture) => nextSet.has(lecture.key)))
      .map((chapter) => chapter.index);
    setNoneSelected(false);
    set({ chapters: nextChapters, lectures: nextLectures });
  }

  function toggleChapter(index: number, on: boolean) {
    const chapter = course.chapters.find((item) => item.index === index);
    if (!chapter) return;
    const next = new Set(selectedSet);
    for (const lecture of chapter.lectures) {
      if (on) next.add(lecture.key);
      else next.delete(lecture.key);
    }
    applyLectures(next);
  }

  function toggleLecture(key: string, on: boolean) {
    const next = new Set(selectedSet);
    if (on) next.add(key);
    else next.delete(key);
    applyLectures(next);
  }

  function toggleExpanded(index: number) {
    setExpanded((current) => ({ ...current, [index]: !current[index] }));
  }

  function download() {
    const count = selectedLectures(course, options.chapters ?? [], options.lectures);
    if (!count) {
      setNoneSelected(true);
      document.getElementById("chapters")?.focus();
      return;
    }
    if (count > MANY_LECTURES) setAskMany(true);
    else void start();
  }

  async function start() {
    setAskMany(false);
    setStarting(true);
    setError(null);
    const result = await bridge.start_download(options);
    setStarting(false);
    if (result.ok) {
      if (result.queued) {
        onQueued();
      } else {
        dispatch({
          type: "started",
          lectures: result.lectures,
          folder: result.folder,
          at: Date.now(),
          courseId: result.course_id ?? course.id ?? null,
          courseTitle: course.title,
        });
      }
    } else if (result.error.id === "nothing_selected") {
      setNoneSelected(true);
    } else {
      setError(result.error);
    }
  }

  const errorAction = () => {
    if (error && (error.id === "disk_full" || error.id === "folder_not_writable")) void changeFolder();
    else void start();
  };

  const lectureCount = (count: number) =>
    count === 1 ? t("course.chapter_lectures_one") : t("course.chapter_lectures", { count });

  const showImage = Boolean(course.image && !imageBroken);

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-1 items-start gap-8 md:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] md:gap-8">
        <section aria-labelledby="course-name" className="flex flex-col gap-5">
          <div className="card-panel flex flex-col gap-4 overflow-hidden sm:flex-row sm:items-center sm:p-4">
            {showImage && (
              <div className="aspect-video w-full shrink-0 overflow-hidden bg-bg sm:h-[84px] sm:w-[148px] sm:rounded-control sm:border sm:border-divider">
                <img
                  src={course.image!}
                  alt=""
                  onError={() => setImageBroken(true)}
                  className="h-full w-full object-cover"
                />
              </div>
            )}
            <div className="flex min-w-0 flex-col gap-1 px-4 pb-4 sm:p-0">
              <h2 id="course-name" className="text-[17px] font-semibold leading-tight text-text">
                {course.title}
              </h2>
              <p className="text-caption text-muted">
                {t("course.summary", { chapters: course.chapters.length, lectures: course.lecture_count })}
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-medium text-heading">{t("course.chapters_label")}</h3>
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => applyLectures(new Set(course.chapters.flatMap((c) => c.lectures.map((l) => l.key))))}
                  className="cursor-pointer rounded-control px-1.5 py-0.5 text-caption font-medium text-accent-text hover:underline"
                >
                  {t("course.select_all")}
                </button>
                <button
                  type="button"
                  onClick={() => applyLectures(new Set())}
                  className="cursor-pointer rounded-control px-1.5 py-0.5 text-caption font-medium text-muted hover:text-text hover:underline"
                >
                  {t("course.select_none")}
                </button>
              </div>
            </div>

            <div
              id="chapters"
              tabIndex={-1}
              className="card-panel scroll-region max-h-[360px] divide-y divide-divider overflow-y-auto"
            >
              {course.chapters.map((chapter, position) => {
                const count = chapter.lectures.length;
                const selectedInChapter = chapter.lectures.filter((lecture) => selectedSet.has(lecture.key)).length;
                const allChecked = count > 0 && selectedInChapter === count;
                const someChecked = selectedInChapter > 0 && selectedInChapter < count;
                const isOpen = Boolean(expanded[chapter.index]);
                const protectedInChapter = chapter.lectures.filter((lecture) => lecture.protected).length;
                const countLabel = someChecked
                  ? t("course.chapter_selected", { selected: selectedInChapter, total: count })
                  : lectureCount(count);
                return (
                  <div key={chapter.index} className="flex flex-col">
                    <div className="flex items-center justify-between gap-2 px-3.5 py-2.5 transition-colors duration-100 hover:bg-bg/60">
                      <div className="flex min-w-0 flex-1 items-center gap-2">
                        <Checkbox
                          checked={allChecked}
                          indeterminate={someChecked}
                          onChange={(on) => toggleChapter(chapter.index, on)}
                          label={t("course.chapter_row", { number: position + 1, title: chapter.title })}
                        />
                      </div>
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        aria-controls={`chapter-panel-${chapter.index}`}
                        onClick={() => toggleExpanded(chapter.index)}
                        className="flex shrink-0 cursor-pointer items-center gap-2 rounded-control px-2 py-1 text-caption text-muted transition-colors hover:bg-bg hover:text-text"
                      >
                        {protectedInChapter > 0 && (
                          <LockIcon
                            size={14}
                            aria-label={t("course.lecture_protected")}
                            className="shrink-0 text-warning"
                          />
                        )}
                        <span className="font-mono tabular-nums">{countLabel}</span>
                        <CaretDownIcon
                          size={15}
                          aria-hidden
                          className={`transition-transform duration-150 ${isOpen ? "rotate-180" : ""}`}
                        />
                      </button>
                    </div>
                    {isOpen && (
                      <ul
                        id={`chapter-panel-${chapter.index}`}
                        className="divide-y divide-divider/60 border-t border-divider/70 bg-bg/40"
                      >
                        {chapter.lectures.map((lecture) => (
                          <li
                            key={lecture.key}
                            className="flex items-center justify-between gap-3 py-2 pr-4 pl-10 text-caption"
                          >
                            <Checkbox
                              checked={selectedSet.has(lecture.key)}
                              onChange={(on) => toggleLecture(lecture.key, on)}
                              label={lecture.title}
                            />
                            {lecture.protected && (
                              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-warning-soft px-2 py-0.5 text-[12px] font-medium text-warning">
                                <LockIcon size={12} aria-hidden />
                                {t("course.lecture_protected")}
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                );
              })}
            </div>
            {noneSelected && (
              <p role="alert" className="text-caption text-danger">
                {t("course.nothing_selected")}
              </p>
            )}
            {course.protected_count > 0 && (
              <div className="flex items-start gap-2.5 rounded-control bg-warning-soft px-3.5 py-2.5 text-caption text-warning">
                <LockIcon size={17} aria-hidden className="mt-0.5 shrink-0" />
                <span>
                  {course.protected_count === 1
                    ? t("course.protected_note_one")
                    : t("course.protected_note", { count: course.protected_count })}
                </span>
              </div>
            )}
          </div>
        </section>

        <div className="flex flex-col gap-5">
          <fieldset className="flex flex-col">
            <legend className="mb-2 font-medium text-heading">{t("course.save_label")}</legend>
            <div className="card-panel flex flex-col gap-1 px-4 py-2">
              <Checkbox
                checked={options.save_videos}
                onChange={(on) => set({ save_videos: on })}
                label={t("course.save_videos")}
              />
              <Checkbox
                checked={options.save_captions}
                onChange={(on) => set({ save_captions: on })}
                label={t("course.save_captions")}
              />
              {options.save_captions && course.caption_languages.length > 0 && (
                <div className="pl-8">
                  <Select
                    label={t("course.captions_language")}
                    value={options.caption_language ?? course.caption_languages[0].code}
                    onChange={(value) => set({ caption_language: value })}
                    options={[
                      ...(course.caption_languages.length > 1
                        ? [{ value: "all", label: t("course.captions_all") }]
                        : []),
                      ...course.caption_languages.map((language) => ({
                        value: language.code,
                        label: languageName(language.code, language.label),
                      })),
                    ]}
                  />
                </div>
              )}
              <Checkbox
                checked={options.save_files}
                onChange={(on) => set({ save_files: on })}
                label={t("course.save_files")}
              />
              <Checkbox
                checked={options.save_quizzes}
                onChange={(on) => set({ save_quizzes: on })}
                label={t("course.save_quizzes")}
              />
            </div>
          </fieldset>

          {options.save_videos && (
            <Field label={t("course.quality_label")}>
              <Select
                label={t("course.quality_label")}
                value={options.quality}
                onChange={(value) => set({ quality: value as Quality })}
                options={QUALITIES.map((quality) => ({ value: quality, label: t(`course.quality_${quality}`) }))}
              />
            </Field>
          )}

          <Field
            label={t("course.folder_label")}
            id="save-folder-label"
            help={(() => {
              const est = estimateDownloadBytes(course, options);
              const parts: string[] = [];
              if (est != null) parts.push(t("course.estimated_size", { size: formatSize(est) }));
              if (free != null) parts.push(t("course.folder_free", { size: formatSize(free) }));
              return parts.length ? parts.join(" · ") : undefined;
            })()}
          >
            <div className="flex items-center gap-2">
              <div className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-control border border-divider bg-surface px-3 text-caption">
                <FolderIcon size={17} aria-hidden className="shrink-0 text-muted" />
                <span className="truncate" title={options.folder}>
                  {options.folder}
                </span>
              </div>
              <Button aria-describedby="save-folder-label" onClick={() => void changeFolder()}>
                {t("course.folder_change")}
              </Button>
            </div>
          </Field>

          <div className="flex flex-col gap-3">
            <Button
              variant="link"
              aria-expanded={moreOpen}
              aria-controls="more-options"
              onClick={() => setMoreOpen((open) => !open)}
              className="self-start"
            >
              {t("course.more_options")}
              <CaretDownIcon
                size={16}
                aria-hidden
                className={`transition-transform duration-[var(--duration)] ${moreOpen ? "rotate-180" : ""}`}
              />
            </Button>
            {moreOpen && (
              <div id="more-options" className="card-panel flex flex-col gap-4 p-4">
                <div className="flex flex-col gap-1">
                  <Checkbox
                    checked={options.h265}
                    onChange={(on) => set({ h265: on })}
                    label={t("course.h265")}
                    describedBy="h265-help"
                  />
                  <p id="h265-help" className="pl-8 text-caption text-muted">
                    {t("course.h265_help")}
                  </p>
                </div>
                <Field label={t("settings.parallel_lectures")} help={t("settings.parallel_lectures_help")}>
                  <Select
                    label={t("settings.parallel_lectures")}
                    className="w-24"
                    value={String(options.parallel_lectures ?? 2)}
                    onChange={(value) => set({ parallel_lectures: Number(value) })}
                    options={["1", "2", "3", "4"].map((value) => ({ value, label: value }))}
                  />
                </Field>
                <Field label={t("course.parallel_label")} help={t("course.parallel_help")} helpId="parallel-help">
                  <Select
                    label={t("course.parallel_label")}
                    describedBy="parallel-help"
                    className="w-24"
                    value={String(options.parallel)}
                    onChange={(value) => set({ parallel: Number(value) })}
                    options={PARALLEL.map((value) => ({ value, label: value }))}
                  />
                </Field>
                <Checkbox
                  checked={options.numbering}
                  onChange={(on) => set({ numbering: on })}
                  label={t("course.numbering")}
                />
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-3 pt-1">
            <Button variant="primary" icon={DownloadSimpleIcon} onClick={download} disabled={starting}>
              {t("course.download")}
            </Button>
          </div>
        </div>
      </div>

      {error && <ErrorMessage error={error} onAction={errorAction} />}

      <Dialog
        open={askMany}
        title={t("dialog.many_title", { lectures: selectedLectures(course, options.chapters ?? [], options.lectures) })}
        body={t("dialog.many_body")}
        confirm={t("dialog.many_confirm")}
        keep={t("dialog.many_back")}
        onConfirm={() => void start()}
        onKeep={() => setAskMany(false)}
      />
    </div>
  );
}
