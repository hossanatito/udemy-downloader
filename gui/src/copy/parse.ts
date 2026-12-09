// Reads the copy document (docs/gui/copy.md) and the error catalogue (docs/gui/errors.md) into lookups. Used by
// the Vite plugin at build time, so the app's text always comes from those two documents.

export type ErrorText = { what: string; next: string; button: string };
export type Copy = {
  text: Record<string, string>;
  errors: Record<string, ErrorText>;
  reasons: Record<string, string>;
};

function tableRows(markdown: string): string[][] {
  return markdown
    .split("\n")
    .filter((line) => line.startsWith("|") && !/^\|\s*-/.test(line))
    .map((line) =>
      line
        .trim()
        .replace(/^\||\|$/g, "")
        .split("|")
        .map((cell) => cell.trim()),
    )
    .filter((cells) => !["Key", "Id", "Case", "Exception", "Theme"].includes(cells[0]));
}

export function parseCopy(copyMd: string, errorsMd: string): Copy {
  const text: Record<string, string> = {};
  for (const [key, value] of tableRows(copyMd)) {
    if (/^[a-z_]+\.[a-z0-9_]+$/.test(key)) text[key] = value;
  }
  const errors: Record<string, ErrorText> = {};
  const reasons: Record<string, string> = {};
  for (const cells of tableRows(errorsMd)) {
    if (cells.length === 6) {
      const [id, , what, next, button] = cells;
      errors[id] = { what, next, button };
    } else if (cells.length === 3 && !cells[0].startsWith("`") && !cells[1].includes("`")) {
      reasons[cells[0]] = cells[1];
    }
  }
  return { text, errors, reasons };
}

export function fill(template: string, params: Record<string, string | number> = {}): string {
  return template.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));
}
