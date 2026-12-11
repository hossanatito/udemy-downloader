import { CaretDownIcon, CheckCircleIcon, CircleNotchIcon, FileTextIcon } from "@phosphor-icons/react";
import { useState } from "react";
import type { BridgeError } from "../bridge/types";
import { Button, ErrorMessage, Screen, Title } from "../components/ui";
import { errorText, t } from "../copy";
import { useApp } from "../state/context";

/** The browser to start with: the last one that worked, else Firefox if it's here, else the first one found. */
export function firstChoice(
  saved: string | null,
  browsers: { id: string; installed: boolean; recommended: boolean }[],
) {
  if (saved === "file" || browsers.some((browser) => browser.id === saved && browser.installed)) return saved!;
  return (
    browsers.find((browser) => browser.recommended && browser.installed)?.id ??
    browsers.find((browser) => browser.installed)?.id ??
    browsers[0]?.id ??
    "firefox"
  );
}

export function SignIn() {
  const { bridge, state, dispatch } = useApp();
  const browsers = state.app?.browsers ?? [];
  const [choice, setChoice] = useState(() => firstChoice(state.settings?.browser ?? null, browsers));
  const [cookiesFile, setCookiesFile] = useState<string | null>(state.settings?.cookies_file ?? null);
  const [portal, setPortal] = useState<string>(state.settings?.portal ?? "www");
  const [otherOpen, setOtherOpen] = useState(choice === "file" || (state.settings?.portal ?? "www") !== "www");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<BridgeError | null>(null);
  const [name, setName] = useState<string | null>(state.signedInAs);

  function choose(id: string) {
    setChoice(id);
    setError(null);
    setName(null);
  }

  async function check(browser = choice, file = cookiesFile) {
    setChecking(true);
    setError(null);
    setName(null);
    try {
      const result = await bridge.check_sign_in(browser, browser === "file" ? file : null, portal);
      if (result.ok) {
        setName(result.name);
        dispatch({ type: "signed_in", name: result.name });
      } else setError(result.error);
    } finally {
      setChecking(false);
    }
  }

  async function chooseFile() {
    const file = await bridge.choose_cookies_file();
    if (!file) return;
    setCookiesFile(file);
    choose("file");
    setOtherOpen(true);
  }

  // the error's own button replaces Check, as in the wireframe: one main action at a time
  function errorAction() {
    if (!error) return;
    if (error.id === "browser_unreadable") {
      choose("firefox");
      void check("firefox");
    } else if (error.id === "cookies_file_unreadable") void chooseFile();
    else void check();
  }
  const errorButton = error ? errorText(error).button : "";
  const firefoxHere = browsers.some((browser) => browser.id === "firefox" && browser.installed);
  const showErrorButton = errorButton && !(error?.id === "browser_unreadable" && !firefoxHere);

  return (
    <Screen
      label={t("sign_in.title")}
      footer={
        <>
          <p className="flex-1 text-caption text-muted">{!name && !error && !checking ? t("sign_in.empty") : ""}</p>
          {showErrorButton ? (
            <Button variant="primary" onClick={errorAction} disabled={checking}>
              {errorButton}
            </Button>
          ) : (
            <Button variant={name ? "secondary" : "primary"} onClick={() => void check()} disabled={checking}>
              {t("sign_in.check")}
            </Button>
          )}
          {name && (
            <Button variant="primary" onClick={() => dispatch({ type: "step", step: "course" })}>
              {t("sign_in.continue")}
            </Button>
          )}
        </>
      }
    >
      <div className="flex flex-col gap-1.5">
        <Title>{t("sign_in.title")}</Title>
        <p className="max-w-[60ch] text-muted">{t("sign_in.intro")}</p>
      </div>
      {/* the list on the left, what happened and the other options beside it, so a result is never below the fold */}
      <div className="mt-6 grid grid-cols-1 items-start gap-8 md:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] md:gap-10">
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2.5 font-medium text-heading">{t("sign_in.browser_label")}</legend>
          <div className="card-elevated flex flex-col divide-y divide-divider overflow-hidden">
            {browsers.map((browser) => {
              const selected = choice === browser.id;
              return (
                <label
                  key={browser.id}
                  className={`flex min-h-12 items-center gap-3 px-4 transition-colors duration-150 ease-token ${
                    browser.installed
                      ? selected
                        ? "cursor-pointer bg-accent-soft/55"
                        : "cursor-pointer hover:bg-surface"
                      : "text-disabled"
                  }`}
                >
                  <input
                    type="radio"
                    name="browser"
                    value={browser.id}
                    checked={selected}
                    disabled={!browser.installed || checking}
                    onChange={() => choose(browser.id)}
                    className="size-5 shrink-0 cursor-pointer appearance-none rounded-full border-[1.5px] border-strong bg-bg transition duration-150 ease-token checked:border-[6px] checked:border-accent disabled:cursor-default"
                  />
                  <span className={`flex-1 ${selected ? "font-medium text-text" : ""}`}>{browser.name}</span>
                  {browser.recommended && browser.installed && (
                    <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-caption font-medium text-accent-text">
                      {t("sign_in.recommended")}
                    </span>
                  )}
                  {!browser.installed && <span className="text-caption text-muted">{t("sign_in.not_found")}</span>}
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="flex flex-col gap-5 md:pt-9">
          <div aria-live="polite" className="empty:hidden">
            {checking && (
              <p className="card-panel flex items-center gap-2.5 p-4 text-muted">
                <CircleNotchIcon size={20} aria-hidden className="shrink-0 motion-safe:animate-spin text-accent-text" />
                {t("sign_in.checking")}
              </p>
            )}
            {name && (
              <p className="flex items-center gap-2.5 rounded-panel border border-accent/25 bg-accent-soft p-4 font-medium text-accent-text">
                <CheckCircleIcon size={22} weight="fill" aria-hidden className="shrink-0" />
                {t("sign_in.signed_in_as", { name })}
              </p>
            )}
          </div>
          {error && <ErrorMessage error={error} />}

          <div className="flex flex-col gap-3">
            <Button
              variant="link"
              className="self-start"
              aria-expanded={otherOpen}
              aria-controls="other-options"
              onClick={() => setOtherOpen(!otherOpen)}
            >
              {t("sign_in.other_ways")}
              <CaretDownIcon
                size={16}
                aria-hidden
                className={`transition-transform duration-200 ease-token ${otherOpen ? "rotate-180" : ""}`}
              />
            </Button>
            {otherOpen && (
              <div id="other-options" className="card-panel flex flex-col gap-4 p-4">
                <div className="flex flex-col gap-2">
                  <label className="flex cursor-pointer items-center gap-3 font-medium">
                    <input
                      type="radio"
                      name="browser"
                      value="file"
                      checked={choice === "file"}
                      disabled={!cookiesFile || checking}
                      onChange={() => choose("file")}
                      className="size-5 shrink-0 cursor-pointer appearance-none rounded-full border-[1.5px] border-strong bg-bg checked:border-[6px] checked:border-accent disabled:cursor-default disabled:opacity-50"
                    />
                    {t("sign_in.cookies_file_label")}
                  </label>
                  <p className="pl-8 text-caption text-muted">{t("sign_in.cookies_file_help")}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-3 pl-8">
                    {cookiesFile && (
                      <span className="selectable flex min-w-0 items-center gap-2 truncate font-mono text-caption text-text">
                        <FileTextIcon size={18} aria-hidden className="shrink-0 text-muted" />
                        <span className="truncate">{cookiesFile}</span>
                      </span>
                    )}
                    <Button onClick={() => void chooseFile()} disabled={checking}>
                      {t("sign_in.cookies_file_choose")}
                    </Button>
                  </div>
                </div>

                <div className="flex flex-col gap-1.5 border-t border-divider pt-3">
                  <label htmlFor="signin-portal" className="text-caption font-medium text-text">
                    {t("sign_in.portal_label")}
                  </label>
                  <input
                    id="signin-portal"
                    type="text"
                    value={portal}
                    disabled={checking}
                    onChange={(e) => setPortal(e.target.value)}
                    placeholder="www"
                    spellCheck={false}
                    className="h-9 w-full rounded-control border border-divider bg-bg px-3 font-mono text-caption text-text focus:border-accent"
                  />
                  <p className="text-[12px] text-muted">{t("sign_in.portal_help")}</p>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </Screen>
  );
}
