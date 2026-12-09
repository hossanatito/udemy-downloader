# YouDemall Offline: contrast check

Every colour pair the app uses, in both themes, against WCAG 2.2 AA: 4.5:1 for text, 3:1 for the outlines,
fills and focus rings that show what a control is or what state it's in. All text in the app is below 18pt (and
below 14pt bold), so the 3:1 large-text allowance is never used.

Generated from [`tokens.css`](tokens.css) by [`contrast.py`](contrast.py); the test suite fails if a pair stops
passing. To regenerate this table:

```bash
python docs/gui/contrast.py --markdown
```

## Result: every pair passes

One change came out of the check. The plan had emerald-600 as the light theme's accent, but light text on it only
reaches **3.51:1**, so the primary button's label would fail. The light theme uses **emerald-700** instead
(5.14:1). The dark theme keeps emerald-400, with dark text on it (10.29:1).

Disabled controls are exempt from contrast rules (WCAG 1.4.3). They use `--text-disabled` and are also shown as
disabled to screen readers.

| Theme | Pair | Colours | Ratio | Needs | Result | Used for |
| ----- | ---- | ------- | ----- | ----- | ------ | -------- |
| light | `text on bg` | #18181b on #fafafa | 16.98:1 | 4.5:1 | Pass | Body text |
| light | `text on surface` | #18181b on #f4f4f5 | 16.11:1 | 4.5:1 | Pass | Text in dialogs and lists |
| light | `text-muted on bg` | #52525c on #fafafa | 7.40:1 | 4.5:1 | Pass | Helper text, sizes |
| light | `text-muted on surface` | #52525c on #f4f4f5 | 7.02:1 | 4.5:1 | Pass | Helper text in dialogs and lists |
| light | `on-accent on accent` | #fafafa on #007a55 | 5.14:1 | 4.5:1 | Pass | Primary button label |
| light | `accent-text on bg` | #007a55 on #fafafa | 5.14:1 | 4.5:1 | Pass | Success text, links |
| light | `accent-text on surface` | #007a55 on #f4f4f5 | 4.88:1 | 4.5:1 | Pass | Success text in lists |
| light | `accent-text on accent-soft` | #007a55 on #ecfdf5 | 5.09:1 | 4.5:1 | Pass | Success message |
| light | `text on accent-soft` | #18181b on #ecfdf5 | 16.82:1 | 4.5:1 | Pass | Text in a success message |
| light | `danger on bg` | #c10007 on #fafafa | 6.15:1 | 4.5:1 | Pass | Error text below a field |
| light | `danger on surface` | #c10007 on #f4f4f5 | 5.83:1 | 4.5:1 | Pass | Failed lecture reason in lists |
| light | `danger on danger-soft` | #c10007 on #fef2f2 | 5.88:1 | 4.5:1 | Pass | Error message box |
| light | `text on danger-soft` | #18181b on #fef2f2 | 16.23:1 | 4.5:1 | Pass | Text in an error message box |
| light | `warning on bg` | #973c00 on #fafafa | 6.83:1 | 4.5:1 | Pass | Warning text |
| light | `warning on warning-soft` | #973c00 on #fffbeb | 6.88:1 | 4.5:1 | Pass | Warning message box, offline banner |
| light | `text on warning-soft` | #18181b on #fffbeb | 17.10:1 | 4.5:1 | Pass | Text in a warning message box |
| light | `accent on bg` | #007a55 on #fafafa | 5.14:1 | 3.0:1 | Pass | Focus ring, checked box, progress fill |
| light | `accent on surface` | #007a55 on #f4f4f5 | 4.88:1 | 3.0:1 | Pass | Progress fill and checked box in lists |
| light | `accent on track` | #007a55 on #e4e4e7 | 4.23:1 | 3.0:1 | Pass | Progress fill against its track |
| light | `border-strong on bg` | #71717b on #fafafa | 4.62:1 | 3.0:1 | Pass | Field, checkbox and secondary button outlines |
| light | `border-strong on surface` | #71717b on #f4f4f5 | 4.39:1 | 3.0:1 | Pass | Outlines in dialogs and lists |
| light | `danger on bg` | #c10007 on #fafafa | 6.15:1 | 3.0:1 | Pass | Border of a field in error |
| dark | `text on bg` | #f4f4f5 on #09090b | 18.07:1 | 4.5:1 | Pass | Body text |
| dark | `text on surface` | #f4f4f5 on #18181b | 16.11:1 | 4.5:1 | Pass | Text in dialogs and lists |
| dark | `text-muted on bg` | #9f9fa9 on #09090b | 7.56:1 | 4.5:1 | Pass | Helper text, sizes |
| dark | `text-muted on surface` | #9f9fa9 on #18181b | 6.74:1 | 4.5:1 | Pass | Helper text in dialogs and lists |
| dark | `on-accent on accent` | #09090b on #00d492 | 10.29:1 | 4.5:1 | Pass | Primary button label |
| dark | `accent-text on bg` | #00d492 on #09090b | 10.29:1 | 4.5:1 | Pass | Success text, links |
| dark | `accent-text on surface` | #00d492 on #18181b | 9.17:1 | 4.5:1 | Pass | Success text in lists |
| dark | `accent-text on accent-soft` | #00d492 on #002c22 | 7.83:1 | 4.5:1 | Pass | Success message |
| dark | `text on accent-soft` | #f4f4f5 on #002c22 | 13.75:1 | 4.5:1 | Pass | Text in a success message |
| dark | `danger on bg` | #ff6467 on #09090b | 6.88:1 | 4.5:1 | Pass | Error text below a field |
| dark | `danger on surface` | #ff6467 on #18181b | 6.13:1 | 4.5:1 | Pass | Failed lecture reason in lists |
| dark | `danger on danger-soft` | #ff6467 on #460809 | 5.58:1 | 4.5:1 | Pass | Error message box |
| dark | `text on danger-soft` | #f4f4f5 on #460809 | 14.67:1 | 4.5:1 | Pass | Text in an error message box |
| dark | `warning on bg` | #ffd230 on #09090b | 13.75:1 | 4.5:1 | Pass | Warning text |
| dark | `warning on warning-soft` | #ffd230 on #461901 | 10.37:1 | 4.5:1 | Pass | Warning message box, offline banner |
| dark | `text on warning-soft` | #f4f4f5 on #461901 | 13.63:1 | 4.5:1 | Pass | Text in a warning message box |
| dark | `accent on bg` | #00d492 on #09090b | 10.29:1 | 3.0:1 | Pass | Focus ring, checked box, progress fill |
| dark | `accent on surface` | #00d492 on #18181b | 9.17:1 | 3.0:1 | Pass | Progress fill and checked box in lists |
| dark | `accent on track` | #00d492 on #27272a | 7.70:1 | 3.0:1 | Pass | Progress fill against its track |
| dark | `border-strong on bg` | #71717b on #09090b | 4.12:1 | 3.0:1 | Pass | Field, checkbox and secondary button outlines |
| dark | `border-strong on surface` | #71717b on #18181b | 3.67:1 | 3.0:1 | Pass | Outlines in dialogs and lists |
| dark | `danger on bg` | #ff6467 on #09090b | 6.88:1 | 3.0:1 | Pass | Border of a field in error |
