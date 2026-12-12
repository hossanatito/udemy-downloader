// The few building blocks every step uses. Shapes and colours come from docs/gui/tokens.md: controls are 40px high
// with an 8px radius, panels have a 12px radius, bars and badges are round.

import { CaretDownIcon, CheckIcon, WarningCircleIcon, type Icon } from "@phosphor-icons/react";
import { useEffect, useId, useRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { BridgeError } from "../bridge/types";
import { errorText } from "../copy";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "link";
  icon?: Icon;
};

export function Button({ variant = "secondary", icon: IconShown, className = "", children, ...props }: ButtonProps) {
  const look = {
    primary:
      "h-10 px-4 rounded-control bg-accent text-on-accent shadow-[inset_0_1px_0_rgb(255_255_255/0.12)] hover:brightness-[1.06] active:scale-[0.98]",
    secondary:
      "h-10 px-4 rounded-control border border-line bg-panel text-text hover:border-line-hover hover:bg-surface active:scale-[0.98]",
    ghost: "h-10 px-3 rounded-control text-muted hover:bg-surface hover:text-text active:scale-[0.98]",
    link: "min-h-10 px-1.5 -mx-1.5 rounded-control text-accent-text underline-offset-4 hover:underline",
  }[variant];
  return (
    <button
      type="button"
      className={`inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap font-medium transition duration-150 ease-token disabled:pointer-events-none disabled:opacity-50 ${look} ${className}`}
      {...props}
    >
      {IconShown && <IconShown size={16} aria-hidden />}
      {children}
    </button>
  );
}

export function Checkbox({
  checked,
  onChange,
  label,
  disabled,
  indeterminate,
  describedBy,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: ReactNode;
  disabled?: boolean;
  indeterminate?: boolean;
  describedBy?: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = Boolean(indeterminate);
  }, [indeterminate]);
  return (
    <label
      className={`flex min-h-10 min-w-0 flex-1 cursor-pointer items-center gap-3 ${disabled ? "cursor-default text-disabled" : ""}`}
    >
      <span className="relative grid size-5 shrink-0 place-items-center">
        <input
          ref={ref}
          type="checkbox"
          aria-describedby={describedBy}
          className="peer size-5 cursor-pointer appearance-none rounded-[6px] border-[1.5px] border-strong bg-bg transition duration-150 ease-token hover:border-accent checked:border-accent checked:bg-accent"
          checked={checked}
          disabled={disabled}
          onChange={(event) => onChange(event.target.checked)}
        />
        <CheckIcon
          size={13}
          weight="bold"
          aria-hidden
          className="pointer-events-none absolute text-on-accent opacity-0 transition-opacity duration-150 peer-checked:opacity-100"
        />
      </span>
      <span className="min-w-0">{label}</span>
    </label>
  );
}

export function Select<T extends string>({
  value,
  onChange,
  options,
  label,
  describedBy,
  className = "",
}: {
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  label: string;
  describedBy?: string;
  className?: string;
}) {
  return (
    <span className={`relative inline-flex ${className}`}>
      <select
        aria-label={label}
        aria-describedby={describedBy}
        className="h-10 w-full cursor-pointer appearance-none rounded-control border border-line bg-panel pr-10 pl-3 text-text transition-colors duration-150 ease-token hover:border-line-hover"
        value={value}
        onChange={(event) => onChange(event.target.value as T)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <CaretDownIcon
        size={16}
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-muted"
      />
    </span>
  );
}

/** A group of form controls with its label above, as the copy rules ask. */
export function Field({
  label,
  help,
  helpId,
  children,
  id,
}: {
  label: string;
  help?: string;
  helpId?: string;
  children: ReactNode;
  id?: string;
}) {
  return (
    <div className="flex flex-col gap-2">
      <span id={id} className="font-medium text-heading">
        {label}
      </span>
      {help && (
        <p id={helpId} className="-mt-1 text-caption text-muted">
          {help}
        </p>
      )}
      {children}
    </div>
  );
}

export function ProgressBar({ value, label, thin }: { value: number | null; label: string; thin?: boolean }) {
  const percent = value == null ? 0 : Math.min(100, Math.max(0, value));
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value == null ? undefined : Math.round(percent)}
      className={`w-full overflow-hidden rounded-full bg-track ${thin ? "h-1.5" : "h-2"}`}
    >
      <div
        className="h-full rounded-full bg-accent transition-[width] duration-200 ease-token"
        style={{ width: `${percent}%` }}
      />
    </div>
  );
}

