import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { copy, errorText, reasonText, t } from "../copy";
import { fill } from "../copy/parse";

const src = resolve(import.meta.dirname, "..");

function sourceFiles(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    if (statSync(path).isDirectory()) return name === "test" ? [] : sourceFiles(path);
    return /\.tsx?$/.test(name) ? [path] : [];
  });
}

describe("copy", () => {
  it("reads both documents", () => {
    expect(copy.text["app.name"]).toBe("YouDemall Offline");
    expect(Object.keys(copy.errors)).toContain("signed_out");
    expect(Object.keys(copy.reasons)).toContain("download_failed");
  });

  it("fills in placeholders", () => {
    expect(fill("{done} of {total} lectures", { done: 3, total: 9 })).toBe("3 of 9 lectures");
    expect(t("course.summary", { chapters: 6, lectures: 48 })).toBe("6 chapters, 48 lectures");
  });

  it("gives an error's three parts, and unexpected for an id it doesn't know", () => {
    expect(errorText({ id: "signed_out", params: { browser: "Firefox" }, details: "" })).toEqual({
      what: "You're not signed in to Udemy in Firefox.",
      next: "Open Firefox, sign in to Udemy, then press Check again.",
      button: "Check again",
    });
    expect(errorText({ id: "no_such_error", params: {}, details: "" }).what).toBe("Something went wrong.");
    expect(reasonText({ id: "file_failed", params: { file: "notes.pdf" } })).toBe(
      "The video saved, but notes.pdf didn't. Press Retry failed to try again.",
    );
  });

  it("has every key the screens use", () => {
    const used = new Set<string>();
    for (const file of sourceFiles(src)) {
      const text = readFileSync(file, "utf8");
      for (const match of text.matchAll(/\bt\(\s*"([a-z_]+\.[a-z0-9_]+)"/g)) used.add(match[1]);
      for (const match of text.matchAll(/key: "([a-z_]+\.[a-z0-9_]+)"/g)) used.add(match[1]);
    }
    // keys built from a value
    for (const quality of ["best", "1080", "720", "480"]) used.add(`course.quality_${quality}`);
    for (const theme of ["system", "light", "dark"]) used.add(`settings.theme_${theme}`);
    const missing = [...used].filter((key) => !(key in copy.text));
    expect(used.size).toBeGreaterThan(80);
    expect(missing).toEqual([]);
  });

  it("uses every key of the copy document", () => {
    const wireframeOnly = new Set(["course.link_help", "course.empty", "done.another", "settings.close"]);
    const text = sourceFiles(src)
      .map((file) => readFileSync(file, "utf8"))
      .join("\n");
    const unused = Object.keys(copy.text).filter(
      (key) =>
        !wireframeOnly.has(key) && !text.includes(`"${key}"`) && !/^(course\.quality|settings\.theme)_/.test(key),
    );
    expect(unused).toEqual([]);
  });
});
