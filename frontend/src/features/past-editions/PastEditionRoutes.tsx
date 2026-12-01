import { useEffect } from "react";
import { useParams } from "@tanstack/react-router";
import { PublicPage } from "@/app/layout/PublicPage";
import { pastEditionName } from "@/lib/editions/pastEditionName";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import PastEditionsPage from "./PastEditionsPage";
import { PastEditionContent, PastEditionStatus, pastEditionLead } from "./PastEditionPage";
import { usePastEdition } from "./usePastEditions";

/** Route component of `/edities` and its `/en`, `/fr` variants: the archive of previous editions. */
export function PastEditionsRoute() {
  useEffect(() => {
    document.title = `${m.past_editions_title()} — ${m.festival_name()}`;
  }, []);
  return (
    <PublicPage
      title={m.past_editions_title()}
      lead={m.past_editions_lead()}
      errorFallbackText={m.past_editions_error()}
    >
      <PastEditionsPage />
    </PublicPage>
  );
}

/** Route component of `/edities/<id>` and its `/en`, `/fr` variants: one finished edition. */
export function PastEditionRoute() {
  const { editionId = "" } = useParams({ strict: false });
  const query = usePastEdition(editionId);
  const edition = query.data ?? null;
  const name = edition ? pastEditionName(edition, getLocale()) : m.past_editions_title();

  useEffect(() => {
    document.title = `${name} — ${m.festival_name()}`;
  }, [name]);

  return (
    <PublicPage
      title={name}
      lead={edition ? pastEditionLead(edition) : undefined}
      errorFallbackText={m.past_edition_error()}
    >
      {edition ? (
        <PastEditionContent edition={edition} />
      ) : (
        <PastEditionStatus
          state={query.isPending ? "pending" : query.isError ? "error" : "not-found"}
        />
      )}
    </PublicPage>
  );
}
