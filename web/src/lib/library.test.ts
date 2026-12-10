import { describe, expect, it } from "vitest";

import { splitCitations } from "@/lib/library";

describe("splitCitations", () => {
  it("separates text from citation numbers", () => {
    expect(splitCitations("Up to 8 years [2][3]. Fine [1]")).toEqual([
      "Up to 8 years ",
      2,
      3,
      ". Fine ",
      1,
    ]);
    expect(splitCitations("No marks")).toEqual(["No marks"]);
  });
});
