import { ArrowSquareOutIcon, FolderIcon, MonitorIcon, MoonIcon, SunIcon, type Icon } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type { About as AboutData, Quality, Settings as SettingsData, Theme } from "../bridge/types";
import { AppLogo } from "../components/AppLogo";
import { Button, Field, Screen, Select, Skeleton, Title } from "../components/ui";
import { t } from "../copy";
import { useApp } from "../state/context";

const THEMES: { value: Theme; icon: Icon }[] = [
  { value: "system", icon: MonitorIcon },
  { value: "light", icon: SunIcon },
  { value: "dark", icon: MoonIcon },
];
const QUALITIES: Quality[] = ["best", "1080", "720", "480"];

/** Settings save as they change, so the only way out is Back. */
export function Settings() {
  const { bridge, state, dispatch } = useApp();
  const settings = state.settings;
  if (!settings) return null;

  async function save(changes: Partial<SettingsData>) {
    const result = await bridge.save_settings(changes);
    dispatch({ type: "settings", settings: result.settings });
  }

  async function changeFolder() {
    const chosen = await bridge.choose_folder();
    if (chosen) await save({ folder: chosen.folder });
  }

  return (
    <Screen
      label={t("settings.title")}
      footer={
        <>
          <Button onClick={() => dispatch({ type: "view", view: "steps" })}>{t("settings.close")}</Button>
          <span className="flex-1" />
          <Button variant="link" onClick={() => dispatch({ type: "view", view: "about" })}>
            {t("nav.about")}
          </Button>
        </>
      }
    >
      <div className="flex max-w-[600px] flex-col gap-7">
        <Title>{t("settings.title")}</Title>

        <div className="card-panel flex flex-col gap-6 p-5">
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 font-medium text-heading">{t("settings.theme")}</legend>
            <div className="inline-flex w-fit gap-1 rounded-control border border-divider bg-bg p-1">
              {THEMES.map(({ value: theme, icon: ThemeIcon }) => (
                <label
                  key={theme}
                  className={`flex h-9 cursor-pointer items-center gap-2 rounded-[6px] px-3.5 text-caption transition duration-150 ease-token has-[:focus-visible]:shadow-[var(--focus-ring)] ${
                    settings.theme === theme
                      ? "bg-surface font-medium text-text shadow-[0_1px_2px_rgb(9_9_11/0.1)]"
                      : "text-muted hover:text-text"
                  }`}
                >
                  <input
                    type="radio"
                    name="theme"
                    value={theme}
                    className="sr-only"
                    checked={settings.theme === theme}
                    onChange={() => void save({ theme })}
                  />
                  <ThemeIcon size={16} aria-hidden />
                  {t(`settings.theme_${theme}`)}
                </label>
              ))}
            </div>
          </fieldset>

          <Field id="default-folder-label" label={t("settings.folder")}>
            <div className="flex gap-2.5">
              <span className="selectable flex h-10 min-w-0 flex-1 items-center gap-2 rounded-control border border-strong bg-bg px-3">
                <FolderIcon size={18} aria-hidden className="shrink-0 text-muted" />
                <span className="truncate text-caption" title={settings.folder}>
                  {settings.folder}
                </span>
              </span>
              <Button aria-describedby="default-folder-label" onClick={() => void changeFolder()}>
                {t("course.folder_change")}
              </Button>
            </div>
          </Field>

          <Field label={t("settings.quality")}>
            <Select
              label={t("settings.quality")}
              value={settings.quality}
              onChange={(quality) => void save({ quality })}
              options={QUALITIES.map((quality) => ({ value: quality, label: t(`course.quality_${quality}`) }))}
            />
          </Field>
        </div>

        <div>
          <Button
            onClick={() =>
              void bridge.reset_settings().then((result) => dispatch({ type: "settings", settings: result.settings }))
            }
          >
            {t("settings.reset")}
          </Button>
        </div>
      </div>
    </Screen>
  );
}

export function About() {
  const { bridge, dispatch } = useApp();
  const [about, setAbout] = useState<AboutData | null>(null);

  useEffect(() => {
    void bridge.about().then(setAbout);
  }, [bridge]);

  return (
    <Screen
      label={t("about.title")}
      footer={<Button onClick={() => dispatch({ type: "view", view: "settings" })}>{t("nav.back")}</Button>}
    >
      <div className="flex max-w-[680px] flex-col gap-7">
        <Title>{t("about.title")}</Title>

        <div className="card-elevated flex items-start gap-4 p-5">
          <AppLogo size={48} />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <p className="font-semibold tracking-[-0.015em] text-heading">{t("app.name")}</p>
              {about ? (
                <span className="rounded-full bg-accent-soft px-2.5 py-0.5 font-mono text-caption font-medium text-accent-text">
                  {t("about.version", { version: about.version })}
                </span>
              ) : (
                <Skeleton className="h-5 w-24" />
              )}
            </div>
            <p className="text-caption text-muted">{t("app.disclaimer")}</p>
          </div>
        </div>

        <section aria-labelledby="tools-label" className="flex flex-col gap-2">
          <h2 id="tools-label" className="font-semibold text-heading">
            {t("about.tools_label")}
          </h2>
          <ul className="card-elevated flex flex-col divide-y divide-divider overflow-hidden">
            {about
              ? about.tools.map((tool) => (
                  <li key={tool.name} className="flex flex-col gap-1 px-4 py-3">
                    <span>
                      {t("about.tool_row", { name: tool.name, version: tool.version, licence: tool.licence })}
                    </span>
                    <span className="flex flex-wrap gap-x-6">
                      <Button variant="link" onClick={() => void bridge.open_url(tool.source)}>
                        {t("about.tool_source")}
                        <ArrowSquareOutIcon size={16} aria-hidden />
                      </Button>
                      {tool.licence_files.map((file) => (
                        <Button key={file} variant="link" onClick={() => void bridge.open_licence(file)}>
                          {tool.licence_files.length > 1
                            ? `${t("about.tool_licence")} (${file})`
                            : t("about.tool_licence")}
                        </Button>
                      ))}
                    </span>
                  </li>
                ))
              : [0, 1, 2].map((index) => (
                  <li key={index} className="px-4 py-4">
                    <Skeleton className="h-5 w-2/3" />
                  </li>
                ))}
          </ul>
        </section>

        <div>
          <Button onClick={() => void bridge.open_log_folder()}>{t("about.logs")}</Button>
        </div>
      </div>
    </Screen>
  );
}
