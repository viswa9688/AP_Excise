export type ReviewState = "not_reviewed" | "confirmed" | "corrected" | "added" | "removed";
export type ReviewOrigin = "ai" | "correction" | "manual" | "removed";
export type HighlightMode = "boxes" | "page_text" | "text";

export type ReviewField = {
  path: string;
  group: string;
  row_path: string | null;
  current_value: string | null;
  ai_value: string | null;
  origin: ReviewOrigin;
  review_state: ReviewState;
  confidence: number | null;
  validation: string | null;
  validation_note: string | null;
  source_quote: string | null;
  start_offset: number | null;
  end_offset: number | null;
  page: number | null;
  box: unknown;
  low_confidence: boolean;
  flagged: boolean;
  needs_attention: boolean;
};

export type ReviewView = {
  document_id: string;
  filename: string;
  content_type: string;
  review_status: "open" | "in_review" | "reviewed";
  review_revision: number;
  highlight_mode: HighlightMode;
  ocr_text: string;
  pages: { page: number; text: string }[];
  fields: ReviewField[];
  dropped: { path?: string; reason?: string; source?: string }[];
};

export type TextPiece = {
  text: string;
  path: string | null;
  start: number;
};

export function fieldDomId(path: string): string {
  return `field-${path.replaceAll(".", "-")}`;
}

export function sourceDomId(path: string): string {
  return `source-${path.replaceAll(".", "-")}`;
}

export function textPieces(text: string, fields: ReviewField[]): TextPiece[] {
  const marks = fields.filter(
    (field) =>
      field.review_state !== "removed" &&
      typeof field.start_offset === "number" &&
      typeof field.end_offset === "number" &&
      field.end_offset > field.start_offset &&
      field.start_offset >= 0 &&
      field.end_offset <= text.length,
  );
  const points = new Set<number>([0, text.length]);
  for (const mark of marks) {
    points.add(mark.start_offset as number);
    points.add(mark.end_offset as number);
  }
  const cuts = [...points].sort((left, right) => left - right);
  const pieces: TextPiece[] = [];
  for (let index = 0; index < cuts.length - 1; index += 1) {
    const start = cuts[index];
    const end = cuts[index + 1];
    const owner = marks.find(
      (mark) => (mark.start_offset as number) <= start && (mark.end_offset as number) >= end,
    );
    const slice = text.slice(start, end);
    if (slice) {
      pieces.push({ text: slice, path: owner?.path ?? null, start });
    }
  }
  return pieces;
}

export function boxStyle(
  box: unknown,
  pageWidth: number,
  pageHeight: number,
): { left: string; top: string; width: string; height: string } | null {
  if (!Array.isArray(box) || box.length !== 4 || box.some((item) => typeof item !== "number")) {
    return null;
  }
  let [x0, y0, x1, y1] = box as number[];
  if (x1 < x0) {
    [x0, x1] = [x1, x0];
  }
  if (y1 < y0) {
    [y0, y1] = [y1, y0];
  }
  const normalized = [x0, y0, x1, y1].every((value) => value >= 0 && value <= 1);
  const left = normalized ? x0 : pageWidth > 0 ? x0 / pageWidth : 0;
  const top = normalized ? y0 : pageHeight > 0 ? y0 / pageHeight : 0;
  const width = normalized ? x1 - x0 : pageWidth > 0 ? (x1 - x0) / pageWidth : 0;
  const height = normalized ? y1 - y0 : pageHeight > 0 ? (y1 - y0) / pageHeight : 0;
  if (width <= 0 || height <= 0) {
    return null;
  }
  return {
    left: `${left * 100}%`,
    top: `${top * 100}%`,
    width: `${width * 100}%`,
    height: `${height * 100}%`,
  };
}

export function selectionIn(root: HTMLElement): { start: number; end: number } | null {
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed) {
    return null;
  }
  const range = selection.getRangeAt(0);
  if (!root.contains(range.startContainer) || !root.contains(range.endContainer)) {
    return null;
  }
  const start = offsetWithin(root, range.startContainer, range.startOffset);
  const end = offsetWithin(root, range.endContainer, range.endOffset);
  if (start === null || end === null || start === end) {
    return null;
  }
  return start < end ? { start, end } : { start: end, end: start };
}

function offsetWithin(root: HTMLElement, node: Node, offset: number): number | null {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let seen = 0;
  let current = walker.nextNode();
  while (current) {
    if (current === node) {
      return seen + offset;
    }
    seen += current.textContent?.length ?? 0;
    current = walker.nextNode();
  }
  return null;
}
