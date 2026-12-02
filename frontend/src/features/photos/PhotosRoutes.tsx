import { useEffect } from "react";
import { useParams } from "@tanstack/react-router";
import { PublicPage } from "@/app/layout/PublicPage";
import { m } from "@/paraglide/messages";
import PhotosPage from "./PhotosPage";
import { PhotoAlbumContent, PhotoAlbumStatus, photoAlbumLead } from "./PhotoAlbumPage";
import { usePhotoAlbum } from "./usePhotoAlbums";

/** Route component of `/fotos` and its `/en`, `/fr` variants: the albums. */
export function PhotosRoute() {
  useEffect(() => {
    document.title = `${m.photos_title()} — ${m.festival_name()}`;
  }, []);
  return (
    <PublicPage
      title={m.photos_title()}
      lead={m.photos_lead()}
      errorFallbackText={m.photos_error()}
    >
      <PhotosPage />
    </PublicPage>
  );
}

/** Route component of `/fotos/<id>` and its `/en`, `/fr` variants: one album. */
export function PhotoAlbumRoute() {
  const { albumId = "" } = useParams({ strict: false });
  const query = usePhotoAlbum(albumId);
  const album = query.data ?? null;
  const title = album?.title ?? m.photos_title();

  useEffect(() => {
    document.title = `${title} — ${m.festival_name()}`;
  }, [title]);

  return (
    <PublicPage
      title={title}
      lead={album ? photoAlbumLead(album) : undefined}
      errorFallbackText={m.photos_album_error()}
    >
      {album ? (
        <PhotoAlbumContent album={album} />
      ) : (
        <PhotoAlbumStatus
          state={query.isPending ? "pending" : query.isError ? "error" : "not-found"}
        />
      )}
    </PublicPage>
  );
}
