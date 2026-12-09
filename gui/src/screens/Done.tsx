import { ArrowClockwiseIcon, CheckCircleIcon, FolderOpenIcon, WarningCircleIcon } from "@phosphor-icons/react";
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
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<BridgeError | null>(null);
  const [retrying, setRetrying] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  if (!result) return null;
  const failed = result.failed;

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
    { key: "done.saved", count: result.downloaded, tone: "text-accent-text" },
    { key: "done.already", count: result.already_present, tone: "text-text" },
    { key: "done.protected", count: result.protected, tone: "text-muted" },
    { key: "done.failed", count: failed.length, tone: "text-danger" },
  ].filter((item) => item.count > 0 || item.key === "done.saved");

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
            {t("done.another")}
          </Button>
          <span className="flex-1" />
          {failed.length > 0 && (
            <Button icon={ArrowClockwiseIcon} onClick={() => void retryFailed()} disabled={retrying}>
              {t("done.retry")}
            </Button>
          )}
          <Button variant="primary" icon={FolderOpenIcon} onClick={() => void bridge.open_folder(result.folder)}>
            {t("done.open_folder")}
          </Button>
        </>
      }
    >
      <div className="flex max-w-[760px] flex-col gap-8">
        <div className="flex flex-col gap-3">
          <Title>{result.cancelled ? t("done.title_stopped") : t("done.title")}</Title>
          {result.cancelled && <p className="text-muted">{t("done.stopped_help")}</p>}
          <p className="selectable flex min-w-0 items-center gap-2 text-muted">
            <span className="truncate" title={result.folder}>
              {result.folder}
            </span>
            {result.run_bytes > 0 && (
              <span className="shrink-0 font-mono text-caption">
                {t("download.size", { size: formatSize(result.run_bytes) })}
              </span>
            )}
          </p>
        </div>

        <ul className="flex flex-wrap gap-x-10 gap-y-4">
          {counts.map((item) => (
            <li key={item.key} className={`flex items-center gap-2 text-heading font-medium ${item.tone}`}>
              {item.key === "done.saved" && <CheckCircleIcon size={22} aria-hidden />}
              {item.key === "done.failed" && <WarningCircleIcon size={22} aria-hidden />}
              {t(item.key, { count: item.count })}
            </li>
          ))}
        </ul>

        {error && <ErrorMessage error={error} onAction={() => void retryFailed()} />}

        {failed.length > 0 && (
          <section aria-labelledby="failed-label" className="flex flex-col gap-2">
            <h2 id="failed-label" className="font-semibold text-heading">
              {t("done.failed_label")}
            </h2>
            <ul className="flex flex-col divide-y divide-divider rounded-panel bg-surface px-4">
              {failed.map((lecture, index) => (
                <li key={lecture.key ?? index} className="flex flex-col gap-1 py-3">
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
          <span role="status" className="text-caption text-accent-text">
            {copied ? t("done.copied") : ""}
          </span>
        </div>
      </div>
    </Screen>
  );
}
