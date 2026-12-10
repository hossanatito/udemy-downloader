import {
  ArrowsClockwiseIcon,
  BookOpenIcon,
  DownloadSimpleIcon,
  MagnifyingGlassIcon,
  XIcon,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useState } from "react";
import type { BridgeError, EnrolledCourse } from "../bridge/types";
import { t } from "../copy";
import { useApp } from "../state/context";
import { Button, Checkbox, ErrorMessage, Skeleton } from "./ui";

export function EnrolledCoursesModal({
  open,
  onClose,
  onImport,
}: {
  open: boolean;
  onClose: () => void;
  onImport: (urls: string[], startDownload: boolean) => Promise<void>;
}) {
  const { bridge, state } = useApp();
  const [courses, setCourses] = useState<EnrolledCourse[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<BridgeError | null>(null);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [importing, setImporting] = useState(false);

  async function fetchEnrolled(refresh = false) {
    if (!bridge.list_enrolled_courses) return;
    setLoading(true);
    setError(null);
    const result = await bridge.list_enrolled_courses(refresh);
    setLoading(false);
    if (result.ok) {
      setCourses(result.courses);
    } else {
      setError(result.error);
    }
  }

  useEffect(() => {
    if (!open) return;
    setSelected(new Set());
    setSearch("");
    void fetchEnrolled(false);
  }, [open]);

  const existingIds = useMemo(() => new Set(state.courses.map((c) => c.id)), [state.courses]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return courses;
    return courses.filter((c) => c.title.toLowerCase().includes(q) || c.instructor.toLowerCase().includes(q));
  }, [courses, search]);

  if (!open) return null;

  function toggle(url: string, checked: boolean) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(url);
      else next.delete(url);
      return next;
    });
  }

  async function submit(startDownload: boolean) {
    if (selected.size === 0) return;
    setImporting(true);
    try {
      await onImport([...selected], startDownload);
      onClose();
    } finally {
      setImporting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("dash.enrolled_title")}
      onClick={(e) => {
        if (e.target === e.currentTarget && !importing) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-[2px]"
    >
      <div className="card-elevated flex max-h-[82vh] w-full max-w-[680px] flex-col overflow-hidden shadow-xl">
        <header className="flex items-start justify-between gap-4 border-b border-divider px-6 py-4">
          <div className="flex flex-col gap-0.5">
            <h2 className="text-[17px] font-semibold text-text">{t("dash.enrolled_title")}</h2>
            <p className="text-caption text-muted">{t("dash.enrolled_subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" disabled={loading || importing} onClick={() => void fetchEnrolled(true)}>
              <ArrowsClockwiseIcon size={15} className={loading ? "animate-spin" : ""} aria-hidden />
              {t("library.refresh")}
            </Button>
            <button
              type="button"
              disabled={importing}
              onClick={onClose}
              aria-label="Close"
              className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-control text-muted hover:text-text"
            >
              <XIcon size={18} aria-hidden />
            </button>
          </div>
        </header>

        <div className="border-b border-divider px-6 py-3">
          <div className="relative">
            <MagnifyingGlassIcon
              size={16}
              aria-hidden
              className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t("dash.enrolled_search")}
              aria-label={t("dash.enrolled_search")}
              className="h-9 w-full rounded-control border border-divider bg-surface pr-3 pl-9 text-caption text-text placeholder:text-muted/70 focus:border-accent"
            />
          </div>
        </div>

        <div className="scroll-region min-h-[240px] flex-1 overflow-y-auto px-6 py-4">
          {loading ? (
            <div className="flex flex-col gap-3" aria-busy="true">
              <p className="text-caption text-muted">{t("dash.enrolled_loading")}</p>
              <Skeleton className="h-14 w-full rounded-control" />
              <Skeleton className="h-14 w-full rounded-control" />
              <Skeleton className="h-14 w-full rounded-control" />
            </div>
          ) : error ? (
            <ErrorMessage error={error} onAction={() => void fetchEnrolled(true)} />
          ) : filtered.length === 0 ? (
            <div className="flex flex-col items-center gap-2 py-12 text-center text-muted">
              <BookOpenIcon size={28} className="opacity-60" aria-hidden />
              <p className="text-caption">{t("dash.enrolled_empty")}</p>
            </div>
          ) : (
            <ul className="divide-y divide-divider rounded-panel border border-divider bg-surface/60">
              {filtered.map((item) => {
                const isAdded = existingIds.has(item.slug);
                return (
                  <li key={item.id} className="flex items-center justify-between gap-3 px-4 py-3">
                    <div className="min-w-0 flex-1">
                      <Checkbox
                        checked={selected.has(item.url)}
                        onChange={(on) => toggle(item.url, on)}
                        label={item.title}
                      />
                      <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 pl-8 text-[12px] text-muted">
                        {item.instructor && <span>{item.instructor}</span>}
                        {item.completion_ratio > 0 && (
                          <span className="font-mono tabular-nums">{item.completion_ratio}%</span>
                        )}
                        {isAdded && (
                          <span className="rounded-full bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent-text">
                            {t("dash.status_ready")}
                          </span>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-divider px-6 py-3.5">
          <span className="font-mono text-caption text-muted tabular-nums">
            {selected.size > 0 ? `${selected.size} selected` : `${filtered.length} courses`}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="secondary" disabled={selected.size === 0 || importing} onClick={() => void submit(false)}>
              {t("dash.enrolled_add")}
            </Button>
            <Button
              variant="primary"
              icon={DownloadSimpleIcon}
              disabled={selected.size === 0 || importing}
              onClick={() => void submit(true)}
            >
              {t("dash.enrolled_download")}
            </Button>
          </div>
        </footer>
      </div>
    </div>
  );
}
