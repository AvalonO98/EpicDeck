// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, EpicDeck Contributors

/**
 * Design tokens: colour and type scale.
 *
 * The same accent blue used to be written out ten times, plus six more shades
 * inlined wherever they happened to be needed, so "make the blue a bit softer"
 * meant a grep across three files and hoping nothing was missed (audit B7).
 * Everything semantic now lives here.
 *
 * The type scale used to be 22 hand-tuned `em` values with no way to tell
 * "slightly smaller" from "a different level". They were measured first (every
 * occurrence, grouped by value and by role), then collapsed into five steps:
 * the values inside each step differed by 0.01–0.03em, i.e. 0.2–0.5px at the
 * 16px root, so nothing visible moved. White opacities are still per-component
 * on purpose: those are contrast adjustments, not hierarchy.
 */
export const COLOR = {
  /** Focus ring, primary action, download badge — the one brand accent. */
  accent: "#4aa3ff",
  /** Secondary info: link-ish text, "downloading" tone, hint text on dark. */
  accentSoft: "#9ecbff",
  /** Installed / success. */
  success: "#7ee2a8",
  /** Warning: needs an external launcher, paused download. */
  warning: "#ffd27e",
  /** Warning headline (stronger than `warning`, used for banners). */
  warningStrong: "#ffb84d",
  /** Danger text on a dark translucent surface. */
  danger: "#ffb3b3",
  /** Danger text used inline next to a title. */
  dangerSoft: "#ff9b9b",
} as const;

/**
 * Type scale, relative to the 16px root.
 *
 * `caption` input hints and the smallest annotations · `small` labels, chips,
 * small buttons, secondary lines · `body` body text and the primary buttons ·
 * `title` group headings and card titles · `display` page titles and the big
 * stat numbers.
 */
export const FONT = {
  caption: "0.8em",
  small: "0.85em",
  body: "0.95em",
  title: "1.1em",
  display: "1.45em",
} as const;
