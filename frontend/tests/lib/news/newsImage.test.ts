import { describe, expect, it } from "vitest";
import { managedNewsImage, webAddress } from "@/lib/news/newsImage";

const NAME = `${"a".repeat(32)}-${"b".repeat(64)}.jpg`;

describe("managedNewsImage", () => {
  it("accepts only a managed upload path", () => {
    expect(managedNewsImage(`/uploads/news/${NAME}`)).toBe(`/uploads/news/${NAME}`);
    for (const bad of [
      null,
      undefined,
      "",
      "https://evil.example/x.jpg",
      `/uploads/editions/${NAME}`,
      `/uploads/news/../${NAME}`,
      `/uploads/news/${NAME.replace(".jpg", ".png")}`,
      `/uploads/news/.${NAME}`,
      "javascript:alert(1)",
    ])
      expect(managedNewsImage(bad)).toBeNull();
  });
});

describe("webAddress", () => {
  it("links only http(s) addresses", () => {
    expect(webAddress("https://example.com/a")).toBe("https://example.com/a");
    expect(webAddress("HTTP://example.com")).toBe("HTTP://example.com");
    for (const bad of [
      "javascript:alert(1)",
      "data:text/html,x",
      "//example.com",
      "example.com",
      "",
    ])
      expect(webAddress(bad)).toBeNull();
  });
});
