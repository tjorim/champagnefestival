import { useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";
import { fetchPhotoAlbum, fetchPhotoAlbums } from "./photosApi";

/**
 * The public albums. It also tells the navigation whether the gallery has anything to show and feeds the
 * album links of the previous edition pages, so the header, the footer and those pages share one request.
 */
export function usePublishedPhotoAlbums() {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.photoAlbums(locale),
    queryFn: () => fetchPhotoAlbums(locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function usePhotoAlbum(albumId: string) {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.photoAlbum(albumId, locale),
    queryFn: () => fetchPhotoAlbum(albumId, locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
