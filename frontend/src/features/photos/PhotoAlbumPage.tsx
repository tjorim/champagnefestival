import { useState } from "react";
import type { PhotoAlbumPublicDetailOut } from "@/api-types";
import { useLandingAnchorBase } from "@/app/layout/PublicShellContext";
import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import ResponsiveImage from "@/components/ResponsiveImage";
import { localizedPublicPath } from "@/config/localePath";
import { pastEditionName } from "@/lib/editions/pastEditionName";
import { pastEditionPath } from "@/lib/editions/pastEditionPath";
import { largestRendition, photoSrcSet, photosPath } from "@/lib/photos/albumPhotos";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { PhotoLightbox } from "./PhotoLightbox";
import { photoAlt, photoCountText } from "./photoText";

/** What the page header shows under the title: the edition and the number of photos. */
export function photoAlbumLead(album: PhotoAlbumPublicDetailOut): string {
  const edition = pastEditionName(
    { edition_type: album.edition_type, month: album.edition_month, year: album.edition_year },
    getLocale(),
  );
  return `${edition} · ${photoCountText(album.photo_count)}`;
}

/**
 * One public album (#1807): the description, the photos as a grid of thumbnails that open the viewer, the privacy
 * note and the request-removal link every album carries (the contact form of the landing page), and the way back.
 * Photos load lazily at the width the screen needs; their alt text and captions come in the visitor's language.
 */
export function PhotoAlbumContent({ album }: { album: PhotoAlbumPublicDetailOut }) {
  const locale = getLocale();
  const anchorBase = useLandingAnchorBase();
  const [opened, setOpened] = useState<number | null>(null);
  return (
    <section className="pt-6 pb-12">
      <div className="site-container mx-auto w-full" id="photos">
        {album.description && <p className="mb-6 max-w-prose">{album.description}</p>}

        <ul className="m-0 grid list-none grid-cols-2 gap-3 p-0 site-md:grid-cols-3 site-lg:grid-cols-4">
          {album.photos.map((photo, index) => {
            const image = largestRendition(photo.renditions);
            if (!image) return null;
            return (
              <li key={photo.id} className="min-w-0">
                <figure className="m-0">
                  <button
                    type="button"
                    onClick={() => setOpened(index)}
                    className="block w-full cursor-zoom-in rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    <ResponsiveImage
                      src={image.url}
                      srcSet={photoSrcSet(photo.renditions)}
                      sizes="(min-width: 62rem) 22vw, (min-width: 48rem) 30vw, 48vw"
                      alt={photoAlt(photo, index + 1, album.title)}
                      fill
                      // The first row is above the fold on a phone (two columns): load it eagerly, the rest lazily.
                      priority={index < 2}
                      className="aspect-4/3 w-full overflow-hidden rounded-md"
                    />
                    <span className="sr-only"> {m.photos_open_hint()}</span>
                  </button>
                  {photo.caption && (
                    <figcaption className="mt-1 text-sm text-subtle">{photo.caption}</figcaption>
                  )}
                </figure>
              </li>
            );
          })}
        </ul>

        <div className="mt-8 flex flex-col gap-3">
          <p className="m-0 text-subtle">
            {m.photos_privacy_note()}{" "}
            <a
              href={localizedPublicPath("/privacy", locale)}
              className="text-highlight underline underline-offset-4"
            >
              {m.photos_privacy_link()}
            </a>
          </p>
          <p className="m-0">
            <a
              href={`${anchorBase}#contact`}
              className="text-highlight underline underline-offset-4"
            >
              {m.photos_removal()}
            </a>
          </p>
          <p className="m-0">
            {album.edition_archived && (
              <>
                <a
                  href={pastEditionPath(album.edition_id, locale)}
                  className="text-highlight underline underline-offset-4"
                >
                  {m.photos_edition_link()}
                </a>
                {" · "}
              </>
            )}
            <a href={photosPath(locale)} className="text-highlight underline underline-offset-4">
              {m.photos_all_albums()}
            </a>
          </p>
        </div>
      </div>

      <PhotoLightbox
        album={album.title}
        photos={album.photos}
        index={opened}
        altOf={(photo, index) => photoAlt(photo, index + 1, album.title)}
        onIndexChange={setOpened}
        onClose={() => setOpened(null)}
      />
    </section>
  );
}

/** Loading, failure and not-found states around `PhotoAlbumContent`. */
export function PhotoAlbumStatus({ state }: { state: "pending" | "error" | "not-found" }) {
  return (
    <section className="pt-6 pb-12">
      <div className="site-container mx-auto w-full">
        {state === "pending" && (
          <div className="py-12 text-center">
            <Spinner role="status" aria-label={m.ui_loading()} />
          </div>
        )}
        {state === "error" && <Alert variant="danger">{m.photos_album_error()}</Alert>}
        {state === "not-found" && (
          <>
            <Alert variant="info">{m.photos_album_not_found()}</Alert>
            <p className="mt-4">
              <a href={photosPath(getLocale())}>{m.photos_all_albums()}</a>
            </p>
          </>
        )}
      </div>
    </section>
  );
}
