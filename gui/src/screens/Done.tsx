import {
  ArrowClockwiseIcon,
  CheckCircleIcon,
  CheckIcon,
  FolderOpenIcon,
  LockIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type { BridgeError } from "../bridge/types";
import { Button, ErrorMessage, Screen, Title } from "../components/ui";
import { reasonText, t } from "../copy";
import { formatSize } from "../format";
import { retry } from "../state/actions";
import { useApp } from "../state/context";

export function Done() {
  const { bridge, state, dispatch } = useApp();
  const result = state.result;
  const course = state.course;
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<BridgeError | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [imageBroken, setImageBroken] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  if (!result) return null;
  const failed = result.failed;
  const targetId = result.course_id ?? state.download?.courseId ?? course?.id ?? null;
  const matchedCourse = targetId ? state.courses.find((c) => c.id === targetId) : null;
  const coverImage = matchedCourse?.image ?? (course?.id === targetId || !targetId ? course?.image : null);
  const displayTitle = matchedCourse?.title ?? state.download?.courseTitle ?? course?.title;
  const showImage = Boolean(coverImage && !imageBroken);

  async function copyDetails() {
    await bridge.copy_details();
    setCopied(true);
  }

  async function retryFailed() {
    setRetrying(true);
    setError(await retry(bridge, dispatch));
    setRetrying(false);
  }

  const counts = [
    { key: "done.saved", count: result.downloaded, tone: "text-accent-text", icon: CheckCircleIcon, fill: true },
    { key: "done.already", count: result.already_present, tone: "text-text", icon: CheckIcon, fill: false },
    { key: "done.protected", count: result.protected, tone: "text-muted", icon: LockIcon, fill: false },
    { key: "done.failed", count: failed.length, tone: "text-danger", icon: WarningCircleIcon, fill: true },
  ].filter((item) => item.count > 0 || item.key === "done.saved");

  async function openInPlayer() {
    if (bridge.get_library) {
      const lib = await bridge.get_library();
      dispatch({ type: "library", library: lib });
    }
    dispatch({ type: "open_player", courseId: targetId });
  }

  return (
    <Screen
      label={t("done.title")}
      footer={
        <>
          <Button
            onClick={() => {
              dispatch({ type: "course", course: null });
              dispatch({ type: "step", step: "course" });
            }}
          >
            {t("dash.back_courses")}
          </Button>
          <span className="flex-1" />
          {failed.length > 0 && (
            <Button icon={ArrowClockwiseIcon} onClick={() => void retryFailed()} disabled={retrying}>
              {t("done.retry")}
            </Button>
          )}
          <Button variant="secondary" icon={FolderOpenIcon} onClick={() => void bridge.open_folder(result.folder)}>
            {t("done.open_folder")}
          </Button>
          {(result.downloaded > 0 || result.already_present > 0) && (
            <Button variant="primary" onClick={() => void openInPlayer()}>
              {t("dash.watch")}
            </Button>
          )}
        </>
      }
    >
      <div className="flex max-w-[780px] flex-col gap-7">
        <div className="card-elevated flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:gap-5">
          {showImage && (
            <div className="aspect-video w-full shrink-0 overflow-hidden rounded-control border border-divider bg-surface sm:w-44">
              <img src={coverImage!} alt="" onError={() => setImageBroken(true)} className="size-full object-cover" />
            </div>
          )}
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <Title>{result.cancelled ? t("done.title_stopped") : t("done.title")}</Title>
            {displayTitle && <p className="truncate font-medium text-text">{displayTitle}</p>}
            {result.cancelled && <p className="text-caption text-muted">{t("done.stopped_help")}</p>}
            <p className="selectable mt-1 flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-caption text-muted">
              <span className="truncate" title={result.folder}>
                {result.folder}
              </span>
              {result.run_bytes > 0 && (
                <span className="shrink-0 font-mono tabular-nums">
                  {t("download.size", { size: formatSize(result.run_bytes) })}
                </span>
              )}
            </p>
          </div>
        </div>

        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {counts.map((item) => {
            const Icon = item.icon;
            return (
              <li
                key={item.key}
                className={`card-panel flex items-center gap-2.5 px-4 py-3.5 text-heading font-medium tabular-nums ${item.tone}`}
              >
                <Icon size={20} weight={item.fill ? "fill" : "regular"} aria-hidden className="shrink-0" />
                <span>{t(item.key, { count: item.count })}</span>
              </li>
            );
          })}
        </ul>

        {error && <ErrorMessage error={error} onAction={() => void retryFailed()} />}

        {failed.length > 0 && (
          <section aria-labelledby="failed-label" className="flex flex-col gap-2">
            <h2 id="failed-label" className="font-semibold text-heading">
              {t("done.failed_label")}
            </h2>
            <ul className="card-elevated flex flex-col divide-y divide-divider overflow-hidden">
              {failed.map((lecture, index) => (
                <li key={lecture.key ?? index} className="flex flex-col gap-1 px-4 py-3">
                  <span className="font-medium">{lecture.title}</span>
                  {lecture.reason && <span className="text-caption text-danger">{reasonText(lecture.reason)}</span>}
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="flex items-center gap-3">
          <Button variant="link" onClick={() => void copyDetails()}>
            {t("done.copy_details")}
          </Button>
          <span role="status" className="text-caption font-medium text-accent-text">
            {copied ? t("done.copied") : ""}
          </span>
        </div>
      </div>
    </Screen>
  );
}
