import { getPublishedPhotoAlbum, listPublishedPhotoAlbums } from "@/api-client/photo-albums";
import { failedToLoad, nullWhenMissing, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { PhotoAlbumPublicDetailOut, PhotoAlbumPublicOut } from "@/api-types";

/** The public albums (#1807): published, of a published edition, with at least one photo. Newest edition first. */
export async function fetchPhotoAlbums(locale: Locale): Promise<PhotoAlbumPublicOut[]> {
  return listPublishedPhotoAlbums(
    { locale },
    { request: publicTransport(failedToLoad("the photo albums")) },
  );
}

/** One public album with every photo, or `null` when it is not public (unpublished, empty or unknown). */
export async function fetchPhotoAlbum(
  albumId: string,
  locale: Locale,
): Promise<PhotoAlbumPublicDetailOut | null> {
  return nullWhenMissing(
    getPublishedPhotoAlbum(
      albumId,
      { locale },
      { request: publicTransport(failedToLoad("the photo album")) },
    ),
  );
}
