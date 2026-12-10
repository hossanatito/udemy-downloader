import {
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  InfoIcon,
  LockIcon,
  MinusCircleIcon,
  PauseIcon,
  PlayIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Button, Dialog, ErrorMessage, ProgressBar, Screen, Title } from "../components/ui";
import { reasonText, t } from "../copy";
import { formatDuration, formatSize } from "../format";
import { retry } from "../state/actions";
import { useApp } from "../state/context";
import { finishedCount, type Download as DownloadState, type LectureRow } from "../state/store";

/** "About 24 minutes left", from the pace so far (excluding paused time). Nothing until three lectures have an outcome. */
export function timeLeft(download: DownloadState, now: number): string | null {
  const done = finishedCount(download);
  const left = download.lectures.length - done;
  if (done < 3 || left <= 0 || download.paused) return null;
  const activeMs = Math.max(1000, now - download.startedAt - (download.pausedMs || 0));
  const perLecture = activeMs / 1000 / done;
  return t("download.time_left", { time: formatDuration(perLecture * left) });
}

/** The lectures grouped by chapter, each numbered by its place in the course (as on the Course step). */
export function chaptersOf(lectures: LectureRow[], courseChapters: number[]) {
  const chapters: { index: number; number: number; title: string; lectures: LectureRow[] }[] = [];
  for (const lecture of lectures) {
    const last = chapters[chapters.length - 1];
    if (last && last.index === lecture.chapter_index) last.lectures.push(lecture);
    else {
      const position = courseChapters.indexOf(lecture.chapter_index);
      chapters.push({
        index: lecture.chapter_index,
        number: position >= 0 ? position + 1 : chapters.length + 1,
        title: lecture.chapter,
        lectures: [lecture],
      });
    }
  }
  return chapters;
}

