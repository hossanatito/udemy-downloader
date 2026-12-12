import { useEffect, useMemo, useReducer, useState } from "react";
import type { Dispatch } from "react";
import { connect } from "./bridge";
import type { Bridge, Theme } from "./bridge/types";
import { AppLogo } from "./components/AppLogo";
import { CommandPalette } from "./components/CommandPalette";
import { ShortcutsModal } from "./components/ShortcutsModal";
import { Sidebar } from "./components/Sidebar";
import { OfflineBanner, UpdateBanner } from "./components/TopBar";
import { Dialog, Skeleton } from "./components/ui";
import { t } from "./copy";
import { ActivityLog } from "./screens/ActivityLog";
import { Course, optionsFor } from "./screens/Course";
import { Done } from "./screens/Done";
import { Download } from "./screens/Download";
import { Library } from "./screens/Library";
import { Player } from "./screens/Player";
import { About, Settings } from "./screens/Settings";
import { SignIn } from "./screens/SignIn";
import { Welcome } from "./screens/Welcome";
import { Context } from "./state/context";
import { initialState, reduce, type Action } from "./state/store";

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
 * ?step=course|download|done opens the app further in, for reviewing a screen with the mock bridge.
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
  if (started.ok) {
    dispatch({
      type: "started",
      lectures: started.lectures,
      folder: started.folder,
      at: Date.now(),
      courseId: started.course_id ?? loaded.course.id ?? null,
      courseTitle: loaded.course.title,
    });
  }
}

