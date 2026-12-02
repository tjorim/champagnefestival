import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import ResponsiveImage from "@/components/ResponsiveImage";
import { LogoImage } from "@/features/site/LogoImage";
import { managedArtwork } from "@/lib/editions/editionArtwork";
import { pastEditionName } from "@/lib/editions/pastEditionName";
import { pastEditionsPath } from "@/lib/editions/pastEditionPath";
import { groupSponsorsByTier, sponsorTierLabel } from "@/lib/editions/sponsorTiers";
import { formatDate, formatDateRange, formatTime } from "@/lib/format/dateUtils";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import type { SliderItem } from "@/config/editions";
import type { PastEditionOut, PastEventOut } from "@/api-types";
import { PageColumn } from "@/components/PageColumn";
import { photoCountText } from "@/features/photos/photoText";
import { usePublishedPhotoAlbums } from "@/features/photos/usePhotoAlbums";
import { photoAlbumPath } from "@/lib/photos/albumPhotos";

/** A website is linked only when it is a web address, whatever an organiser typed. */
function webAddress(website: string): string | null {
  return /^https?:\/\//i.test(website) ? website : null;
}

function Organizations({ items }: { items: SliderItem[] }) {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-6 p-0">
      {items.map((item) => {
        const href = item.website ? webAddress(item.website) : null;
        const logo = <LogoImage item={item} className="h-16 w-auto max-w-40 object-contain" />;
        return (
          <li key={item.id}>
            {href ? (
              <a href={href} target="_blank" rel="noopener noreferrer" className="no-underline">
                {logo}
              </a>
            ) : (
              logo
            )}
          </li>
        );
      })}
    </ul>
  );
}

function Programme({ events }: { events: PastEventOut[] }) {
  const locale = getLocale();
  const days = [...new Set(events.map((event) => event.date))];
  return (
    <section className="mb-8">
      <h2 className="mb-3 text-highlight">{m.schedule_title()}</h2>
      {days.map((day) => (
        <div key={day} className="mb-4">
          <h3 className="mb-2 text-lg">
            {formatDate(day, locale, { weekday: "long", day: "numeric", month: "long" })}
          </h3>
          <ul className="m-0 list-none p-0">
            {events
              .filter((event) => event.date === day)
              .map((event) => (
                <li key={event.id} className="mb-2">
                  <span className="text-subtle">
                    {formatTime(event.start_time, locale)}
                    {event.end_time ? `–${formatTime(event.end_time, locale)}` : ""}
                  </span>{" "}
                  <span className="font-semibold">{event.title}</span>
                  {event.description && <p className="mb-0 text-subtle">{event.description}</p>}
                </li>
              ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

/** What the page header shows under the title: when and where the edition took place. */
export function pastEditionLead(edition: PastEditionOut): string {
  return [
    formatDateRange(edition.dates, getLocale()),
    [edition.venue.name, edition.venue.city].filter(Boolean).join(", "),
  ]
    .filter(Boolean)
    .join(" · ");
}

function Artwork({ edition, name }: { edition: PastEditionOut; name: string }) {
  const hero = managedArtwork(edition.hero_image);
  const flyer = managedArtwork(edition.flyer_image);
  if (hero) {
    return (
      <ResponsiveImage
        src={hero}
        alt=""
        fill
        priority
        className="mb-8 aspect-video w-full overflow-hidden rounded-lg"
      />
    );
  }
  if (flyer) {
    return (
      <ResponsiveImage
        src={flyer}
        alt={m.past_edition_flyer_alt({ name })}
        width={400}
        height={560}
        priority
        className="mb-8 w-full max-w-xs overflow-hidden rounded-lg"
      />
    );
  }
  return null;
}

/** The public photo albums of this edition (#1807), linked here and listed on the gallery. Nothing while there are none. */
function Albums({ editionId }: { editionId: string }) {
  const locale = getLocale();
  const albums = usePublishedPhotoAlbums();
  const own = (albums.data ?? []).filter((album) => album.edition_id === editionId);
  if (own.length === 0) return null;
  return (
    <section className="mb-8">
      <h2 className="mb-3 text-highlight">{m.photos_title()}</h2>
      <ul className="m-0 list-none p-0">
        {own.map((album) => (
          <li key={album.id} className="mb-2">
            <a href={photoAlbumPath(album.id, locale)} className="font-semibold">
              {album.title}
            </a>{" "}
            <span className="text-subtle">({photoCountText(album.photo_count)})</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * One finished edition (#1803): artwork, programme and the lineup by role and sponsor level.
 * Read-only: the festival has ended, so there is no registration or booking anywhere on it.
 */
export function PastEditionContent({ edition }: { edition: PastEditionOut }) {
  const locale = getLocale();
  const name = pastEditionName(edition, locale);
  const sponsorGroups = groupSponsorsByTier(edition.sponsors);
  return (
    <PageColumn>
      <Artwork edition={edition} name={name} />

      <address className="mb-8 not-italic">
        <strong>{m.past_edition_venue()}</strong>
        <br />
        {edition.venue.name}
        {edition.venue.address && (
          <>
            <br />
            {edition.venue.address}
          </>
        )}
        {edition.venue.city && (
          <>
            <br />
            {edition.venue.city}
          </>
        )}
      </address>

      {edition.events.length > 0 && <Programme events={edition.events} />}

      {edition.producers.length > 0 && (
        <section className="mb-8">
          <h2 className="mb-3 text-highlight">{m.producers_title()}</h2>
          <Organizations items={edition.producers} />
        </section>
      )}

      {sponsorGroups.length > 0 && (
        <section className="mb-8">
          <h2 className="mb-3 text-highlight">{m.sponsors_title()}</h2>
          {sponsorGroups.map((group) => (
            <div key={group.tier ?? "none"} className="mb-4">
              {group.tier && <h3 className="mb-2 text-lg">{sponsorTierLabel(group.tier)}</h3>}
              <Organizations items={group.items} />
            </div>
          ))}
        </section>
      )}

      {edition.co_organizer && (
        <p className="mb-8 text-subtle">
          {m.past_edition_co_organizer({ name: edition.co_organizer.name })}
        </p>
      )}

      <Albums editionId={edition.id} />

      <p>
        <a href={pastEditionsPath(locale)}>{m.past_editions_all()}</a>
      </p>
    </PageColumn>
  );
}

/** Loading, failure and not-found states around `PastEditionContent`. */
export function PastEditionStatus({ state }: { state: "pending" | "error" | "not-found" }) {
  return (
    <PageColumn>
      {state === "pending" && (
        <div className="py-12 text-center">
          <Spinner role="status" aria-label={m.ui_loading()} />
        </div>
      )}
      {state === "error" && <Alert variant="danger">{m.past_edition_error()}</Alert>}
      {state === "not-found" && (
        <>
          <Alert variant="info">{m.past_edition_not_found()}</Alert>
          <p className="mt-4">
            <a href={pastEditionsPath(getLocale())}>{m.past_editions_all()}</a>
          </p>
        </>
      )}
    </PageColumn>
  );
}
