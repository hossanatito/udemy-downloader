import { CaretDownIcon, DownloadSimpleIcon, FolderIcon, LinkIcon, LockIcon } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { BridgeError, Course as CourseData, DownloadOptions, Quality, Settings } from "../bridge/types";
import { Button, Checkbox, Dialog, ErrorMessage, Field, Screen, Select, Skeleton, Title } from "../components/ui";
import { errorText, t } from "../copy";
import { formatSize, isCourseLink, languageName } from "../format";
import { useApp } from "../state/context";

/** More than this many lectures asks first (dialog.many_*). */
export const MANY_LECTURES = 100;
const QUALITIES: Quality[] = ["best", "1080", "720", "480"];
const PARALLEL = Array.from({ length: 10 }, (_, index) => String(index + 1));

export function optionsFor(course: CourseData, settings: Settings): DownloadOptions {
  const codes = course.caption_languages.map((language) => language.code);
  return {
    chapters: course.chapters.map((chapter) => chapter.index),
    folder: settings.folder,
    quality: settings.quality,
    caption_language:
      settings.caption_language && codes.includes(settings.caption_language)
        ? settings.caption_language
        : (course.default_caption_language ?? codes[0] ?? null),
    save_videos: settings.save_videos,
    save_captions: settings.save_captions,
    save_files: settings.save_files,
    save_quizzes: settings.save_quizzes,
    h265: settings.h265,
    parallel: settings.parallel,
    numbering: settings.numbering,
  };
}

export function selectedLectures(course: CourseData, chapters: number[]): number {
  return course.chapters
    .filter((chapter) => chapters.includes(chapter.index))
    .reduce((sum, chapter) => sum + chapter.lectures.length, 0);
}

export function Course() {
  const { bridge, state, dispatch } = useApp();
  const course = state.course;
  const [url, setUrl] = useState(course?.url ?? "");
  const [loading, setLoading] = useState(false);
  const [linkError, setLinkError] = useState<BridgeError | null>(null);
  const [error, setError] = useState<BridgeError | null>(null);
  const loadedUrl = useRef(course?.url ?? "");
  // where CourseOptions puts the Download button: in the footer, next to Back
  const [footerSlot, setFooterSlot] = useState<HTMLSpanElement | null>(null);

  async function load(link: string) {
    loadedUrl.current = link;
    setLoading(true);
    setError(null);
    setLinkError(null);
    dispatch({ type: "course", course: null });
    const result = await bridge.load_course(link);
    if (loadedUrl.current !== link) return; // a newer link was pasted meanwhile
    setLoading(false);
    if (result.ok) dispatch({ type: "course", course: result.course });
    else if (result.error.id === "not_a_course_link") setLinkError(result.error);
    else setError(result.error);
  }

  // look the course up as soon as the field holds a course link; say so if it holds something else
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

  return (
    <Screen
      label={t("course.title")}
      footer={
        <>
          <Button onClick={() => dispatch({ type: "step", step: "sign_in" })}>{t("nav.back")}</Button>
          <span className="flex-1" />
          <span ref={setFooterSlot} className="contents" />
        </>
      }
    >
      <div className="flex flex-col gap-7">
        <Title>{t("course.title")}</Title>
        <div className="flex max-w-[680px] flex-col gap-2">
          <label htmlFor="course-link" className="font-medium text-heading">
            {t("course.link_label")}
          </label>
          <p id="course-link-help" className="-mt-1 text-caption text-muted">
            {t("course.link_help")}
          </p>
          <div className="relative">
            <LinkIcon
              size={19}
              aria-hidden
              className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted"
            />
            <input
              id="course-link"
              type="url"
              autoFocus={!course}
              spellCheck={false}
              autoComplete="off"
              value={url}
              aria-describedby={`course-link-help${linkError ? " course-link-error" : ""}`}
              aria-invalid={Boolean(linkError)}
              onChange={(event) => setUrl(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !loading && isCourseLink(url)) void load(url.trim());
              }}
              className={`h-11 w-full rounded-control border bg-bg pr-3.5 pl-10 text-text transition-colors duration-150 ease-token ${
                linkError ? "border-danger" : "border-strong hover:border-text/50"
              }`}
            />
          </div>
          {linkError && <LinkError />}
        </div>

        <div aria-live="polite" className="sr-only">
          {loading ? t("course.loading") : ""}
        </div>
        {loading && <CourseSkeleton />}
        {!loading && error && <ErrorMessage error={error} onAction={() => void load(url.trim())} />}
        {!loading && !error && !course && !linkError && (
          <div className="card-panel max-w-[680px] px-5 py-6 text-muted">{t("course.empty")}</div>
        )}
        {!loading && course && state.settings && (
          <CourseOptions key={course.url} course={course} settings={state.settings} footerSlot={footerSlot} />
        )}
      </div>
    </Screen>
  );
}

