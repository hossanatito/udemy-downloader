// The whole app against the mock bridge, as a person would use it: sign in, pick a course, download, finish.

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { createMockBridge } from "../bridge/mock";

const LINK = "https://www.udemy.com/course/watercolour-first-wash/";
const LONG = { timeout: 8000 };

function open(query = "") {
  history.replaceState(null, "", `/?mock&speed=1000${query}`);
  return render(<App />);
}

async function signIn() {
  fireEvent.click(await screen.findByRole("button", { name: "Check" }));
  await screen.findByText("Signed in as Maren Okafor");
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByRole("heading", { name: "Your courses", level: 1 });
}

async function loadCourse() {
  fireEvent.change(screen.getByLabelText("Course link"), { target: { value: LINK } });
  await screen.findByRole("heading", { name: "Watercolour from the First Wash", level: 2 }, LONG);
}

describe("the app", () => {
  it("goes from signing in to a finished download", async () => {
    open();
    expect(await screen.findByText("Choose your browser, then press Check.")).toBeTruthy();
    // Firefox is recommended and picked; browsers that aren't here can't be picked
    expect((screen.getByRole("radio", { name: /Firefox/ }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByRole("radio", { name: /Brave/ }) as HTMLInputElement).disabled).toBe(true);

    await signIn();
    expect(screen.getByText("No courses yet")).toBeTruthy();
    await loadCourse();
    expect(screen.getByText("6 chapters, 48 lectures")).toBeTruthy();
    expect(screen.getByText("2 lectures are protected and can't be saved. They'll be skipped.")).toBeTruthy();

    // only the first chapter
    fireEvent.click(screen.getByRole("button", { name: "Select none" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "1. Materials and setup" }));
    fireEvent.click(screen.getByRole("button", { name: "Download" }));

    await screen.findByText(/of 5 lectures$/);
    await screen.findByRole("heading", { name: "Done", level: 1 }, LONG);
    expect(screen.getByText("5 saved")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Retry failed" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Copy details" }));
    await screen.findByText("Copied");
  });

  it("says when nothing is selected, and lists what failed so it can be retried", async () => {
    open();
    await signIn();
    await loadCourse();
    fireEvent.click(screen.getByRole("button", { name: "Select none" }));
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    expect(screen.getByText("Choose at least one lecture.")).toBeTruthy();

    // chapter 2 has a lecture that fails once and one that is protected
    fireEvent.click(screen.getByRole("checkbox", { name: "2. Flat and graded washes" }));
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    await screen.findByRole("heading", { name: "Done", level: 1 }, LONG);
    expect(screen.getByText("7 saved")).toBeTruthy();
    expect(screen.getByText("1 protected")).toBeTruthy();
    expect(screen.getByText("1 failed")).toBeTruthy();
    const failed = screen.getByRole("heading", { name: "These didn't save" }).parentElement!;
    expect(within(failed).getByText("005 Fixing streaks")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Retry failed" }));
    await screen.findByRole("heading", { name: "Done", level: 1 }, LONG);
    await screen.findByText("1 saved", undefined, LONG);
    expect(screen.getByText("7 already there")).toBeTruthy();
    expect(screen.queryByText("These didn't save")).toBeNull();
  });

  it("asks before cancelling, and shows what was stopped", async () => {
    history.replaceState(null, "", "/?mock&speed=2");
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Check" }));
    fireEvent.click(await screen.findByRole("button", { name: "Continue" }, LONG));
    await loadCourse();
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    await screen.findByRole("heading", { name: "Downloading" });

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(await screen.findByRole("dialog", { name: "Cancel the download?" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Keep downloading" }));
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await screen.findByRole("button", { name: "Resume" });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel download" }));
    await screen.findByRole("heading", { name: "Download stopped" }, LONG);
    expect(
      screen.getByText("Everything that finished is saved. Download the course again to continue where it stopped."),
    ).toBeTruthy();
  });

  it("shows sign in errors with their own button", async () => {
    open("&scenario=chrome-locked");
    fireEvent.click(await screen.findByRole("radio", { name: /Google Chrome/ }));
    fireEvent.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText(/couldn't read your sign in from Google Chrome/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Use Firefox" }));
    await screen.findByText("Signed in as Maren Okafor");
    expect((screen.getByRole("radio", { name: /Firefox/ }) as HTMLInputElement).checked).toBe(true);
  });

  it("says when a link isn't a course, and when the course isn't yours", async () => {
    open("&scenario=not-enrolled");
    await signIn();
    fireEvent.change(screen.getByLabelText("Course link"), { target: { value: "https://www.udemy.com/" } });
    expect(await screen.findByText("That isn't a link to a Udemy course.", undefined, LONG)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Course link"), { target: { value: LINK } });
    expect(await screen.findByText("This course isn't in your Udemy account.", undefined, LONG)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("asks first when Python says the window is closing mid-download", async () => {
    open();
    await screen.findByRole("button", { name: "Check" });
    act(() => {
      window.__youdemall!.confirmClose();
    });
    const dialog = await screen.findByRole("dialog", { name: "Close while downloading?" });
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Keep downloading" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Keep downloading" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("opens Settings, About, Library, and Activity log from the sidebar", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Settings" }));
    fireEvent.click(await screen.findByRole("radio", { name: "Dark" }));
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    fireEvent.click(screen.getAllByRole("button", { name: /About/ })[0]);
    expect(await screen.findByText("aria2 1.37.0, GPL v2 or later licence")).toBeTruthy();
    expect(screen.getByText("YouDemall Offline isn't made by or connected with Udemy.")).toBeTruthy();
    // Escape steps back from About -> Settings
    fireEvent.keyDown(window, { key: "Escape" });
    await screen.findByRole("heading", { name: "Settings", level: 1 });

    // Switch to Library tab
    fireEvent.click(screen.getByRole("button", { name: "Library" }));
    await screen.findByRole("heading", { name: "Library", level: 1 });

    // Switch to Activity log tab and copy logs
    fireEvent.click(screen.getByRole("button", { name: "Activity log" }));
    await screen.findByRole("heading", { name: "Activity log", level: 1 });
    fireEvent.click(screen.getByRole("button", { name: "Copy logs" }));
    await screen.findByText("Copied");
  });

  it("starts on Courses dashboard when a remembered browser sign-in still passes", async () => {
    history.replaceState(null, "", "/?speed=1000");
    const mock = createMockBridge();
    await mock.save_settings({ browser: "firefox" });
    window.pywebview = { api: mock };
    try {
      render(<App />);
      await screen.findByRole("heading", { name: "Your courses", level: 1 }, LONG);
    } finally {
      delete window.pywebview;
    }
  });

  it("wires screen-reader descriptions for More options and folder controls", async () => {
    open();
    await signIn();
    await loadCourse();
    const changeBtn = screen.getByRole("button", { name: "Change" });
    expect(changeBtn.getAttribute("aria-describedby")).toBe("save-folder-label");

    fireEvent.click(screen.getByRole("button", { name: "More options" }));
    const h265 = screen.getByRole("checkbox", { name: /H\.265/ });
    expect(h265.getAttribute("aria-describedby")).toBe("h265-help");
    const parallel = screen.getByRole("combobox", { name: "Downloads at the same time" });
    expect(parallel.getAttribute("aria-describedby")).toBe("parallel-help");
  });

  it("shows the update banner when a newer release is available", async () => {
    history.replaceState(null, "", "/?scenario=update&speed=1000");
    const mock = createMockBridge();
    const opened: string[] = [];
    mock.open_url = async (url) => {
      opened.push(url);
    };
    window.pywebview = { api: mock };
    try {
      render(<App />);
      await screen.findByText("A new version is available.");
      fireEvent.click(screen.getByRole("button", { name: "Get it" }));
      expect(opened).toEqual(["https://github.com/hossanatito/udemy-downloader/releases/latest"]);
    } finally {
      delete window.pywebview;
    }
  });

  it("opens My courses browser, Command Palette (Ctrl+K), and Offline Learning Studio notes", async () => {
    open();
    await signIn();

    // Open "My courses" enrolled courses modal
    fireEvent.click(screen.getByRole("button", { name: "My courses" }));
    const enrolledDialog = await screen.findByRole("dialog", { name: "Your Udemy courses" }, LONG);
    await within(enrolledDialog).findByText("Watercolour from the First Wash", undefined, LONG);
    fireEvent.click(within(enrolledDialog).getByRole("checkbox", { name: "Watercolour from the First Wash" }));
    fireEvent.click(within(enrolledDialog).getByRole("button", { name: "Add selected" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Your Udemy courses" })).toBeNull(), LONG);

    // Open Command Palette via Ctrl+K and jump to Settings
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const palette = await screen.findByRole("dialog", { name: "Quick search" });
    fireEvent.change(within(palette).getByPlaceholderText("Jump to a course, tab, or action..."), {
      target: { value: "Settings" },
    });
    fireEvent.click(within(palette).getByRole("button", { name: /Settings/ }));
    await screen.findByRole("heading", { name: "Settings", level: 1 });
    expect(screen.getByLabelText("Speed limit")).toBeTruthy();
    expect(screen.getByLabelText("When queue finishes")).toBeTruthy();

    // Open Keyboard shortcuts modal via ?
    fireEvent.keyDown(window, { key: "?" });
    expect(await screen.findByRole("dialog", { name: "Keyboard shortcuts" })).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Keyboard shortcuts" })).toBeNull());
  });

  it("checks this computer on the first run, with a link for each missing item", async () => {
    open("&scenario=first-run-missing");
    expect(await screen.findByRole("heading", { name: "Before you start", level: 1 })).toBeTruthy();
    await screen.findByText(
      "Some things are missing. Install them from the links, then press Check again.",
      undefined,
      LONG,
    );
    expect(screen.getByRole("button", { name: "Get it: FFmpeg" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Website: aria2" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Website: Python" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await screen.findByText("Everything is ready.", undefined, LONG);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Sign in", level: 1 });
  });

  it("signs out from the dashboard and forgets the sign in", async () => {
    open();
    await signIn();
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    const dialog = await screen.findByRole("dialog", { name: "Sign out?" });
    // the safe choice is the default
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Stay signed in" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign out" }));
    await screen.findByRole("heading", { name: "Sign in", level: 1 }, LONG);
    expect(screen.queryByText("Maren Okafor")).toBeNull();
  });

  it("checks for updates from About", async () => {
    open("&scenario=update");
    await screen.findByRole("heading", { name: "Sign in", level: 1 });
    fireEvent.click(screen.getByRole("button", { name: /^About/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Check for updates" }));
    await screen.findByText("Version 2.0.0 is available.", undefined, LONG);
    expect(screen.getByRole("button", { name: "Install update" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Release notes/ })).toBeTruthy();
  });

  it("groups the library into progress sections", async () => {
    open("&scenario=library");
    fireEvent.click(await screen.findByRole("button", { name: /^Library/ }));
    const inProgress = await screen.findByRole("region", { name: /^In progress/ }, LONG);
    expect(within(inProgress).getAllByRole("article")).toHaveLength(2);
    expect(within(screen.getByRole("region", { name: /^Not started/ })).getAllByRole("article")).toHaveLength(1);
    expect(within(screen.getByRole("region", { name: /^Completed/ })).getAllByRole("article")).toHaveLength(1);
    // A single filter shows one plain grid, without section headings
    fireEvent.click(screen.getByRole("button", { name: "Not started", pressed: false }));
    await waitFor(() => expect(screen.queryByRole("region", { name: /^Not started/ })).toBeNull());
    expect(screen.getAllByRole("article")).toHaveLength(1);
  });

  it("shows the player's controls below the video", async () => {
    open("&step=done");
    await screen.findByRole("heading", { name: "Done", level: 1 }, LONG);
    fireEvent.click(screen.getByRole("button", { name: /^Library/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Watch" }));
    expect(await screen.findByRole("button", { name: "Play" }, LONG)).toBeTruthy();
    expect(screen.getByRole("slider", { name: "Position in the video" })).toBeTruthy();
    expect(screen.getByRole("slider", { name: "Volume" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Full screen" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Captions" }).getAttribute("aria-pressed")).toBe("true");
    expect(document.querySelector("video")?.hasAttribute("controls")).toBe(false);
  }, 20000);
});
