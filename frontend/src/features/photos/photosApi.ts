import type { PhotoAlbumPublicDetailOut, PhotoAlbumPublicOut } from "@/api-types";

/** The public albums (#1807): published, of a published edition, with at least one photo. Newest edition first. */
export async function fetchPhotoAlbums(locale: string): Promise<PhotoAlbumPublicOut[]> {
  const response = await fetch(`/api/photo-albums/published?locale=${encodeURIComponent(locale)}`);
  if (!response.ok) throw new Error(`Failed to load the photo albums: ${response.status}`);
  return (await response.json()) as PhotoAlbumPublicOut[];
}

/** One public album with every photo, or `null` when it is not public (unpublished, empty or unknown). */
export async function fetchPhotoAlbum(
  albumId: string,
  locale: string,
): Promise<PhotoAlbumPublicDetailOut | null> {
  const response = await fetch(
    `/api/photo-albums/published/${encodeURIComponent(albumId)}?locale=${encodeURIComponent(locale)}`,
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Failed to load the photo album: ${response.status}`);
  return (await response.json()) as PhotoAlbumPublicDetailOut;
}