function LinkError() {
  // not_a_course_link has no button: the fix is in the field above
  const { what, next } = errorText({ id: "not_a_course_link", params: {}, details: "" });
  return (
    <p id="course-link-error" role="alert" className="text-caption text-danger">
      <span className="font-medium">{what}</span> {next}
    </p>
  );
}

function CourseSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-8 md:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] md:gap-10">
      <div className="flex flex-col gap-5">
        <div className="card-elevated overflow-hidden">
          <Skeleton className="aspect-video w-full rounded-none" />
          <div className="flex flex-col gap-2.5 p-5">
            <Skeleton className="h-6 w-3/4" />
            <Skeleton className="h-4 w-1/3" />
          </div>
        </div>
        <Skeleton className="h-[220px] w-full rounded-panel" />
      </div>
      <div className="flex flex-col gap-4">
        <Skeleton className="h-[196px] w-full rounded-panel" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    </div>
  );
}

function CourseOptions({
  course,
  settings,
  footerSlot,
}: {
  course: CourseData;
  settings: Settings;
  footerSlot: HTMLElement | null;
}) {
  const { bridge, dispatch } = useApp();
  const [options, setOptions] = useState(() => optionsFor(course, settings));
  const [free, setFree] = useState<number | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const [noneSelected, setNoneSelected] = useState(false);
  const [askMany, setAskMany] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<BridgeError | null>(null);
  const [imageBroken, setImageBroken] = useState(false);

  const set = (change: Partial<DownloadOptions>) => setOptions((current) => ({ ...current, ...change }));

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

  function toggleChapter(index: number, on: boolean) {
    setNoneSelected(false);
    set({
      chapters: on ? [...options.chapters, index].sort((a, b) => a - b) : options.chapters.filter((c) => c !== index),
    });
  }

  function download() {
    if (!options.chapters.length) {
      setNoneSelected(true);
      document.getElementById("chapters")?.focus();
      return;
    }
    if (selectedLectures(course, options.chapters) > MANY_LECTURES) setAskMany(true);
    else void start();
  }

  async function start() {
    setAskMany(false);
    setStarting(true);
    setError(null);
    const result = await bridge.start_download(options);
    setStarting(false);
    if (result.ok) dispatch({ type: "started", lectures: result.lectures, folder: result.folder, at: Date.now() });
    else if (result.error.id === "nothing_selected") setNoneSelected(true);
    else setError(result.error);
  }

  const errorAction = () => {
    if (error && (error.id === "disk_full" || error.id === "folder_not_writable")) void changeFolder();
    else void start();
  };

  const lectureCount = (count: number) =>
    count === 1 ? t("course.chapter_lectures_one") : t("course.chapter_lectures", { count });

  const showImage = Boolean(course.image && !imageBroken);

  return (
    <>
      <div className="grid grid-cols-1 items-start gap-8 md:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] md:gap-10">
        <section aria-labelledby="course-name" className="flex flex-col gap-6">
          <div className="card-elevated group overflow-hidden">
            {showImage && (
              <div className="aspect-video w-full overflow-hidden border-b border-divider bg-surface">
                <img
                  src={course.image!}
                  alt=""
                  onError={() => setImageBroken(true)}
                  className="size-full object-cover transition-transform duration-300 ease-token group-hover:scale-[1.02]"
                />
              </div>
            )}
            <div className="flex flex-col gap-1.5 p-5">
              <h2 id="course-name" className="font-semibold tracking-[-0.015em] text-title">
                {course.title}
              </h2>
              <p className="text-caption text-muted tabular-nums">
                {t("course.summary", { chapters: course.chapters.length, lectures: course.lecture_count })}
              </p>
              {course.protected_count > 0 && (
                <p className="mt-2 flex items-start gap-2 border-t border-divider pt-3 text-caption text-muted">
                  <LockIcon size={17} aria-hidden className="mt-0.5 shrink-0" />
                  <span>
                    {course.protected_count === 1
                      ? t("course.protected_note_one")
                      : t("course.protected_note", { count: course.protected_count })}
                  </span>
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-4">
              <h3 id="chapters-label" className="font-medium text-heading">
                {t("course.chapters_label")}
              </h3>
              <div className="flex gap-4">
                <Button
                  variant="link"
                  onClick={() => {
                    setNoneSelected(false);
                    set({ chapters: course.chapters.map((chapter) => chapter.index) });
                  }}
                >
                  {t("course.select_all")}
                </Button>
                <Button variant="link" onClick={() => set({ chapters: [] })}>
                  {t("course.select_none")}
                </Button>
              </div>
            </div>
            <div
              id="chapters"
              role="group"
              tabIndex={-1}
              aria-labelledby="chapters-label"
              aria-describedby={noneSelected ? "nothing-selected" : undefined}
              className={`card-elevated flex flex-col divide-y divide-divider overflow-hidden ${
                noneSelected ? "ring-2 ring-danger" : ""
              }`}
            >
              {course.chapters.map((chapter, position) => (
                <div
                  key={chapter.index}
                  className="flex items-center gap-3 px-4 py-1 transition-colors duration-150 ease-token hover:bg-surface"
                >
                  <Checkbox
                    checked={options.chapters.includes(chapter.index)}
                    onChange={(on) => toggleChapter(chapter.index, on)}
                    // chapters are numbered by position: the parser's chapter_index also counts lectures
                    label={t("course.chapter_row", { number: position + 1, title: chapter.title })}
                  />
                  <span className="shrink-0 text-caption text-muted tabular-nums">
                    {lectureCount(chapter.lectures.length)}
                  </span>
                </div>
              ))}
            </div>
            {noneSelected && (
              <p id="nothing-selected" role="alert" className="text-caption font-medium text-danger">
                {t("course.nothing_selected")}
              </p>
            )}
          </div>
        </section>

        <div className="flex flex-col gap-6">
          <fieldset className="card-panel flex flex-col p-4">
            <legend className="sr-only">{t("course.save_label")}</legend>
            <span aria-hidden className="mb-2 font-medium text-heading">
              {t("course.save_label")}
            </span>
            <div className="flex flex-col divide-y divide-divider">
              <div className="flex items-center py-1">
                <Checkbox
                  checked={options.save_videos}
                  onChange={(on) => set({ save_videos: on })}
                  label={t("course.save_videos")}
                />
              </div>
              <div className="flex flex-wrap items-center gap-3 py-1">
                <Checkbox
                  checked={options.save_captions}
                  onChange={(on) => set({ save_captions: on })}
                  label={t("course.save_captions")}
                />
                {options.save_captions && course.caption_languages.length > 0 && (
                  <Select
                    label={t("course.captions_language")}
                    className="w-40"
                    value={options.caption_language ?? course.caption_languages[0].code}
                    onChange={(code) => set({ caption_language: code })}
                    options={course.caption_languages.map((language) => ({
                      value: language.code,
                      label: languageName(language.code, language.label),
                    }))}
                  />
                )}
              </div>
              <div className="flex items-center py-1">
                <Checkbox
                  checked={options.save_files}
                  onChange={(on) => set({ save_files: on })}
                  label={t("course.save_files")}
                />
              </div>
              <div className="flex items-center py-1">
                <Checkbox
                  checked={options.save_quizzes}
                  onChange={(on) => set({ save_quizzes: on })}
                  label={t("course.save_quizzes")}
                />
              </div>
            </div>
          </fieldset>

          <div className="card-panel flex flex-col gap-5 p-4">
            <Field label={t("course.quality_label")}>
              <Select
                label={t("course.quality_label")}
                value={options.quality}
                onChange={(quality) => set({ quality })}
                options={QUALITIES.map((quality) => ({ value: quality, label: t(`course.quality_${quality}`) }))}
              />
            </Field>

            <Field id="save-folder-label" label={t("course.folder_label")}>
              <div className="flex gap-2.5">
                <span className="selectable flex h-10 min-w-0 flex-1 items-center gap-2 rounded-control border border-strong bg-bg px-3">
                  <FolderIcon size={18} aria-hidden className="shrink-0 text-muted" />
                  <span className="truncate text-caption" title={options.folder}>
                    {options.folder}
                  </span>
                </span>
                <Button aria-describedby="save-folder-label" onClick={() => void changeFolder()}>
                  {t("course.folder_change")}
                </Button>
              </div>
              <p className="font-mono text-caption text-muted tabular-nums">
                {free != null ? t("course.folder_free", { size: formatSize(free) }) : " "}
              </p>
            </Field>
          </div>

          <div className="flex flex-col gap-3">
            <Button
              variant="link"
              className="self-start"
              aria-expanded={moreOpen}
              aria-controls="more-options"
              onClick={() => setMoreOpen(!moreOpen)}
            >
              {t("course.more_options")}
              <CaretDownIcon
                size={16}
                aria-hidden
                className={`transition-transform duration-200 ease-token ${moreOpen ? "rotate-180" : ""}`}
              />
            </Button>
            {moreOpen && (
              <div id="more-options" className="card-panel flex flex-col gap-5 p-4">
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
        </div>
      </div>

      {error && <ErrorMessage error={error} onAction={errorAction} />}

      {footerSlot &&
        createPortal(
          <Button variant="primary" icon={DownloadSimpleIcon} onClick={download} disabled={starting}>
            {t("course.download")}
          </Button>,
          footerSlot,
        )}

      <Dialog
        open={askMany}
        title={t("dialog.many_title", { lectures: selectedLectures(course, options.chapters) })}
        body={t("dialog.many_body")}
        confirm={t("dialog.many_confirm")}
        keep={t("dialog.many_back")}
        onConfirm={() => void start()}
        onKeep={() => setAskMany(false)}
      />
    </>
  );
}