export function Download() {
  const { bridge, state, dispatch } = useApp();
  const download = state.download;
  const course = state.course;
  const [askCancel, setAskCancel] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [announced, setAnnounced] = useState("");
  const [imageBroken, setImageBroken] = useState(false);
  const lastAnnounce = useRef({ done: 0, at: 0 });

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    setImageBroken(false);
  }, [download?.courseId]);

  const done = download ? finishedCount(download) : 0;
  const total = download?.lectures.length ?? 0;

  // the polite live region speaks every 10 lectures or 30 seconds, never on every event
  useEffect(() => {
    if (!download || done === 0) return;
    const last = lastAnnounce.current;
    const time = Date.now();
    if (done - last.done >= 10 || (done > last.done && time - last.at >= 30000) || done === total) {
      lastAnnounce.current = { done, at: time };
      setAnnounced(t("download.announce", { done, total }));
    }
  }, [done, total, download]);

  const courseChapters = useMemo(() => course?.chapters.map((chapter) => chapter.index) ?? [], [course]);
  const chapters = useMemo(
    () => chaptersOf(download?.lectures ?? [], courseChapters),
    [download?.lectures, courseChapters],
  );

  // keep the lecture that is running in view
  useEffect(() => {
    if (!download?.current) return;
    document.getElementById(`lecture-${download.current}`)?.scrollIntoView?.({ block: "nearest" });
  }, [download?.current]);

  if (!download) return null;
  const matchedCourse = download.courseId ? state.courses.find((c) => c.id === download.courseId) : null;
  const coverImage =
    matchedCourse?.image ?? (course?.id === download.courseId || !download.courseId ? course?.image : null);
  const displayTitle = download.courseTitle ?? matchedCourse?.title ?? course?.title;
  const running = download.lectures.find((lecture) => lecture.status === "downloading");
  const aggregateSpeed = download.lectures.reduce(
    (sum, lecture) => sum + (lecture.status === "downloading" && lecture.speed ? lecture.speed : 0),
    0,
  );
  const queuedCount = state.courses.filter((c) => c.status === "queued").length;
  const pausing = download.paused && Boolean(running);
  const title = download.paused && !running ? t("download.paused_title") : t("download.title");
  const overall = total ? (100 * done) / total : 0;
  const left = timeLeft(download, now);
  const showImage = Boolean(coverImage && !imageBroken);

  return (
    <Screen
      label={t("download.title")}
      top={
        <div className="flex flex-col gap-3.5">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => dispatch({ type: "step", step: "course" })}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-control px-1 py-0.5 text-caption font-medium text-muted transition-colors hover:text-text"
            >
              ← {t("dash.back_courses")}
            </button>
          </div>
          <div className="flex items-center gap-4">
            {showImage && (
              <div className="hidden aspect-video w-24 shrink-0 overflow-hidden rounded-control border border-divider bg-surface sm:block">
                <img src={coverImage!} alt="" onError={() => setImageBroken(true)} className="size-full object-cover" />
              </div>
            )}
            <div className="min-w-0 flex-1">
              <Title aside={left && <span className="text-caption text-muted tabular-nums">{left}</span>}>
                {title}
              </Title>
              {displayTitle && <p className="mt-0.5 truncate text-caption text-muted">{displayTitle}</p>}
            </div>
          </div>
          <ProgressBar value={overall} label={t("download.overall", { done, total })} />
          <div className="flex flex-wrap justify-between gap-4 text-caption text-muted tabular-nums">
            <span>{t("download.overall", { done, total })}</span>
            <span className="flex items-center gap-3 font-mono">
              {aggregateSpeed > 0 && !download.paused && (
                <span className="text-accent-text">{t("download.speed", { speed: formatSize(aggregateSpeed) })}</span>
              )}
              <span>{t("download.size", { size: formatSize(download.runBytes) })}</span>
            </span>
          </div>
          <p aria-live="polite" className="min-h-6 font-medium text-warning empty:hidden">
            {pausing ? t("download.pausing") : ""}
          </p>
          <p aria-live="polite" className="sr-only">
            {announced}
          </p>
        </div>
      }
      footer={
        <>
          <p className="flex-1 text-caption text-muted">{download.error ? "" : t("download.awake")}</p>
          {!download.error &&
            (download.paused ? (
              <Button icon={PlayIcon} onClick={() => void bridge.resume()}>
                {t("download.resume")}
              </Button>
            ) : (
              <Button icon={PauseIcon} onClick={() => void bridge.pause()}>
                {t("download.pause")}
              </Button>
            ))}
          {!download.error && queuedCount > 0 && bridge.cancel_all && (
            <Button onClick={() => void bridge.cancel_all?.()}>{t("download.cancel_all")}</Button>
          )}
          {!download.error && <Button onClick={() => setAskCancel(true)}>{t("download.cancel")}</Button>}
        </>
      }
    >
      <div className="flex flex-col gap-7">
        {download.error && (
          <ErrorMessage
            error={download.error}
            onAction={() => {
              const id = download.error?.id;
              if (id === "disk_full" || id === "folder_not_writable") dispatch({ type: "step", step: "course" });
              else
                void retry(bridge, dispatch).then(
                  (error) => error && dispatch({ type: "events", events: [{ type: "run_error", error }] }),
                );
            }}
          />
        )}

        {download.notices.length > 0 && (
          <div
            role="status"
            aria-live="polite"
            className="flex flex-col gap-2 rounded-panel border border-warning/30 bg-surface p-4"
          >
            <div className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-2 text-caption font-semibold text-warning">
                <WarningCircleIcon size={18} weight="fill" aria-hidden />
                {t("download.notices_title")}
              </span>
              <Button variant="link" onClick={() => void bridge.open_log_folder()}>
                {t("download.notices_logs")}
              </Button>
            </div>
            <ul className="flex flex-col gap-1 text-caption text-muted">
              {download.notices.slice(-4).map((notice) => (
                <li key={notice.id} className={notice.level === "error" ? "text-danger" : ""}>
                  {notice.title ? `${notice.title}: ` : ""}
                  {notice.message}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex flex-col gap-6">
          {chapters.map((chapter) => (
            <section key={chapter.index} aria-labelledby={`chapter-${chapter.index}`} className="flex flex-col gap-2">
              <h2 id={`chapter-${chapter.index}`} className="font-semibold text-heading">
                {t("course.chapter_row", { number: chapter.number, title: chapter.title })}
              </h2>
              <ul className="card-elevated flex flex-col divide-y divide-divider overflow-hidden">
                {chapter.lectures.map((lecture) => (
                  <Lecture key={lecture.key} lecture={lecture} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>

      <Dialog
        open={askCancel}
        title={t("dialog.cancel_title")}
        body={t("dialog.cancel_body")}
        confirm={t("dialog.cancel_confirm")}
        keep={t("dialog.cancel_keep")}
        onConfirm={() => {
          setAskCancel(false);
          void bridge.cancel();
        }}
        onKeep={() => setAskCancel(false)}
      />
    </Screen>
  );
}

function Lecture({ lecture }: { lecture: LectureRow }) {
  const active = lecture.status === "downloading";
  return (
    <li
      id={`lecture-${lecture.key}`}
      className={`flex flex-col gap-2 px-4 py-3 transition-colors duration-150 ease-token ${
        active ? "bg-accent-soft/50" : ""
      }`}
    >
      <div className="flex items-center justify-between gap-6">
        <span className={`min-w-0 truncate ${active ? "font-medium text-text" : ""}`}>{lecture.title}</span>
        <Status lecture={lecture} />
      </div>
      {active && <ProgressBar thin value={lecture.percent} label={lecture.title} />}
    </li>
  );
}

function Status({ lecture }: { lecture: LectureRow }) {
  const line = "flex shrink-0 items-center gap-2 text-right text-caption";
  switch (lecture.status) {
    case "waiting":
      return (
        <span className={`${line} text-muted`}>
          <ClockIcon size={18} aria-hidden />
          {t("download.status_waiting")}
        </span>
      );
    case "downloading": {
      const phaseLabel =
        lecture.phase === "captions"
          ? t("download.status_captions")
          : lecture.phase === "files"
            ? t("download.status_files")
            : lecture.phase === "encoding"
              ? t("download.status_encoding")
              : t("download.status_downloading");
      return (
        <span className={`${line} font-medium text-accent-text`}>
          {lecture.speed != null && (
            <span className="font-mono font-normal text-muted tabular-nums">
              {t("download.speed", { speed: formatSize(lecture.speed) })}
            </span>
          )}
          {phaseLabel}
        </span>
      );
    }
    case "done":
      return (
        <span className={`${line} text-accent-text`}>
          <CheckCircleIcon size={18} weight="fill" aria-hidden />
          {t("download.status_done")}
        </span>
      );
    case "already":
      return (
        <span className={`${line} text-muted`}>
          <CheckIcon size={18} aria-hidden />
          {t("download.status_already")}
        </span>
      );
    case "protected":
      return (
        <span className={`${line} text-muted`}>
          <LockIcon size={18} aria-hidden />
          {t("download.status_protected")}
        </span>
      );
    case "stopped":
      return (
        <span className={`${line} text-muted`}>
          <MinusCircleIcon size={18} aria-hidden />
          {t("download.status_stopped")}
        </span>
      );
    case "skipped":
      // nothing to save, so not a failure: the reason says why
      return (
        <span className={`${line} min-w-0 text-muted`}>
          <InfoIcon size={18} aria-hidden className="shrink-0" />
          <span className="min-w-0">{reasonText(lecture.reason ?? { id: "video_missing", params: {} })}</span>
        </span>
      );
    case "failed":
      return (
        <span className={`${line} min-w-0 text-danger`}>
          <WarningCircleIcon size={18} weight="fill" aria-hidden className="shrink-0" />
          <span className="min-w-0">
            {t("download.status_failed")}
            {lecture.reason ? `: ${reasonText(lecture.reason)}` : ""}
          </span>
        </span>
      );
  }
}
