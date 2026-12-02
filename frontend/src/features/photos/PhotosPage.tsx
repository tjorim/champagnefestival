import type { PhotoAlbumPublicOut } from "@/api-types";
import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import ResponsiveImage from "@/components/ResponsiveImage";
import { pastEditionName } from "@/lib/editions/pastEditionName";
import { largestRendition, photoAlbumPath, photoSrcSet } from "@/lib/photos/albumPhotos";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { photoCountText } from "./photoText";
import { usePublishedPhotoAlbums } from "./usePhotoAlbums";

/** `first` is the card at the top of the list: it is what the visitor sees first, so it loads eagerly (LCP). */
function AlbumCard({ album, first }: { album: PhotoAlbumPublicOut; first: boolean }) {
  const locale = getLocale();
  const cover = largestRendition(album.cover.renditions);
  return (
    <li>
      <a
        href={photoAlbumPath(album.id, locale)}
        className="group flex h-full flex-col gap-3 rounded-lg border border-border p-3 no-underline hover:border-primary focus-visible:border-primary"
      >
        {cover && (
          // Decorative: the album's title right below names the link.
          <ResponsiveImage
            src={cover.url}
            srcSet={photoSrcSet(album.cover.renditions)}
            sizes="(min-width: 62rem) 30vw, (min-width: 48rem) 45vw, 100vw"
            alt=""
            fill
            priority={first}
            className="aspect-4/3 w-full overflow-hidden rounded-md"
          />
        )}
        <span className="text-xl font-semibold text-highlight wrap-break-word group-hover:underline group-focus-visible:underline">
          {album.title}
        </span>
        <span className="text-subtle">
          {pastEditionName(
            {
              edition_type: album.edition_type,
              month: album.edition_month,
              year: album.edition_year,
            },
            locale,
          )}{" "}
          · {photoCountText(album.photo_count)}
        </span>
      </a>
    </li>
  );
}

/**
 * The gallery (#1807): one card per public album, newest edition first, with its cover, title, edition and photo
 * count. Read-only, no registration anywhere on it.
 */
export default function PhotosPage() {
  const albums = usePublishedPhotoAlbums();
  const items = albums.data ?? [];
  return (
    <section className="pt-6 pb-12">
      <div className="site-container mx-auto w-full" id="photos">
        {albums.isPending && (
          <div className="py-12 text-center">
            <Spinner role="status" aria-label={m.ui_loading()} />
          </div>
        )}
        {albums.isError && <Alert variant="danger">{m.photos_error()}</Alert>}
        {albums.isSuccess && items.length === 0 && (
          <p className="text-subtle">{m.photos_empty()}</p>
        )}
        {items.length > 0 && (
          <ul className="m-0 grid list-none grid-cols-1 gap-4 p-0 site-md:grid-cols-2 site-lg:grid-cols-3">
            {items.map((album, index) => (
              <AlbumCard key={album.id} album={album} first={index === 0} />
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
