import { useEffect, useMemo, useReducer, useState } from "react";
import { connect } from "./bridge";
import type { Bridge, Theme } from "./bridge/types";
import { AppLogo } from "./components/AppLogo";
import { OfflineBanner, TopBar, UpdateBanner } from "./components/TopBar";
import { Dialog, Skeleton } from "./components/ui";
import { t } from "./copy";
import { Course, optionsFor } from "./screens/Course";
import { Done } from "./screens/Done";
import { Download } from "./screens/Download";
import { SignIn } from "./screens/SignIn";
import { About, Settings } from "./screens/Settings";
import { Context } from "./state/context";
import { initialState, reduce, type Action } from "./state/store";
import type { Dispatch } from "react";

/** Follow the theme setting; "system" follows Windows and changes with it. */
function useTheme(theme: Theme | undefined) {
  useEffect(() => {
    const query = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || ((theme ?? "system") === "system" && query.matches);
      document.documentElement.dataset.theme = dark ? "dark" : "light";
    };
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, [theme]);
}

/**
 * ?step=course|download|done opens the app further in, for reviewing a screen with the mock bridge. It goes through
 * the same calls a person would make, so what shows is what they would see.
 */
async function jumpTo(step: string, bridge: Bridge, dispatch: Dispatch<Action>) {
  if (!["course", "download", "done"].includes(step)) return;
  const signedIn = await bridge.check_sign_in("firefox");
  if (!signedIn.ok) return;
  dispatch({ type: "signed_in", name: signedIn.name });
  dispatch({ type: "step", step: "course" });
  if (step === "course") return;
  const loaded = await bridge.load_course("https://www.udemy.com/course/watercolour-first-wash/");
  if (!loaded.ok) return;
  dispatch({ type: "course", course: loaded.course });
  const { settings } = await bridge.get_state();
  const started = await bridge.start_download(optionsFor(loaded.course, settings));
  if (started.ok) dispatch({ type: "started", lectures: started.lectures, folder: started.folder, at: Date.now() });
}

export function App() {
  const [bridge, setBridge] = useState<Bridge | null>(null);
  const [state, dispatch] = useReducer(reduce, initialState);
  useTheme(state.settings?.theme);

  useEffect(() => {
    // Python sends events in batches of up to ten a second
    window.__youdemall = {
      receive: (events) => dispatch({ type: "events", events }),
      confirmClose: () => dispatch({ type: "close_asked", asked: true }),
    };
    let current = true;
    void connect().then(async (connected) => {
      const app = await connected.get_state();
      if (!current) return;
      setBridge(connected);
      dispatch({ type: "loaded", app });
      void connected.check_update?.().then((update) => {
        if (current && update) dispatch({ type: "update", update });
      });
      const step = new URLSearchParams(location.search).get("step");
      if (step) {
        await jumpTo(step, connected, dispatch);
      } else if (app.settings.browser) {
        // Returning users start on the Course step if their remembered sign-in still passes.
        const signedIn = await connected.check_sign_in(app.settings.browser, app.settings.cookies_file);
        if (current && signedIn.ok) {
          dispatch({ type: "signed_in", name: signedIn.name });
          dispatch({ type: "step", step: "course" });
        }
      }
    });
    return () => {
      current = false;
    };
  }, []);

  // Escape closes About -> Settings -> active step when no modal dialog is open.
  useEffect(() => {
    if (state.view === "steps") return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
      event.preventDefault();
      dispatch({ type: "view", view: state.view === "about" ? "settings" : "steps" });
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [state.view]);

  const context = useMemo(() => (bridge ? { bridge, state, dispatch } : null), [bridge, state]);

  if (!context) return <Starting />;

  const screen =
    state.view === "settings" ? (
      <Settings />
    ) : state.view === "about" ? (
      <About />
    ) : state.step === "sign_in" ? (
      <SignIn />
    ) : state.step === "course" ? (
      <Course />
    ) : state.step === "download" ? (
      <Download />
    ) : (
      <Done />
    );

  return (
    <Context.Provider value={context}>
      <div className="flex h-full min-w-0 flex-col">
        <TopBar />
        <OfflineBanner />
        <UpdateBanner />
        {/* keyed so each step starts fresh and its title takes focus */}
        <div key={`${state.view}-${state.step}`} className="flex min-h-0 flex-1 flex-col">
          {screen}
        </div>
        <Dialog
          open={state.closeAsked}
          title={t("dialog.close_title")}
          body={t("dialog.close_body")}
          confirm={t("dialog.close_confirm")}
          keep={t("dialog.close_keep")}
          onConfirm={() => {
            dispatch({ type: "close_asked", asked: false });
            void context.bridge.cancel().then(() => context.bridge.close_window?.());
          }}
          onKeep={() => dispatch({ type: "close_asked", asked: false })}
        />
      </div>
    </Context.Provider>
  );
}

/** What shows while the bridge connects: the window's frame, so the app never opens blank. */
function Starting() {
  return (
    <div className="flex h-full flex-col" aria-busy="true">
      <header className="border-b border-divider">
        <div className="mx-auto flex min-h-16 max-w-[1040px] items-center gap-2.5 px-4 font-semibold tracking-[-0.015em] sm:px-8">
          <AppLogo size={26} />
          <span>{t("app.name")}</span>
        </div>
      </header>
      <div className="mx-auto flex w-full max-w-[1040px] flex-col gap-4 px-4 py-8 sm:px-8">
        <Skeleton className="h-7 w-40 max-w-full" />
        <Skeleton className="h-5 w-96 max-w-full" />
        <Skeleton className="mt-4 h-48 w-[640px] max-w-full rounded-panel" />
      </div>
    </div>
  );
}
