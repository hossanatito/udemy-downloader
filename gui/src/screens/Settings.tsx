import {
  ArchiveIcon,
  ArrowSquareOutIcon,
  ArrowsClockwiseIcon,
  DownloadSimpleIcon,
  ArrowCircleUpIcon,
  WarningCircleIcon,
  CheckCircleIcon as CheckCircle2,
  FileTextIcon as FileText,
  FolderIcon,
  FolderPlusIcon,
  TrashIcon,
} from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type {
  About as AboutData,
  BridgeError,
  H265Encoder,
  H265Preset,
  PostAction,
  Quality,
  Settings as SettingsData,
  SpeedLimit,
  Theme,
  UpdateInfo,
} from "../bridge/types";
import { AppLogo } from "../components/AppLogo";
import { Button, Checkbox, ErrorMessage, Field, Screen, Select, Title } from "../components/ui";
import { t } from "../copy";
import { useApp } from "../state/context";

const THEMES: Theme[] = ["system", "light", "dark"];
const QUALITIES: Quality[] = ["best", "1080", "720", "480"];
const PARALLEL = Array.from({ length: 10 }, (_, i) => String(i + 1));
const SPEED_LIMITS: { value: SpeedLimit; label?: string }[] = [
  { value: "unlimited" },
  { value: "1M", label: "1 MB/s" },
  { value: "2M", label: "2 MB/s" },
  { value: "5M", label: "5 MB/s" },
  { value: "10M", label: "10 MB/s" },
  { value: "20M", label: "20 MB/s" },
];
const ENCODERS: { value: H265Encoder; key: string }[] = [
  { value: "auto", key: "settings.encoder_auto" },
  { value: "libx265", key: "settings.encoder_cpu" },
  { value: "nvenc", key: "settings.encoder_nvenc" },
  { value: "qsv", key: "settings.encoder_qsv" },
  { value: "amf", key: "settings.encoder_amf" },
];
const PRESETS: H265Preset[] = ["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"];

