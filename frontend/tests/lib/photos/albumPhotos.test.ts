import { describe, expect, it } from "vitest";
import {
  adminPhotoUrl,
  largestRendition,
  photoAlbumPath,
  photoSrcSet,
  photosPath,
  publicPhotoUrl,
  renditionFor,
  trustedRenditions,
} from "@/lib/photos/albumPhotos";

const renditions = [
  { width: 1920, height: 1280, url: "/api/album-photos/photo_1/1920.webp" },
  { width: 480, height: 320, url: "/api/album-photos/photo_1/480.webp" },
  { width: 960, height: 640, url: "/api/album-photos/photo_1/960.webp" },
];

describe("photo urls", () => {
  it("trusts only the guarded routes, so a bad value can never reach an image", () => {
    expect(publicPhotoUrl("/api/album-photos/photo_1/480.webp")).toBe(
      "/api/album-photos/photo_1/480.webp",
    );
    for (const bad of [
      "https://evil.example/480.webp",
      "//evil.example/api/album-photos/photo_1/480.webp",
      "/api/album-photos/photo_1/480.png",
      "/api/album-photos/../secret/480.webp",
      "/api/album-photos/photo_1/480.webp?x=1",
      "/uploads/photo.webp",
      "javascript:alert(1)",
      "",
    ]) {
      expect(publicPhotoUrl(bad), bad).toBeNull();
    }
    expect(adminPhotoUrl("/api/photo-albums/photos/photo_1/480.webp")).not.toBeNull();
    expect(adminPhotoUrl("/api/album-photos/photo_1/480.webp")).toBeNull();
    expect(adminPhotoUrl("/api/photo-albums/photos/photo_1/480.webp#x")).toBeNull();
  });

  it("builds a srcset, narrowest first, from the trusted renditions only", () => {
    expect(photoSrcSet(renditions)).toBe(
      "/api/album-photos/photo_1/480.webp 480w, /api/album-photos/photo_1/960.webp 960w, /api/album-photos/photo_1/1920.webp 1920w",
    );
    const mixed = [...renditions, { width: 100, height: 70, url: "https://evil.example/100.webp" }];
    expect(trustedRenditions(mixed)).toHaveLength(3);
    expect(photoSrcSet([])).toBe("");
  });

  it("picks the widest rendition, or the narrowest one that is wide enough", () => {
    expect(largestRendition(renditions)?.width).toBe(1920);
    expect(largestRendition([])).toBeNull();
    expect(renditionFor(renditions, 500)?.width).toBe(960);
    expect(renditionFor(renditions, 5000)?.width).toBe(1920);
    expect(renditionFor(renditions, 1)?.width).toBe(480);
  });
});

describe("gallery paths", () => {
  it("are translated and keep the album's id as one path segment", () => {
    expect(photosPath("nl")).toBe("/fotos");
    expect(photosPath("en")).toBe("/en/photos");
    expect(photosPath("fr")).toBe("/fr/photos");
    expect(photoAlbumPath("album_1796_ab", "fr")).toBe("/fr/photos/album_1796_ab");
    expect(photoAlbumPath("a b/c", "nl")).toBe("/fotos/a%20b%2Fc");
  });
});
