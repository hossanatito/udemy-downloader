import { ArrowSquareOutIcon, CheckIcon, GearSixIcon, WifiSlashIcon } from "@phosphor-icons/react";
import { t } from "../copy";
import { useApp } from "../state/context";
import { STEPS, type Step } from "../state/store";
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
    <header className="border-b border-divider">
      <div className="flex min-h-16 flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-2 md:grid md:grid-cols-[1fr_auto_1fr] md:gap-6 md:px-6 md:py-0">
        <span className="font-semibold">{t("app.name")}</span>
        <nav aria-label={t("steps.label")} className="order-3 w-full md:order-none md:w-auto">
          <ol className="flex flex-wrap items-center gap-x-4 gap-y-1 md:gap-6">
            {STEPS.map((step, index) => {
              const done = index < current;
              const isCurrent = index === current && !inSettings;
              const open = done && canGoBackTo(step, state.step, Boolean(state.course));
              const content = (
                <>
                  <span
                    className={`grid size-7 place-items-center rounded-full text-caption font-medium ${
                      done
                        ? "bg-accent text-on-accent"
                        : index === current
                          ? "border-2 border-accent text-text"
                          : "border border-strong text-muted"
                    }`}
                  >
                    {done ? <CheckIcon size={16} weight="bold" aria-hidden /> : index + 1}
                  </span>
                  <span className={index === current ? "font-medium text-text" : "text-muted"}>{t(NAMES[step])}</span>
                </>
              );
              return (
                <li key={step} aria-current={isCurrent ? "step" : undefined}>
                  {open ? (
                    <button
                      type="button"
                      className="flex h-10 items-center gap-2 rounded-control px-1 hover:underline"
                      onClick={() => dispatch({ type: "step", step })}
                    >
                      {content}
                    </button>
                  ) : (
                    <span className="flex h-10 items-center gap-2 px-1">{content}</span>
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
            className={`grid size-10 place-items-center rounded-control hover:bg-surface ${inSettings ? "bg-surface" : ""}`}
          >
            <GearSixIcon size={22} aria-hidden />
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
    <div role="status" className="flex items-center gap-3 bg-warning-soft px-6 py-3 font-medium text-warning">
      <WifiSlashIcon size={22} aria-hidden className="shrink-0" />
      {t("banner.offline")}
    </div>
  );
}

export function UpdateBanner() {
  const { bridge, state } = useApp();
  if (!state.update) return null;
  const { url } = state.update;
  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-between gap-3 border-b border-divider bg-accent-soft px-6 py-2 text-accent-text"
    >
      <span className="font-medium">{t("banner.update")}</span>
      <Button variant="link" onClick={() => void bridge.open_url(url)}>
        {t("banner.update_get")}
        <ArrowSquareOutIcon size={16} aria-hidden />
      </Button>
    </div>
  );
}
