import { describe, expect, it } from "vitest";

import { formatDatesInText, formatRecorded, formatWhen } from "@/lib/dates";

describe("date display", () => {
  it("shows a date-only value without a time or a timezone shift", () => {
    expect(formatRecorded("2024-06-01", "en")).toBe("1 Jun 2024");
    expect(formatRecorded("2024-06-01T00:00:00Z", "en")).toBe("1 Jun 2024");
    expect(formatRecorded("2024-06-01T00:00:00+00:00", "en")).toBe("1 Jun 2024");
    expect(formatWhen("2024-06-01", "en")).toBe("1 Jun 2024");
    expect(formatRecorded("2024-06-01", "te")).toBe("1 జూన్ 2024");
    expect(formatRecorded("2024-06-01T00:00:00Z", "en")).not.toMatch(/31|5:30|05:30|am|pm/i);
  });

  it("keeps a clock time that is written in the source", () => {
    expect(formatRecorded("2024-06-01T20:10:00", "en")).toBe("1 Jun 2024, 20:10");
    expect(formatRecorded("2024-06-01T20:10:00+00:00", "en")).toBe("1 Jun 2024, 20:10");
    expect(formatDatesInText("The records are 2024-06-01; 2024-07-01T20:10:00.", "en")).toBe(
      "The records are 1 Jun 2024; 1 Jul 2024, 20:10.",
    );
  });

  it("shows a real instant in local time with the same date style", () => {
    const instant = "2024-06-01T18:30:00Z";
    const date = new Date(instant);
    const hours = String(date.getHours()).padStart(2, "0");
    const minutes = String(date.getMinutes()).padStart(2, "0");
    expect(formatWhen(instant, "en")).toBe(`${date.getDate()} Jun 2024, ${hours}:${minutes}`);
  });
});
