import { useMemo } from "react";
import { usePublishedContentPages } from "@/features/content-pages/useContentPages";
import { usePublishedNews } from "@/features/news/useNews";
import { useParticipants } from "@/features/participants/useParticipants";
import { usePastEditions } from "@/features/past-editions/usePastEditions";
import { usePublishedPhotoAlbums } from "@/features/photos/usePhotoAlbums";
import { usePublishedPressKit } from "@/features/press-kit/usePressKit";

/**
 * Ids of the page links in `navigationItems` whose page is published. This is the one place
 * that decides it, so the header, mobile menu and footer can never disagree. Each page adds
 * its own source here as it ships:
 *
 * - `editions` is published once at least one finished edition is public (#1803), which is
 *   what `GET /api/editions/past` lists. While that request is pending, or fails, the link
 *   stays out rather than leading to a page that may not exist.
 * - `participants` is published once at least one producer or sponsor of a public edition is
 *   listed by `GET /api/editions/participants` (#1804), with the same rule for a pending or
 *   failed request.
 * - `news` (In the news, #1805) is published once at least one press mention is published;
 *   `GET /api/news/published` lists them, with the same rule for a pending or failed request.
 * - `history` and `practical-information` are managed text pages (#1802), each published by an
 *   admin; `GET /api/content-pages/published` lists them, and the id is the page's key. The
 *   same rule applies while the request is pending or failing.
 * - `press` (Press kit, #1806) is published once the managed introduction text with the key `press`
 *   is published (it comes with the text pages above) or at least one download is published
 *   (`GET /api/press-kit/published`), with the same rule for a pending or failed request.
 * - `photos` (Photos, #1807) is published once at least one album is public: published, of a published
 *   edition and with a photo (`GET /api/photo-albums/published`), with the same rule for a pending or
 *   failed request.
 */
export function usePublishedPages(): ReadonlySet<string> {
  const { data: pastEditions } = usePastEditions();
  const { data: participants } = useParticipants();
  const { data: contentPages } = usePublishedContentPages();
  const { data: news } = usePublishedNews();
  const { data: pressKit } = usePublishedPressKit();
  const { data: photoAlbums } = usePublishedPhotoAlbums();
  const hasPastEditions = (pastEditions?.length ?? 0) > 0;
  const hasParticipants = (participants?.participants.length ?? 0) > 0;
  const hasNews = (news?.length ?? 0) > 0;
  const hasPressDownloads = (pressKit?.length ?? 0) > 0;
  const hasPhotos = (photoAlbums?.length ?? 0) > 0;
  return useMemo(
    () =>
      new Set([
        ...(hasPastEditions ? ["editions"] : []),
        ...(hasParticipants ? ["participants"] : []),
        ...(hasNews ? ["news"] : []),
        ...(hasPressDownloads ? ["press"] : []),
        ...(hasPhotos ? ["photos"] : []),
        ...(contentPages ?? []).map((p) => p.key),
      ]),
    [hasPastEditions, hasParticipants, hasNews, hasPressDownloads, hasPhotos, contentPages],
  );
}
