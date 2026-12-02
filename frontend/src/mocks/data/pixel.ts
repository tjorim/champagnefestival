/** A one-pixel WebP, so the photos of the albums load in the mock API (#1807). */
export const PIXEL_WEBP = Uint8Array.from(
  atob("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA=="),
  (character) => character.charCodeAt(0),
);
