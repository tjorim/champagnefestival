import { describe, expect, it } from "vitest";
import { pastEditionName } from "@/lib/editions/pastEditionName";

describe("pastEditionName", () => {
  it("writes the month in the interface language, as the server-rendered pages do", () => {
    const edition = { edition_type: "festival", month: "march", year: 2025 };
    expect(pastEditionName(edition, "nl")).toBe("Champagnefestival maart 2025");
    expect(pastEditionName(edition, "en")).toBe("Champagnefestival March 2025");
    expect(pastEditionName(edition, "fr")).toBe("Champagnefestival mars 2025");
    expect(pastEditionName({ ...edition, month: "august" }, "fr")).toBe(
      "Champagnefestival août 2025",
    );
  });

  it("names other edition types and keeps an unknown month as typed", () => {
    expect(pastEditionName({ edition_type: "bourse", month: "October", year: 2024 }, "en")).toBe(
      "Bourse October 2024",
    );
    expect(pastEditionName({ edition_type: "festival", month: "spring", year: 2024 }, "en")).toBe(
      "Champagnefestival spring 2024",
    );
  });
});
