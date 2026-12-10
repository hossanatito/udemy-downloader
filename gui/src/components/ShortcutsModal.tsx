import { KeyboardIcon, XIcon } from "@phosphor-icons/react";
import { useEffect } from "react";
import { t } from "../copy";
import { useApp } from "../state/context";

const GROUPS = [
  {
    title: "Navigation",
    items: [
      { keys: ["Ctrl", "K"], label: "Open quick search & command palette" },
      { keys: ["?"], label: "Open keyboard shortcuts" },
      { keys: ["Esc"], label: "Close modal or return from About" },
    ],
  },
  {
    title: "Offline Player",
    items: [
      { keys: ["Space"], label: "Play or pause video" },
      { keys: ["←", "→"], label: "Seek backward or forward 5 seconds" },
      { keys: ["J", "L"], label: "Seek backward or forward 10 seconds" },
      { keys: ["B"], label: "Pause and add a timestamped study note" },
      { keys: ["F"], label: "Toggle fullscreen" },
      { keys: ["N"], label: "Jump to next lecture" },
    ],
  },
];

export function ShortcutsModal() {
  const { state, dispatch } = useApp();

  useEffect(() => {
    if (!state.shortcutsOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        dispatch({ type: "shortcuts", open: false });
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [state.shortcutsOpen, dispatch]);

  if (!state.shortcutsOpen) return null;

  const close = () => dispatch({ type: "shortcuts", open: false });

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("shortcuts.title")}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-[2px]"
    >
      <div className="card-elevated flex w-full max-w-[520px] flex-col overflow-hidden shadow-xl">
        <header className="flex items-center justify-between gap-3 border-b border-divider px-6 py-4">
          <h2 className="flex items-center gap-2 text-[17px] font-semibold text-text">
            <KeyboardIcon size={20} className="text-accent-text" aria-hidden />
            {t("shortcuts.title")}
          </h2>
          <button
            type="button"
            onClick={close}
            aria-label="Close"
            className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-control text-muted hover:text-text"
          >
            <XIcon size={17} aria-hidden />
          </button>
        </header>

        <div className="flex flex-col gap-5 p-6">
          {GROUPS.map((group) => (
            <section key={group.title} className="flex flex-col gap-2">
              <h3 className="text-[12px] font-semibold uppercase tracking-wider text-muted">{group.title}</h3>
              <ul className="divide-y divide-divider rounded-panel border border-divider bg-surface/60">
                {group.items.map((item) => (
                  <li key={item.label} className="flex items-center justify-between gap-4 px-3.5 py-2.5 text-[13.5px]">
                    <span className="text-text">{item.label}</span>
                    <span className="flex shrink-0 items-center gap-1">
                      {item.keys.map((k) => (
                        <kbd
                          key={k}
                          className="rounded border border-divider bg-bg px-2 py-0.5 font-mono text-[11.5px] font-medium text-text shadow-2xs"
                        >
                          {k}
                        </kbd>
                      ))}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
