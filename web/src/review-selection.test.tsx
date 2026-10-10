import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ReviewScreen } from "@/components/review-screen";
import i18n from "@/i18n/i18n";
import { getDocumentFile, getReview } from "@/lib/api";
import type { ReviewView } from "@/lib/review";

vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock("@/lib/auth-storage", () => ({
  readToken: () => "token",
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    constructor(
      public code: string,
      public status: number,
    ) {
      super(code);
    }
  },
  getReview: vi.fn(),
  postReview: vi.fn(),
  getDocumentFile: vi.fn(),
}));

const review: ReviewView = {
  document_id: "doc-1",
  filename: "04-english-warp-gnt.jpg",
  content_type: "image/jpeg",
  review_status: "open",
  review_revision: 0,
  highlight_mode: "text",
  ocr_text: "Missed person Ravi",
  pages: [{ page: 1, text: "Missed person Ravi" }],
  fields: [
    {
      path: "fir_number",
      group: "case",
      row_path: null,
      current_value: "GNT/EX/2024/0110",
      ai_value: "GNT/EX/2024/0110",
      origin: "ai",
      review_state: "not_reviewed",
      confidence: 0.9,
      validation: null,
      validation_note: null,
      source_quote: "GNT/EX/2024/0110",
      start_offset: null,
      end_offset: null,
      page: 1,
      box: null,
      low_confidence: false,
      flagged: false,
      needs_attention: false,
    },
  ],
  dropped: [],
};

describe("adding a missed row from selected words", () => {
  beforeEach(() => {
    vi.mocked(getReview).mockResolvedValue(review);
    vi.mocked(getDocumentFile).mockRejectedValue(new Error("no file"));
  });

  it("copies the selected document words into the row field", async () => {
    render(
      <I18nextProvider i18n={i18n}>
        <ReviewScreen id="doc-1" />
      </I18nextProvider>,
    );

    expect(await screen.findByText("Missed person Ravi")).toBeInTheDocument();
    const text = screen.getByText("Missed person Ravi").firstChild;
    if (!text) {
      throw new Error("document text was not rendered");
    }
    const range = document.createRange();
    range.setStart(text, "Missed person ".length);
    range.setEnd(text, "Missed person Ravi".length);
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);

    fireEvent.click(screen.getAllByRole("button", { name: "Use the selected words" })[0]);

    await waitFor(() => {
      expect(screen.getByLabelText("Name")).toHaveValue("Ravi");
    });
  });
});
