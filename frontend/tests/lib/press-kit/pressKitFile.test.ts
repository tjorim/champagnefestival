import { beforeEach, describe, expect, it } from "vitest";
import { fileTypeLabel, formatFileSize, pressKitDownloadHref } from "@/lib/press-kit/pressKitFile";
import { setLocale } from "@/paraglide/runtime";

describe("pressKitDownloadHref", () => {
  it("accepts only the guarded download route of an item", () => {
    expect(pressKitDownloadHref("/api/press-kit/press_1796173548497_e329da17/download")).toBe(
      "/api/press-kit/press_1796173548497_e329da17/download",
    );
    for (const bad of [
      "",
      "javascript:alert(1)",
      "https://evil.example/api/press-kit/x/download",
      "//evil.example/api/press-kit/x/download",
      "/api/press-kit/x/file",
      "/api/press-kit/../secret/download",
      "/api/press-kit/x/download?x=1",
      "/uploads/press-kit/a.png",
    ])
      expect(pressKitDownloadHref(bad), bad).toBeNull();
  });
});

describe("formatFileSize", () => {
  it("prints binary multiples with at most one decimal, in the interface language", () => {
    expect(formatFileSize(0, "en")).toBe("0 B");
    expect(formatFileSize(1023, "en")).toBe("1,023 B");
    expect(formatFileSize(1536, "en")).toBe("1.5 KB");
    expect(formatFileSize(1536, "fr")).toBe("1,5 KB");
    expect(formatFileSize(1536, "nl")).toBe("1,5 KB");
    expect(formatFileSize(1024 * 1024, "nl")).toBe("1 MB");
    expect(formatFileSize(25 * 1024 * 1024, "en")).toBe("25 MB");
    expect(formatFileSize(3 * 1024 ** 3, "en")).toBe("3 GB");
    expect(formatFileSize(-5, "en")).toBe("0 B");
  });
});

describe("fileTypeLabel", () => {
  beforeEach(() => setLocale("en", { reload: false }));

  it("names each allowed kind and passes anything else through", () => {
    expect(fileTypeLabel("image/png")).toBe("Image");
    expect(fileTypeLabel("image/webp")).toBe("Image");
    expect(fileTypeLabel("application/pdf")).toBe("PDF");
    expect(fileTypeLabel("application/zip")).toBe("ZIP file");
    expect(fileTypeLabel("text/plain")).toBe("text/plain");
  });
});
