import { useState } from "react";
import { ArrowSquareOutIcon, CheckIcon, DownloadSimpleIcon, GearSixIcon, WifiSlashIcon } from "@phosphor-icons/react";
import { t } from "../copy";
import { useApp } from "../state/context";
import { STEPS, type Step } from "../state/store";
import { AppLogo } from "./AppLogo";
import { Button } from "./ui";

const NAMES: Record<Step, string> = {
  sign_in: "steps.sign_in",
  course: "steps.course",
  download: "steps.download",
  done: "steps.done",
};

/** Which finished steps can be opened again. Never while a download runs: it would leave it without a screen. */
export function canGoBackTo(target: Step, step: Step, hasCourse: boolean): boolean {
  if (step === "download") return false;
  const reached = STEPS.indexOf(step);
  const index = STEPS.indexOf(target);
  if (index >= reached) return false;
  if (target === "course") return hasCourse || step === "done";
  return target === "sign_in";
}

export function TopBar() {
  const { state, dispatch } = useApp();
  const current = STEPS.indexOf(state.step);
  const inSettings = state.view !== "steps";
  return (
    <header className="border-b border-divider bg-bg">
      <div className="mx-auto flex min-h-16 max-w-[1040px] flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-2 md:grid md:grid-cols-[1fr_auto_1fr] md:gap-6 sm:px-8 md:py-0">
        <div className="flex items-center gap-2.5">
          <AppLogo size={26} />
          <span className="font-semibold tracking-[-0.015em] text-text">{t("app.name")}</span>
        </div>
        <nav aria-label={t("steps.label")} className="order-3 w-full md:order-none md:w-auto">
          <ol className="flex flex-wrap items-center gap-x-1 gap-y-1 md:gap-x-1.5">
            {STEPS.map((step, index) => {
              const done = index < current;
              const isCurrent = index === current && !inSettings;
              const open = done && canGoBackTo(step, state.step, Boolean(state.course));
              const content = (
                <>
                  <span
                    className={`grid size-6 place-items-center rounded-full text-[12px] font-semibold tabular-nums transition-colors duration-200 ease-token ${
                      done
                        ? "bg-accent text-on-accent"
                        : isCurrent
                          ? "bg-accent-soft text-accent-text ring-1 ring-inset ring-accent"
                          : "border border-divider bg-surface text-muted"
                    }`}
                  >
                    {done ? <CheckIcon size={13} weight="bold" aria-hidden /> : index + 1}
                  </span>
                  <span
                    className={`text-caption transition-colors duration-200 ease-token ${
                      isCurrent ? "font-semibold text-text" : done ? "font-medium text-text" : "text-muted"
                    }`}
                  >
                    {t(NAMES[step])}
                  </span>
                </>
              );
              return (
                <li key={step} aria-current={isCurrent ? "step" : undefined} className="flex items-center">
                  {index > 0 && (
                    <span
                      aria-hidden
                      className={`mr-1.5 hidden h-px w-4 md:block ${done || isCurrent ? "bg-accent/50" : "bg-divider"}`}
                    />
                  )}
                  {open ? (
                    <button
                      type="button"
                      className="flex h-10 items-center gap-2 rounded-control px-2 transition-colors duration-150 ease-token hover:bg-surface"
                      onClick={() => dispatch({ type: "step", step })}
                    >
                      {content}
                    </button>
                  ) : (
                    <span className="flex h-10 items-center gap-2 px-2">{content}</span>
                  )}
                </li>
              );
            })}
          </ol>
        </nav>
        <div className="flex justify-end">
          <button
            type="button"
            title={t("nav.settings")}
            aria-label={t("nav.settings")}
            aria-pressed={inSettings}
            onClick={() => dispatch({ type: "view", view: inSettings ? "steps" : "settings" })}
            className={`grid size-10 place-items-center rounded-control border transition-colors duration-150 ease-token ${
              inSettings
                ? "border-divider bg-surface text-text"
                : "border-transparent text-muted hover:border-divider hover:bg-surface hover:text-text"
            }`}
          >
            <GearSixIcon size={20} weight={inSettings ? "fill" : "regular"} aria-hidden />
          </button>
        </div>
      </div>
      <p className="sr-only" aria-live="polite">
        {t("steps.current", { number: current + 1, name: t(NAMES[state.step]) })}
      </p>
    </header>
  );
}

export function OfflineBanner() {
  const { state } = useApp();
  if (state.online) return null;
  return (
    <div role="status" className="border-b border-divider bg-warning-soft">
      <div className="mx-auto flex max-w-[1040px] items-center gap-3 px-4 py-2.5 text-caption font-medium text-warning sm:px-8">
        <WifiSlashIcon size={20} aria-hidden className="shrink-0" />
        {t("banner.offline")}
      </div>
    </div>
  );
}

export function UpdateBanner() {
  const { bridge, state } = useApp();
  const [downloading, setDownloading] = useState(false);
  // About has its own update row; one place to act on an update at a time
  if (!state.update || state.tab === "about") return null;
  const { url, installer_url, checksums_url } = state.update;

  async function install() {
    if (!bridge.install_update || !installer_url) {
      void bridge.open_url(url);
      return;
    }
    setDownloading(true);
    try {
      await bridge.install_update(installer_url, checksums_url ?? null, url);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div role="status" className="border-b border-divider bg-accent-soft">
      <div className="mx-auto flex max-w-[1040px] flex-wrap items-center justify-between gap-3 px-4 py-1.5 text-caption text-accent-text sm:px-8">
        <span className="font-medium">{downloading ? t("banner.update_downloading") : t("banner.update")}</span>
        <div className="flex items-center gap-3">
          {installer_url && bridge.install_update && (
            <Button variant="link" disabled={downloading} onClick={() => void install()}>
              <DownloadSimpleIcon size={15} aria-hidden />
              {t("banner.update_install")}
            </Button>
          )}
          <Button variant="link" onClick={() => void bridge.open_url(url)}>
            {t("banner.update_get")}
            <ArrowSquareOutIcon size={16} aria-hidden />
          </Button>
        </div>
      </div>
    </div>
  );
}
