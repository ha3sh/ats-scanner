/**
 * Shared shape for "Show in text": findings and alignment evidence carry a
 * page and line only, matched terms also carry exact character offsets in the
 * page text of the chosen reading order.
 */

export type HighlightTarget = {
  page: number;
  line: number;
  startChar: number | null;
  endChar: number | null;
  label: string;
};

export type HighlightSpan = {
  page: number;
  start: number;
  end: number;
};

/** Character offsets of a 1-based line in `text`, or null when it is absent. */
export function lineRange(text: string, line: number): [number, number] | null {
  if (line < 1) {
    return null;
  }
  let start = 0;
  for (let current = 1; current < line; current += 1) {
    const next = text.indexOf("\n", start);
    if (next === -1) {
      return null;
    }
    start = next + 1;
  }
  const end = text.indexOf("\n", start);
  return [start, end === -1 ? text.length : end];
}
