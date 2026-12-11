/**
 * Model-facing constraint for a single continuous take.
 *
 * This string is part of the provider prompt, not user interface copy, so it stays
 * identical in every locale: the Studio submit path and the H3 batch path share one
 * source instead of repeating a hardcoded sentence.
 */
export const SINGLE_SHOT_PROMPT =
  "\nOne continuous take from start to finish: no cuts, transitions, or camera-angle jumps.";