/** An error that stops a step: what happened, what to do next, and its button (docs/gui/errors.md). */
export function ErrorMessage({ error, onAction }: { error: BridgeError; onAction?: () => void }) {
  const text = errorText(error);
  return (
    <div role="alert" className="flex gap-3 rounded-panel border border-danger/15 bg-danger-soft p-4 text-text">
      <WarningCircleIcon size={22} weight="fill" aria-hidden className="mt-px shrink-0 text-danger" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="font-semibold text-danger">{text.what}</p>
        <p className="text-caption">{text.next}</p>
        {text.button && onAction && (
          <div className="mt-2">
            <Button onClick={onAction}>{text.button}</Button>
          </div>
        )}
      </div>
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`rounded-control bg-track motion-safe:animate-pulse ${className}`} />;
}

/** A modal dialog on the native <dialog>, which keeps focus inside and closes on Escape. */
export function Dialog({
  open,
  title,
  body,
  confirm,
  keep,
  onConfirm,
  onKeep,
}: {
  open: boolean;
  title: string;
  body: string;
  confirm: string;
  keep: string;
  onConfirm: () => void;
  onKeep: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const keepRef = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const titleId = useId();
  const bodyId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      if (dialog.showModal) dialog.showModal();
      else dialog.setAttribute("open", "");
      // Always place focus on the safe choice when the dialog opens (even on subsequent opens).
      keepRef.current?.focus();
    } else if (!open && dialog.open) {
      if (dialog.close) dialog.close();
      else dialog.removeAttribute("open");
      opener.current?.focus();
      opener.current = null;
    }
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={bodyId}
      onCancel={(event) => {
        event.preventDefault();
        onKeep();
      }}
      className="m-auto w-[440px] max-w-[calc(100vw-48px)] rounded-panel border border-divider bg-panel p-6 text-text shadow-[0_24px_64px_-16px_rgb(9_9_11/0.35)]"
    >
      <h2 id={titleId} className="font-semibold tracking-[-0.01em] text-heading">
        {title}
      </h2>
      <p id={bodyId} className="mt-2 text-muted">
        {body}
      </p>
      <div className="mt-6 flex flex-wrap justify-end gap-3">
        <Button onClick={onConfirm}>{confirm}</Button>
        {/* the safe choice is the default: it gets focus when the dialog opens */}
        <button
          ref={keepRef}
          type="button"
          autoFocus
          onClick={onKeep}
          className="inline-flex h-10 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-control bg-accent px-4 whitespace-nowrap font-medium text-on-accent shadow-[inset_0_1px_0_rgb(255_255_255/0.12)] transition duration-150 ease-token hover:brightness-[1.06] active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50"
        >
          {keep}
        </button>
      </div>
    </dialog>
  );
}

/** Each step: its content scrolls, its buttons stay at the bottom of the window. */
export function Screen({
  children,
  footer,
  label,
  top,
}: {
  children: ReactNode;
  footer: ReactNode;
  label: string;
  top?: ReactNode;
}) {
  return (
    <>
      {top && (
        <div className="border-b border-divider">
          <div className="mx-auto w-full max-w-[1040px] px-4 pt-5 pb-5 sm:px-8 sm:pt-6 sm:pb-5">{top}</div>
        </div>
      )}
      <main aria-label={label} className="min-h-0 flex-1 overflow-y-auto">
        <div className="screen-enter mx-auto w-full max-w-[1040px] px-4 py-6 sm:px-8 sm:py-8">{children}</div>
      </main>
      <footer className="border-t border-divider">
        <div className="mx-auto flex w-full max-w-[1040px] flex-wrap items-center gap-3 px-4 py-3.5 sm:px-8">
          {footer}
        </div>
      </footer>
    </>
  );
}

/** The step's one title. It takes focus when the step opens, so screen readers announce where they are. */
export function Title({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    ref.current?.focus({ preventScroll: true });
  }, []);
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
      <h1 ref={ref} tabIndex={-1} className="font-semibold tracking-[-0.02em] text-title">
        {children}
      </h1>
      {aside}
    </div>
  );
}