export function Settings() {
  const { bridge, state, dispatch } = useApp();
  const settings = state.settings;
  const browsers = state.app?.browsers ?? [];
  const [browser, setBrowser] = useState(settings?.browser ?? browsers.find((b) => b.installed)?.id ?? "firefox");
  const [cookiesFile, setCookiesFile] = useState(settings?.cookies_file ?? "");
  const [portal, setPortal] = useState(settings?.portal ?? "www");
  const [checking, setChecking] = useState(false);
  const [authError, setAuthError] = useState<BridgeError | null>(null);
  const [authSuccess, setAuthSuccess] = useState<string | null>(null);
  const [backupSaved, setBackupSaved] = useState(false);

  if (!settings) return null;

  async function save(changes: Partial<SettingsData>) {
    const saved = await bridge.save_settings(changes);
    dispatch({ type: "settings", settings: saved.settings });
  }

  async function changeFolder() {
    const chosen = await bridge.choose_folder();
    if (chosen) await save({ folder: chosen.folder });
  }

  async function addExtraFolder() {
    if (!bridge.add_library_folder) return;
    const result = await bridge.add_library_folder();
    if (!result) return;
    dispatch({ type: "settings", settings: result.settings });
    dispatch({ type: "library", library: result.library });
  }

  async function removeExtraFolder(folder: string) {
    if (!bridge.remove_library_folder) return;
    const result = await bridge.remove_library_folder(folder);
    dispatch({ type: "settings", settings: result.settings });
    dispatch({ type: "library", library: result.library });
  }

  async function exportBackup() {
    if (!bridge.export_backup) return;
    const result = await bridge.export_backup();
    if (result.ok) {
      setBackupSaved(true);
      setTimeout(() => setBackupSaved(false), 2500);
    }
  }

  async function pickCookiesFile() {
    const chosen = await bridge.choose_cookies_file();
    if (chosen) {
      setCookiesFile(chosen);
      setBrowser("file");
      setAuthError(null);
      setAuthSuccess(null);
    }
  }

  async function testSignIn() {
    setChecking(true);
    setAuthError(null);
    setAuthSuccess(null);
    const result = await bridge.check_sign_in(browser, browser === "file" ? cookiesFile || null : null, portal);
    setChecking(false);
    if (result.ok) {
      dispatch({ type: "signed_in", name: result.name });
      setAuthSuccess(result.name);
      const refreshed = await bridge.get_state();
      dispatch({ type: "settings", settings: refreshed.settings });
    } else {
      setAuthError(result.error);
    }
  }

  async function reset() {
    const saved = await bridge.reset_settings();
    dispatch({ type: "settings", settings: saved.settings });
  }

  const extraFolders = settings.extra_library_folders ?? [];

  return (
    <main aria-label={t("settings.title")} className="scroll-region flex-1 overflow-y-auto px-6 py-7 sm:px-9">
      <div className="screen-enter mx-auto flex w-full max-w-[920px] flex-col gap-8">
        <header className="flex flex-col gap-1 border-b border-divider pb-5">
          <Title>{t("settings.title")}</Title>
          <p className="text-caption text-muted">{t("settings.subtitle")}</p>
        </header>

        {/* 1. Sign in */}
        <SettingsSection title={t("settings.section_signin")} description={t("settings.section_signin_desc")}>
          <div className="flex flex-col gap-4">
            {state.signedInAs && (
              <div className="flex items-center gap-2 rounded-control bg-accent-soft px-3.5 py-2.5 text-caption font-medium text-accent-text">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{t("sign_in.signed_in_as", { name: state.signedInAs })}</span>
              </div>
            )}

            <Field label={t("sign_in.browser_label")}>
              <Select
                label={t("sign_in.browser_label")}
                value={browser}
                onChange={(value) => {
                  setBrowser(value);
                  setAuthError(null);
                  setAuthSuccess(null);
                }}
                options={[
                  ...browsers.map((b) => ({
                    value: b.id,
                    label: `${b.name}${b.recommended ? ` (${t("sign_in.recommended")})` : ""}${!b.installed ? ` - ${t("sign_in.not_found")}` : ""}`,
                  })),
                  { value: "file", label: t("sign_in.cookies_file_label") },
                ]}
              />
            </Field>

            {browser === "file" && (
              <Field label={t("sign_in.cookies_file_label")} help={t("sign_in.cookies_file_help")}>
                <div className="flex items-center gap-2">
                  <div className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-control border border-divider bg-surface px-3 text-caption">
                    <FileText className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
                    <span className="truncate text-text">{cookiesFile || "cookies.txt"}</span>
                  </div>
                  <Button onClick={() => void pickCookiesFile()}>{t("sign_in.cookies_file_choose")}</Button>
                </div>
              </Field>
            )}

            <Field label={t("sign_in.portal_label")} help={t("sign_in.portal_help")}>
              <input
                type="text"
                aria-label={t("sign_in.portal_label")}
                value={portal}
                onChange={(e) => setPortal(e.target.value)}
                onBlur={() => void save({ portal: portal || "www" })}
                placeholder="www"
                spellCheck={false}
                className="h-10 w-full rounded-control border border-divider bg-surface px-3 font-mono text-caption text-text focus:border-accent"
              />
            </Field>

            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" onClick={() => void testSignIn()} disabled={checking}>
                {checking ? t("sign_in.checking") : t("settings.test_signin")}
              </Button>
              {authSuccess && (
                <span className="text-caption font-medium text-accent-text">
                  {t("sign_in.signed_in_as", { name: authSuccess })}
                </span>
              )}
            </div>
            {authError && <ErrorMessage error={authError} onAction={() => void testSignIn()} />}
          </div>
        </SettingsSection>

        {/* 2. Saving */}
        <SettingsSection title={t("settings.section_saving")} description={t("settings.section_saving_desc")}>
          <div className="flex flex-col gap-5">
            <Field label={t("settings.folder")}>
              <div className="flex items-center gap-2">
                <div className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-control border border-divider bg-surface px-3 text-caption">
                  <FolderIcon size={17} aria-hidden className="shrink-0 text-muted" />
                  <span className="truncate" title={settings.folder}>
                    {settings.folder}
                  </span>
                </div>
                <Button onClick={() => void changeFolder()}>{t("course.folder_change")}</Button>
              </div>
            </Field>

            <div className="card-panel flex flex-col gap-3 p-4">
              <Checkbox
                checked={settings.save_videos}
                onChange={(on) => void save({ save_videos: on })}
                label={t("course.save_videos")}
              />
              <Checkbox
                checked={settings.save_captions}
                onChange={(on) => void save({ save_captions: on })}
                label={t("course.save_captions")}
              />
              <Checkbox
                checked={settings.save_files}
                onChange={(on) => void save({ save_files: on })}
                label={t("course.save_files")}
              />
              <Checkbox
                checked={settings.save_quizzes}
                onChange={(on) => void save({ save_quizzes: on })}
                label={t("course.save_quizzes")}
              />
            </div>

            <div className="flex flex-col gap-3">
              <div>
                <Checkbox
                  checked={settings.keep_vtt}
                  onChange={(on) => void save({ keep_vtt: on })}
                  label={t("settings.keep_vtt")}
                />
                <p className="mt-0.5 pl-8 text-caption text-muted">{t("settings.keep_vtt_help")}</p>
              </div>
              <Checkbox
                checked={settings.numbering}
                onChange={(on) => void save({ numbering: on })}
                label={t("course.numbering")}
              />
              <div>
                <Checkbox
                  checked={settings.id_as_course_name}
                  onChange={(on) => void save({ id_as_course_name: on })}
                  label={t("settings.id_folder")}
                />
                <p className="mt-0.5 pl-8 text-caption text-muted">{t("settings.id_folder_help")}</p>
              </div>
            </div>
          </div>
        </SettingsSection>

        {/* 3. Video & Speed */}
        <SettingsSection title={t("settings.section_video")} description={t("settings.section_video_desc")}>
          <div className="flex flex-col gap-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label={t("settings.quality")}>
                <Select
                  label={t("settings.quality")}
                  value={settings.quality}
                  onChange={(value) => void save({ quality: value as Quality })}
                  options={QUALITIES.map((quality) => ({ value: quality, label: t(`course.quality_${quality}`) }))}
                />
              </Field>
              <Field label={t("settings.speed_limit")}>
                <Select
                  label={t("settings.speed_limit")}
                  value={settings.speed_limit ?? "unlimited"}
                  onChange={(value) => void save({ speed_limit: value as SpeedLimit })}
                  options={SPEED_LIMITS.map((opt) => ({
                    value: opt.value,
                    label: opt.label ?? t("settings.speed_unlimited"),
                  }))}
                />
              </Field>
              <Field label={t("settings.parallel_lectures")} help={t("settings.parallel_lectures_help")}>
                <Select
                  label={t("settings.parallel_lectures")}
                  value={String(settings.parallel_lectures ?? 2)}
                  onChange={(value) => void save({ parallel_lectures: Number(value) })}
                  options={["1", "2", "3", "4"].map((value) => ({ value, label: value }))}
                />
              </Field>
              <Field label={t("course.parallel_label")} help={t("course.parallel_help")}>
                <Select
                  label={t("course.parallel_label")}
                  value={String(settings.parallel)}
                  onChange={(value) => void save({ parallel: Number(value) })}
                  options={PARALLEL.map((value) => ({ value, label: value }))}
                />
              </Field>
              <Field label={t("settings.post_action")}>
                <Select
                  label={t("settings.post_action")}
                  value={settings.post_download_action ?? "notify"}
                  onChange={(value) => void save({ post_download_action: value as PostAction })}
                  options={[
                    { value: "notify", label: t("settings.post_notify") },
                    { value: "none", label: t("settings.post_none") },
                    { value: "sleep", label: t("settings.post_sleep") },
                    { value: "shutdown", label: t("settings.post_shutdown") },
                  ]}
                />
              </Field>
            </div>

            <div className="card-panel flex flex-col gap-4 p-4">
              <div>
                <Checkbox checked={settings.h265} onChange={(on) => void save({ h265: on })} label={t("course.h265")} />
                <p className="mt-0.5 pl-8 text-caption text-muted">{t("course.h265_help")}</p>
              </div>

              {settings.h265 && (
                <div className="grid grid-cols-1 gap-4 border-t border-divider pt-4 sm:grid-cols-2">
                  <Field label={t("settings.encoder_label")}>
                    <Select
                      label={t("settings.encoder_label")}
                      value={settings.h265_encoder ?? "auto"}
                      onChange={(value) => void save({ h265_encoder: value as H265Encoder })}
                      options={ENCODERS.map((enc) => ({ value: enc.value, label: t(enc.key) }))}
                    />
                  </Field>
                  <Field label={t("settings.preset_label")}>
                    <Select
                      label={t("settings.preset_label")}
                      value={settings.h265_preset ?? "medium"}
                      onChange={(value) => void save({ h265_preset: value as H265Preset })}
                      options={PRESETS.map((preset) => ({ value: preset, label: preset }))}
                    />
                  </Field>
                  <div className="sm:col-span-2">
                    <Field
                      label={`${t("settings.crf_label")}: ${settings.h265_crf ?? 28}`}
                      help={t("settings.crf_help")}
                    >
                      <input
                        type="range"
                        min={18}
                        max={35}
                        step={1}
                        value={settings.h265_crf ?? 28}
                        onChange={(e) => void save({ h265_crf: Number(e.target.value) })}
                        className="w-full accent-[var(--accent)]"
                      />
                    </Field>
                  </div>
                </div>
              )}
            </div>
          </div>
        </SettingsSection>

        {/* 4. Library & Backup */}
        <SettingsSection title={t("settings.section_library")} description={t("settings.section_library_desc")}>
          <div className="flex flex-col gap-4">
            {extraFolders.length > 0 && (
              <ul className="card-panel divide-y divide-divider">
                {extraFolders.map((folder) => (
                  <li key={folder} className="flex items-center justify-between gap-2 px-3.5 py-2.5 text-caption">
                    <span className="flex min-w-0 items-center gap-2">
                      <FolderIcon size={16} aria-hidden className="shrink-0 text-muted" />
                      <span className="truncate" title={folder}>
                        {folder}
                      </span>
                    </span>
                    <button
                      type="button"
                      onClick={() => void removeExtraFolder(folder)}
                      aria-label={t("dash.remove")}
                      className="flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-control text-muted hover:text-danger"
                    >
                      <TrashIcon size={15} aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <div className="flex flex-wrap items-center gap-3">
              {bridge.add_library_folder && (
                <Button variant="secondary" icon={FolderPlusIcon} onClick={() => void addExtraFolder()}>
                  {t("settings.add_folder")}
                </Button>
              )}
              {bridge.export_backup && (
                <Button variant="secondary" icon={ArchiveIcon} onClick={() => void exportBackup()}>
                  {t("settings.export_backup")}
                </Button>
              )}
              {backupSaved && (
                <span role="status" className="text-caption font-medium text-accent-text">
                  {t("settings.backup_done")}
                </span>
              )}
            </div>
          </div>
        </SettingsSection>

        {/* 5. Appearance & Reset */}
        <SettingsSection title={t("settings.section_appearance")} description={t("settings.section_appearance_desc")}>
          <div className="flex flex-col gap-5">
            <fieldset className="flex flex-col gap-2">
              <legend className="text-caption font-medium text-text">{t("settings.theme")}</legend>
              <div className="flex flex-wrap gap-2">
                {THEMES.map((theme) => (
                  <label
                    key={theme}
                    className={`flex h-10 cursor-pointer items-center gap-2 rounded-control border px-3.5 text-caption font-medium transition-colors duration-[var(--duration)] ${
                      settings.theme === theme
                        ? "border-accent bg-accent-soft text-accent-text"
                        : "border-divider bg-surface text-text hover:border-line-hover"
                    }`}
                  >
                    <input
                      type="radio"
                      name="theme"
                      value={theme}
                      checked={settings.theme === theme}
                      onChange={() => void save({ theme })}
                      className="sr-only"
                    />
                    {t(`settings.theme_${theme}`)}
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="flex flex-wrap items-center gap-3 border-t border-divider pt-4">
              <Button variant="secondary" onClick={() => void reset()}>
                {t("settings.reset")}
              </Button>
              <Button variant="link" onClick={() => dispatch({ type: "tab", tab: "about" })}>
                {t("nav.about")}
              </Button>
            </div>
          </div>
        </SettingsSection>
      </div>
    </main>
  );
}

function SettingsSection({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="grid grid-cols-1 gap-4 border-b border-divider pb-8 last:border-b-0 md:grid-cols-[240px_minmax(0,1fr)] md:gap-8">
      <div className="flex flex-col gap-1">
        <h2 className="text-[15px] font-semibold text-text">{title}</h2>
        <p className="text-[13.5px] leading-relaxed text-muted">{description}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

export function About() {
  const { bridge, dispatch, state } = useApp();
  const [about, setAbout] = useState<AboutData | null>(null);
  const [check, setCheck] = useState<
    { status: "idle" | "checking" | "current" | "failed" } | { status: "available"; update: UpdateInfo }
  >({ status: "idle" });
  const [installing, setInstalling] = useState(false);

  useEffect(() => {
    let current = true;
    void bridge.about().then((data) => current && setAbout(data));
    return () => {
      current = false;
    };
  }, [bridge]);

  async function checkForUpdates() {
    setCheck({ status: "checking" });
    if (bridge.check_update_now) {
      const result = await bridge.check_update_now();
      if (!result.ok) setCheck({ status: "failed" });
      else if (result.update) {
        setCheck({ status: "available", update: result.update });
        dispatch({ type: "update", update: result.update });
      } else setCheck({ status: "current" });
      return;
    }
    // an older bridge without check_update_now: a failed check reads as "no update"
    const update = (await bridge.check_update?.()) ?? null;
    setCheck(update ? { status: "available", update } : { status: "current" });
  }

  async function install(update: UpdateInfo) {
    if (!bridge.install_update || !update.installer_url) {
      void bridge.open_url(update.url);
      return;
    }
    setInstalling(true);
    try {
      await bridge.install_update(update.installer_url, update.checksums_url ?? null, update.url);
    } finally {
      setInstalling(false);
    }
  }

  const version = about?.version ?? state.app?.version ?? "";
  const statusText =
    check.status === "checking"
      ? t("about.checking")
      : check.status === "current"
        ? t("about.up_to_date")
        : check.status === "failed"
          ? t("about.check_failed")
          : check.status === "available"
            ? installing
              ? t("banner.update_downloading")
              : t("about.update_available", { version: check.update.version })
            : "";

  return (
    <Screen
      label={t("about.title")}
      footer={<Button onClick={() => dispatch({ type: "tab", tab: "settings" })}>{t("nav.back")}</Button>}
    >
      <div className="flex max-w-[640px] flex-col gap-8">
        <Title>{t("about.title")}</Title>

        <section className="flex items-center gap-4">
          <AppLogo size={48} />
          <div className="flex min-w-0 flex-col gap-0.5">
            <p className="text-heading font-semibold tracking-[-0.01em]">{t("app.name")}</p>
            {version && (
              <p className="font-mono text-caption text-muted tabular-nums">{t("about.version", { version })}</p>
            )}
          </div>
        </section>

        <section aria-label={t("about.check_updates")} className="card-panel flex flex-col gap-3 p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p
              aria-live="polite"
              className={`flex min-w-0 items-center gap-2 text-caption ${
                check.status === "failed"
                  ? "text-danger"
                  : check.status === "current" || check.status === "available"
                    ? "text-accent-text"
                    : "text-muted"
              }`}
            >
              {check.status === "current" && <CheckCircle2 size={18} weight="fill" aria-hidden />}
              {check.status === "failed" && <WarningCircleIcon size={18} weight="fill" aria-hidden />}
              {check.status === "available" && <ArrowCircleUpIcon size={18} weight="fill" aria-hidden />}
              <span>{statusText || t("about.version", { version })}</span>
            </p>
            <div className="flex flex-wrap items-center gap-2">
              {check.status === "available" && (
                <>
                  <Button variant="ghost" onClick={() => void bridge.open_url(check.update.url)}>
                    {t("about.update_notes")}
                    <ArrowSquareOutIcon size={15} aria-hidden />
                  </Button>
                  <Button
                    variant="primary"
                    icon={DownloadSimpleIcon}
                    disabled={installing}
                    onClick={() => void install(check.update)}
                  >
                    {t("banner.update_install")}
                  </Button>
                </>
              )}
              {check.status !== "available" && (
                <Button
                  variant="secondary"
                  disabled={check.status === "checking"}
                  onClick={() => void checkForUpdates()}
                >
                  <ArrowsClockwiseIcon
                    size={16}
                    aria-hidden
                    className={check.status === "checking" ? "motion-safe:animate-spin" : ""}
                  />
                  {t("about.check_updates")}
                </Button>
              )}
            </div>
          </div>
        </section>

        {about && about.tools.length > 0 && (
          <section className="flex flex-col gap-3">
            <h2 className="font-medium text-heading">{t("about.tools_label")}</h2>
            <ul className="card-panel divide-y divide-divider">
              {about.tools.map((tool) => (
                <li key={tool.name} className="flex flex-col gap-1 px-4 py-3">
                  <p className="min-w-0">
                    {t("about.tool_row", { name: tool.name, version: tool.version, licence: tool.licence })}
                  </p>
                  <div className="flex flex-wrap gap-3 text-caption">
                    {tool.source && (
                      <button
                        type="button"
                        onClick={() => void bridge.open_url(tool.source)}
                        className="cursor-pointer rounded-control font-medium text-accent-text hover:underline"
                      >
                        {t("about.tool_source")}
                      </button>
                    )}
                    {tool.licence_files.map((file) => (
                      <button
                        key={file}
                        type="button"
                        onClick={() => void bridge.open_licence(file)}
                        className="cursor-pointer rounded-control font-medium text-accent-text hover:underline"
                      >
                        {t("about.tool_licence")}
                      </button>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="flex flex-col gap-4">
          <div>
            <Button onClick={() => void bridge.open_log_folder()}>{t("about.logs")}</Button>
          </div>
          <p className="text-caption text-muted">{t("app.disclaimer")}</p>
        </div>
      </div>
    </Screen>
  );
}
