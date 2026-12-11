// The first-run screen, before Sign in: checks this computer has what the app needs (the bridge's
// check_prerequisites) and links to each missing item. Shown once; finishing it sets settings.onboarded.

import {
  ArrowSquareOutIcon,
  ArrowsClockwiseIcon,
  CheckCircleIcon,
  WarningCircleIcon,
  XCircleIcon,
} from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import type { Prerequisite } from "../bridge/types";
import { AppLogo } from "../components/AppLogo";
import { Button, Skeleton } from "../components/ui";
import { t } from "../copy";
import { useApp } from "../state/context";

type Check = { ready: boolean; items: Prerequisite[] };

export function Welcome() {
  const { bridge, dispatch } = useApp();
  const [result, setResult] = useState<Check | null>(null);
  const [checking, setChecking] = useState(true);
  const [leaving, setLeaving] = useState(false);
  const titleRef = useRef<HTMLHeadingElement>(null);

  async function run() {
    setChecking(true);
    try {
      const checked = bridge.check_prerequisites ? await bridge.check_prerequisites() : { ready: true, items: [] };
      setResult(checked);
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    titleRef.current?.focus({ preventScroll: true });
    void run();
  }, []);

  async function finish() {
    setLeaving(true);
    const saved = await bridge.save_settings({ onboarded: true });
    dispatch({ type: "settings", settings: saved.settings });
  }

  const ready = result?.ready ?? false;
  const summary = checking ? t("welcome.checking") : ready ? t("welcome.ready") : t("welcome.missing");

  return (
    <div className="flex h-full min-h-0 flex-col bg-bg p-2.5">
      <div className="workspace-canvas flex min-h-0 flex-1 overflow-hidden rounded-[14px]">
        <main
          aria-label={t("welcome.title")}
          className="scroll-region grid min-h-0 flex-1 grid-cols-1 overflow-y-auto md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]"
        >
          {/* Left: what this is, the summary, and the way forward */}
          <section className="flex flex-col justify-between gap-10 px-8 py-9 md:px-10 md:py-11">
            <div className="screen-enter flex flex-col gap-5">
              <AppLogo size={40} />
              <div className="flex flex-col gap-2.5">
                <h1
                  ref={titleRef}
                  tabIndex={-1}
                  className="text-[28px] leading-[1.15] font-semibold tracking-[-0.025em] text-text"
                >
                  {t("welcome.title")}
                </h1>
                <p className="max-w-[38ch] text-muted">{t("welcome.intro")}</p>
              </div>
            </div>

            <div className="flex flex-col gap-4">
              <p
                aria-live="polite"
                className={`flex items-start gap-2 text-caption font-medium ${
                  checking ? "text-muted" : ready ? "text-accent-text" : "text-warning"
                }`}
              >
                {!checking &&
                  (ready ? (
                    <CheckCircleIcon size={18} weight="fill" aria-hidden className="mt-px shrink-0" />
                  ) : (
                    <WarningCircleIcon size={18} weight="fill" aria-hidden className="mt-px shrink-0" />
                  ))}
                <span>{summary}</span>
              </p>
              <div className="flex flex-wrap items-center gap-2">
                {ready || checking ? (
                  <Button variant="primary" disabled={checking || leaving} onClick={() => void finish()}>
                    {t("welcome.continue")}
                  </Button>
                ) : (
                  <Button variant="primary" onClick={() => void run()}>
                    <ArrowsClockwiseIcon size={16} aria-hidden />
                    {t("welcome.recheck")}
                  </Button>
                )}
                {!checking &&
                  (ready ? (
                    <Button variant="ghost" onClick={() => void run()}>
                      <ArrowsClockwiseIcon size={16} aria-hidden />
                      {t("welcome.recheck")}
                    </Button>
                  ) : (
                    <Button variant="ghost" disabled={leaving} onClick={() => void finish()}>
                      {t("welcome.skip")}
                    </Button>
                  ))}
              </div>
            </div>
          </section>

          {/* Right: one row per prerequisite */}
          <section className="border-t border-divider bg-surface/40 px-6 py-8 md:border-t-0 md:border-l md:px-8 md:py-11">
            <ul className="flex flex-col" aria-busy={checking}>
              {checking || !result
                ? Array.from({ length: 7 }, (_, index) => (
                    <li key={index} className="flex items-center gap-3.5 py-3.5">
                      <Skeleton className="size-5 rounded-full" />
                      <div className="flex flex-1 flex-col gap-1.5">
                        <Skeleton className="h-4 w-36" />
                        <Skeleton className="h-3.5 w-52 max-w-full" />
                      </div>
                    </li>
                  ))
                : result.items.map((item) => <Row key={item.id} item={item} />)}
            </ul>
          </section>
        </main>
      </div>
    </div>
  );
}

function Row({ item }: { item: Prerequisite }) {
  const { bridge } = useApp();
  const Icon = item.ok ? CheckCircleIcon : item.required ? XCircleIcon : WarningCircleIcon;
  const tone = item.ok ? "text-accent-text" : item.required ? "text-danger" : "text-warning";
  return (
    <li className="flex items-center gap-3.5 py-3">
      <Icon size={20} weight="fill" aria-hidden className={`shrink-0 ${tone}`} />
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium text-text">{item.name}</span>
        <span className="truncate text-caption text-muted" title={item.detail}>
          {item.detail}
        </span>
      </div>
      {item.ok ? (
        <span className="sr-only">{t("welcome.found")}</span>
      ) : (
        <span className={`text-caption font-medium ${tone}`}>
          {item.required ? t("welcome.not_found") : t("welcome.low")}
        </span>
      )}
      {item.url &&
        (item.ok ? (
          <Button
            variant="ghost"
            className="h-9 px-2.5 text-caption"
            aria-label={`${t("welcome.website")}: ${item.name}`}
            onClick={() => void bridge.open_url(item.url!)}
          >
            {t("welcome.website")}
            <ArrowSquareOutIcon size={14} aria-hidden />
          </Button>
        ) : (
          <Button
            variant="secondary"
            className="h-9 px-3"
            aria-label={`${t("welcome.get")}: ${item.name}`}
            onClick={() => void bridge.open_url(item.url!)}
          >
            {t("welcome.get")}
            <ArrowSquareOutIcon size={14} aria-hidden />
          </Button>
        ))}
    </li>
  );
}
