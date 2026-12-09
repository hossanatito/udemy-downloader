import {
  CheckIcon as Check,
  CopyIcon as Copy,
  FolderOpenIcon as FolderOpen,
  MagnifyingGlassIcon as Search,
  TrashIcon as Trash2,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useState } from "react";
import { Button, Title } from "../components/ui";
import { t } from "../copy";
import { useApp } from "../state/context";

type LevelFilter = "all" | "warnings" | "errors";

export function ActivityLog() {
  const { bridge, state, dispatch } = useApp();
  const [filter, setFilter] = useState<LevelFilter>("all");
  const [search, setSearch] = useState("");
  const [copied, setCopied] = useState(false);

  // Sync existing logs from backend when opening the tab
  useEffect(() => {
    if (!bridge.get_logs) return;
    void bridge.get_logs().then((entries) => {
      if (entries.length) dispatch({ type: "logs", logs: entries });
    });
  }, [bridge, dispatch]);

  const counts = useMemo(() => {
    let warnings = 0;
    let errors = 0;
    for (const entry of state.logs) {
      if (entry.level === "WARNING") warnings++;
      else if (entry.level === "ERROR" || entry.level === "CRITICAL") errors++;
    }
    return { all: state.logs.length, warnings, errors };
  }, [state.logs]);

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    return state.logs.filter((entry) => {
      if (filter === "warnings" && entry.level !== "WARNING") return false;
      if (filter === "errors" && entry.level !== "ERROR" && entry.level !== "CRITICAL") return false;
      if (query && !entry.message.toLowerCase().includes(query) && !entry.logger.toLowerCase().includes(query)) {
        return false;
      }
      return true;
    });
  }, [state.logs, filter, search]);

  async function copyLogs() {
    if (bridge.copy_logs) {
      await bridge.copy_logs();
    } else {
      const text = filtered.map((e) => `[${e.timestamp}] [${e.level}] ${e.message}`).join("\n");
      await navigator.clipboard?.writeText(text).catch(() => undefined);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  async function clearLogs() {
    await bridge.clear_logs?.();
    dispatch({ type: "clear_logs" });
  }

  return (
    <main aria-label={t("activity.title")} className="flex min-h-0 flex-1 flex-col overflow-hidden px-6 py-7 sm:px-9">
      <div className="screen-enter mx-auto flex min-h-0 w-full max-w-[1040px] flex-1 flex-col gap-5">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-1">
            <Title>{t("activity.title")}</Title>
            <p className="text-caption text-muted">{t("activity.subtitle")}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" onClick={() => void copyLogs()}>
              {copied ? (
                <Check className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Copy className="h-4 w-4" aria-hidden="true" />
              )}
              {copied ? t("done.copied") : t("activity.copy")}
            </Button>
            <Button variant="secondary" onClick={() => void clearLogs()} disabled={state.logs.length === 0}>
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              {t("activity.clear")}
            </Button>
            <Button variant="secondary" onClick={() => void bridge.open_log_folder()}>
              <FolderOpen className="h-4 w-4" aria-hidden="true" />
              {t("about.logs")}
            </Button>
          </div>
        </header>

        {/* Filter bar */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-1 rounded-control border border-divider bg-surface p-0.5">
            {(
              [
                ["all", `${t("activity.filter_all")} (${counts.all})`],
                ["warnings", `${t("activity.filter_warnings")} (${counts.warnings})`],
                ["errors", `${t("activity.filter_errors")} (${counts.errors})`],
              ] as [LevelFilter, string][]
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setFilter(id)}
                className={`h-8 cursor-pointer rounded-[6px] px-3 text-[13px] font-medium transition-colors ${
                  filter === id ? "bg-bg text-text shadow-xs" : "text-muted hover:text-text"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="relative min-w-[200px] flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t("activity.search_placeholder")}
              aria-label={t("activity.search_placeholder")}
              className="h-9 w-full rounded-control border border-divider bg-surface pr-3 pl-9 text-caption text-text placeholder:text-muted/70 focus:border-accent"
            />
          </div>
        </div>

        {/* Log viewport */}
        <div className="card-panel scroll-region selectable min-h-0 flex-1 overflow-y-auto p-3 font-mono text-[12.5px] leading-relaxed">
          {filtered.length === 0 ? (
            <div className="flex h-full min-h-[180px] items-center justify-center font-sans text-caption text-muted">
              {t("activity.empty")}
            </div>
          ) : (
            <ul className="flex flex-col gap-1">
              {filtered.map((entry) => {
                const isError = entry.level === "ERROR" || entry.level === "CRITICAL";
                const isWarn = entry.level === "WARNING";
                return (
                  <li
                    key={entry.id}
                    className={`flex items-start gap-2.5 rounded-[6px] px-2.5 py-1.5 ${
                      isError ? "bg-danger-soft/60" : isWarn ? "bg-warning-soft/60" : "hover:bg-bg/50"
                    }`}
                  >
                    <span className="shrink-0 text-muted tabular-nums">{entry.timestamp}</span>
                    <span
                      className={`w-[62px] shrink-0 text-center text-[11px] font-semibold uppercase ${
                        isError ? "text-danger" : isWarn ? "text-warning" : "text-muted"
                      }`}
                    >
                      {entry.level}
                    </span>
                    <span className="min-w-0 flex-1 break-words whitespace-pre-wrap text-text">{entry.message}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </main>
  );
}