export function App() {
  const [bridge, setBridge] = useState<Bridge | null>(null);
  const [state, dispatch] = useReducer(reduce, initialState);
  useTheme(state.settings?.theme);

  useEffect(() => {
    let activeBridge: Bridge | null = null;
    let current = true;
    // Python sends events in batches of up to ten a second
    window.__youdemall = {
      receive: (events) => {
        dispatch({ type: "events", events });
        if (events.some((event) => event.type === "run_finished") && activeBridge?.get_library) {
          void activeBridge.get_library().then((items) => {
            if (current) dispatch({ type: "library", library: items });
          });
        }
      },
      confirmClose: () => dispatch({ type: "close_asked", asked: true }),
    };
    void connect().then(async (connected) => {
      activeBridge = connected;
      const app = await connected.get_state();
      if (!current) return;
      setBridge(connected);
      dispatch({ type: "loaded", app });
      void connected.get_library?.().then((items) => {
        if (current) dispatch({ type: "library", library: items });
      });
      void connected.get_logs?.().then((entries) => {
        if (current && entries.length) dispatch({ type: "logs", logs: entries });
      });
      void connected.check_update?.().then((update) => {
        if (current && update) dispatch({ type: "update", update });
      });
      const step = new URLSearchParams(location.search).get("step");
      if (step) {
        await jumpTo(step, connected, dispatch);
      } else if (app.settings.browser) {
        // Returning users land directly on the Courses dashboard if their remembered sign-in still passes.
        const signedIn = await connected.check_sign_in(
          app.settings.browser,
          app.settings.cookies_file,
          app.settings.portal,
        );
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

  // Global Ctrl+K / Cmd+K opens the Command Palette; ? opens Keyboard shortcuts.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        dispatch({ type: "palette", open: !state.paletteOpen });
        return;
      }
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (
        event.key === "?" &&
        !event.ctrlKey &&
        !event.metaKey &&
        tag !== "INPUT" &&
        tag !== "TEXTAREA" &&
        tag !== "SELECT"
      ) {
        event.preventDefault();
        dispatch({ type: "shortcuts", open: !state.shortcutsOpen });
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [state.paletteOpen, state.shortcutsOpen]);

  // Escape closes About -> Settings when no modal dialog is open.
  useEffect(() => {
    if (state.tab !== "about") return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
      event.preventDefault();
      dispatch({ type: "tab", tab: "settings" });
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [state.tab]);

  const context = useMemo(() => (bridge ? { bridge, state, dispatch } : null), [bridge, state]);

  if (!context) return <Starting />;

  // First run: check this computer before Sign in. Someone already signed in never sees it.
  const firstRun =
    state.settings != null &&
    !state.settings.onboarded &&
    !state.settings.browser &&
    !state.signedInAs &&
    state.tab === "courses" &&
    state.step === "sign_in";
  if (firstRun) {
    return (
      <Context.Provider value={context}>
        <Welcome />
      </Context.Provider>
    );
  }

  const activePlayerCourse =
    state.tab === "library" && state.playerCourseId
      ? (state.library.find((c) => c.id === state.playerCourseId) ?? null)
      : null;

  const screen =
    state.tab === "settings" ? (
      <Settings />
    ) : state.tab === "about" ? (
      <About />
    ) : state.tab === "activity" ? (
      <ActivityLog />
    ) : state.tab === "library" ? (
      activePlayerCourse ? (
        <Player course={activePlayerCourse} />
      ) : (
        <Library />
      )
    ) : state.step === "sign_in" ? (
      <SignIn />
    ) : state.step === "download" ? (
      <Download />
    ) : state.step === "done" ? (
      <Done />
    ) : (
      <Course />
    );

  return (
    <Context.Provider value={context}>
      <div className="flex h-full min-w-0 bg-bg">
        <Sidebar />
        <div className="flex min-h-0 min-w-0 flex-1 flex-col p-2.5 pl-0">
          <div className="workspace-canvas flex min-h-0 flex-1 flex-col overflow-hidden rounded-[14px]">
            <OfflineBanner />
            <UpdateBanner />
            <div
              key={`${state.tab}-${state.tab === "courses" ? state.step : (state.playerCourseId ?? "")}`}
              className="flex min-h-0 flex-1 flex-col"
            >
              {screen}
            </div>
          </div>
        </div>
        <CommandPalette />
        <ShortcutsModal />
        <PostActionDialog
          action={state.pendingPostAction}
          onConfirm={(action) => {
            dispatch({ type: "post_action", action: null });
            void context.bridge.run_post_action?.(action);
          }}
          onCancel={() => dispatch({ type: "post_action", action: null })}
        />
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

function PostActionDialog({
  action,
  onConfirm,
  onCancel,
}: {
  action: "sleep" | "shutdown" | null;
  onConfirm: (action: "sleep" | "shutdown") => void;
  onCancel: () => void;
}) {
  const [seconds, setSeconds] = useState(60);

  useEffect(() => {
    if (!action) {
      setSeconds(60);
      return;
    }
    if (seconds <= 0) {
      onConfirm(action);
      return;
    }
    const timer = setTimeout(() => setSeconds((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [action, seconds, onConfirm]);

  if (!action) return null;
  return (
    <Dialog
      open
      title={t("dialog.power_title")}
      body={t(action === "sleep" ? "dialog.power_sleep" : "dialog.power_shutdown", { seconds })}
      confirm={action === "sleep" ? t("settings.post_sleep") : t("settings.post_shutdown")}
      keep={t("download.cancel")}
      onConfirm={() => onConfirm(action)}
      onKeep={onCancel}
    />
  );
}

/** What shows while the bridge connects: the window's frame, so the app never opens blank. */
function Starting() {
  return (
    <div className="flex h-full bg-bg" aria-busy="true">
      <aside className="flex w-[224px] shrink-0 flex-col gap-5 px-3 py-4">
        <div className="flex items-center gap-2.5 px-2.5 pt-1 font-semibold tracking-[-0.015em]">
          <AppLogo size={26} />
          <span>{t("app.name")}</span>
        </div>
        <div className="flex flex-col gap-2 px-2">
          <Skeleton className="h-9 w-full rounded-control" />
          <Skeleton className="h-9 w-full rounded-control" />
          <Skeleton className="h-9 w-full rounded-control" />
        </div>
      </aside>
      <div className="flex flex-1 flex-col p-2.5 pl-0">
        <div className="workspace-canvas flex flex-1 flex-col gap-4 rounded-[14px] px-8 py-8">
          <Skeleton className="h-7 w-44 max-w-full" />
          <Skeleton className="h-5 w-80 max-w-full" />
          <Skeleton className="mt-2 h-11 w-full max-w-[760px] rounded-control" />
          <div className="mt-2 grid grid-cols-4 gap-3 max-w-[760px]">
            <Skeleton className="h-20 rounded-panel" />
            <Skeleton className="h-20 rounded-panel" />
            <Skeleton className="h-20 rounded-panel" />
            <Skeleton className="h-20 rounded-panel" />
          </div>
        </div>
      </div>
    </div>
  );
}
