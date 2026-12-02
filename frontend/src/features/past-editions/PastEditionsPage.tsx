import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import ResponsiveImage from "@/components/ResponsiveImage";
import { pastEditionPath } from "@/lib/editions/pastEditionPath";
import { managedArtwork } from "@/lib/editions/editionArtwork";
import { pastEditionName } from "@/lib/editions/pastEditionName";
import { formatDateRange } from "@/lib/format/dateUtils";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import type { PastEditionSummaryOut } from "@/api-types";
import { PageColumn } from "@/components/PageColumn";
import { usePastEditions } from "./usePastEditions";

/** `first` is the row at the top of the list: its image is what the visitor sees first, so it loads eagerly (LCP). */
function EditionRow({ edition, first }: { edition: PastEditionSummaryOut; first: boolean }) {
  const locale = getLocale();
  const name = pastEditionName(edition, locale);
  const image = managedArtwork(edition.hero_image) ?? managedArtwork(edition.flyer_image);
  return (
    <li className="mb-4">
      <a
        href={pastEditionPath(edition.id, locale)}
        className="flex flex-col gap-4 rounded-lg border border-border p-4 no-underline site-md:flex-row"
      >
        {image && (
          <ResponsiveImage
            src={image}
            alt=""
            fill
            priority={first}
            className="aspect-video w-full shrink-0 overflow-hidden rounded-md site-md:w-64"
          />
        )}
        <span className="flex flex-col gap-1">
          <span className="text-xl font-semibold text-highlight">{name}</span>
          <span className="text-subtle">
            {formatDateRange([edition.start_date, edition.end_date], locale)}
          </span>
          <span className="text-subtle">
            {[edition.venue.name, edition.venue.city].filter(Boolean).join(", ")}
          </span>
        </span>
      </a>
    </li>
  );
}

/** The archive list: every finished edition an organiser has published, newest first. */
export default function PastEditionsPage() {
  const query = usePastEditions();
  const editions = query.data ?? [];

  return (
    <PageColumn>
      {query.isPending && (
        <div className="py-12 text-center">
          <Spinner role="status" aria-label={m.ui_loading()} />
        </div>
      )}
      {query.isError && <Alert variant="danger">{m.past_editions_error()}</Alert>}
      {query.isSuccess && editions.length === 0 && (
        <p className="text-subtle">{m.past_editions_empty()}</p>
      )}
      {editions.length > 0 && (
        <ul className="m-0 list-none p-0">
          {editions.map((edition, index) => (
            <EditionRow key={edition.id} edition={edition} first={index === 0} />
          ))}
        </ul>
      )}
    </PageColumn>
  );
}
