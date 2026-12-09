import { driveOf, formatDuration, formatSize, isCourseLink, languageName } from "../format";

describe("format", () => {
  it("writes sizes the way the copy does", () => {
    expect(formatSize(512)).toBe("512 bytes");
    expect(formatSize(4.2 * 1024 * 1024)).toBe("4.2 MB");
    expect(formatSize(212.4 * 1024 ** 3)).toBe("212 GB");
    expect(formatSize(null)).toBe("");
  });

  it("writes times in minutes and hours", () => {
    expect(formatDuration(20)).toBe("1 minute");
    expect(formatDuration(24 * 60)).toBe("24 minutes");
    expect(formatDuration(3600)).toBe("1 hour");
    expect(formatDuration(2 * 3600 + 5 * 60)).toBe("2 hours 5 minutes");
  });

  it("knows a course link", () => {
    expect(isCourseLink("https://www.udemy.com/course/watercolour-first-wash/")).toBe(true);
    expect(isCourseLink("udemy.com/course/python-basics/learn/lecture/123")).toBe(true);
    expect(isCourseLink("https://mycompany.udemy.com/course/onboarding/")).toBe(true);
    expect(isCourseLink("https://www.udemy.com/")).toBe(false);
    expect(isCourseLink("https://example.com/course/x")).toBe(false);
  });

  it("finds the drive of a path", () => {
    expect(driveOf("d:\\Kurse\\x")).toBe("D:");
  });

  it("names caption languages", () => {
    expect(languageName("en", "English [Auto]")).toBe("English [Auto]");
    expect(languageName("de", "de")).toBe("German");
    expect(languageName("pt_BR", "pt_BR")).toBe("Brazilian Portuguese");
  });
});
