// Sizes, speeds and times the way the copy document writes them: "1.9 GB", "4.2 MB", "About 24 minutes left".

const UNITS = ["bytes", "KB", "MB", "GB", "TB"];

export function formatSize(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes)) return "";
  let value = Math.max(0, bytes);
  let unit = 0;
  while (value >= 1024 && unit < UNITS.length - 1) {
    value /= 1024;
    unit++;
  }
  if (unit === 0) return `${Math.round(value)} bytes`;
  // one decimal under 10 ("4.2 MB"), none above ("212 GB")
  const shown = value < 10 ? value.toFixed(1) : Math.round(value).toString();
  return `${shown} ${UNITS[unit]}`;
}

export function formatDuration(seconds: number): string {
  const minutes = Math.max(1, Math.round(seconds / 60));
  if (minutes < 60) return minutes === 1 ? "1 minute" : `${minutes} minutes`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const hourText = hours === 1 ? "1 hour" : `${hours} hours`;
  if (rest === 0) return hourText;
  return `${hourText} ${rest === 1 ? "1 minute" : `${rest} minutes`}`;
}

/** The drive a Windows path is on, for "There isn't enough space left on D:". */
export function driveOf(path: string): string {
  const match = /^([a-zA-Z]:)/.exec(path);
  return match ? match[1].toUpperCase() : path;
}

/** Whether the text looks like a Udemy course link (errors.md: not_a_course_link is checked as it's typed). */
export function isCourseLink(text: string): boolean {
  return /^(https?:\/\/)?([a-z0-9-]+\.)*udemy\.com\/course\/[^/?#\s]+/i.test(text.trim());
}

/** A caption language as people know it: Udemy's own label ("English [Auto]"), else the language's name. */
export function languageName(code: string, label: string): string {
  if (label && label !== code) return label;
  try {
    return new Intl.DisplayNames(["en"], { type: "language" }).of(code.replace("_", "-")) ?? code;
  } catch {
    return code;
  }
}
