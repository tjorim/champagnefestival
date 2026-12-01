import { useMemo, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { PublicField, PublicLabel, PublicOption, PublicSelect } from "@/components/PublicFields";
import { LogoImage } from "@/features/site/LogoImage";
import { ArchiveColumn } from "@/features/past-editions/ArchiveColumn";
import { pastEditionPath } from "@/lib/editions/pastEditionPath";
import { pastEditionName } from "@/lib/editions/pastEditionName";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import type { ParticipantAppearanceOut, ParticipantEditionOut, ParticipantOut } from "@/api-types";
import { useParticipants } from "./useParticipants";

const ALL = "all";

type RoleFilter = typeof ALL | ParticipantAppearanceOut["role"];

/** A website is linked only when it is a web address; the API already drops anything else. */
function webAddress(website: string): string | null {
  return /^https?:\/\//i.test(website) ? website : null;
}

/** "Producer", "Main sponsor", "Partner": the lineup entry's role and, for a sponsor, its level. */
export function appearanceRoleLabel(appearance: ParticipantAppearanceOut): string {
  switch (appearance.sponsor_tier ?? appearance.role) {
    case "producer":
      return m.participants_role_producer();
    case "main":
      return m.participants_role_main();
    case "partner":
      return m.participants_role_partner();
    case "supporter":
      return m.participants_role_supporter();
    default:
      return m.participants_role_sponsor();
  }
}

function matches(appearance: ParticipantAppearanceOut, role: RoleFilter, edition: string) {
  return (
    (role === ALL || appearance.role === role) &&
    (edition === ALL || appearance.edition_id === edition)
  );
}

function ParticipantCard({
  participant,
  appearances,
  editions,
}: {
  participant: ParticipantOut;
  appearances: ParticipantAppearanceOut[];
  editions: Map<string, ParticipantEditionOut>;
}) {
  const locale = getLocale();
  const website = webAddress(participant.website);
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-border p-4">
      <div className="flex items-center gap-4">
        {participant.image && (
          <div className="flex h-16 w-24 shrink-0 items-center justify-center overflow-hidden rounded-sm bg-white p-1">
            <LogoImage
              item={{ id: participant.id, name: participant.name, image: participant.image }}
              className="size-full object-contain"
            />
          </div>
        )}
        <h2 className="m-0 text-xl font-semibold text-highlight wrap-break-word">
          {participant.name}
        </h2>
      </div>
      {participant.description && (
        <p className="m-0 text-subtle wrap-break-word">{participant.description}</p>
      )}
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {appearances.map((appearance) => {
          const edition = editions.get(appearance.edition_id);
          if (!edition) return null;
          return (
            <li key={`${appearance.edition_id}-${appearance.role}`}>
              <a href={pastEditionPath(edition.id, locale)}>{pastEditionName(edition, locale)}</a>
              <span className="text-subtle"> — {appearanceRoleLabel(appearance)}</span>
            </li>
          );
        })}
      </ul>
      {website && (
        <p className="m-0">
          <a
            href={website}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={m.participants_website_label({ name: participant.name })}
          >
            {m.participants_website()}
          </a>
        </p>
      )}
    </li>
  );
}

/**
 * The producers and sponsors of the previous editions (#1804), filterable by role and edition. The
 * role and level of each line come from the edition's lineup entry. Read-only: no registration.
 */
export default function ParticipantsPage() {
  const query = useParticipants();
  const [role, setRole] = useState<RoleFilter>(ALL);
  const [edition, setEdition] = useState<string>(ALL);
  const locale = getLocale();

  const overview = query.data;
  const editions = useMemo(
    () => new Map((overview?.editions ?? []).map((item) => [item.id, item])),
    [overview],
  );
  const visible = useMemo(() => {
    const result: { participant: ParticipantOut; appearances: ParticipantAppearanceOut[] }[] = [];
    for (const participant of overview?.participants ?? []) {
      const appearances = participant.appearances.filter((a) => matches(a, role, edition));
      if (appearances.length > 0) result.push({ participant, appearances });
    }
    return result;
  }, [overview, role, edition]);

  const filtered = role !== ALL || edition !== ALL;
  const total = overview?.participants.length ?? 0;

  return (
    <ArchiveColumn>
      {query.isPending && (
        <div className="py-12 text-center">
          <Spinner role="status" aria-label={m.ui_loading()} />
        </div>
      )}
      {query.isError && <Alert variant="danger">{m.participants_error()}</Alert>}
      {query.isSuccess && total === 0 && <p className="text-subtle">{m.participants_empty()}</p>}
      {total > 0 && (
        <>
          <div className="mb-6 flex flex-wrap items-end gap-4">
            <PublicField controlId="participants-role" className="w-full site-sm:w-56">
              <PublicLabel>{m.participants_filter_role()}</PublicLabel>
              <PublicSelect value={role} onValueChange={(value) => setRole(value as RoleFilter)}>
                <PublicOption value={ALL}>{m.participants_filter_all_roles()}</PublicOption>
                <PublicOption value="producer">{m.participants_filter_producers()}</PublicOption>
                <PublicOption value="sponsor">{m.participants_filter_sponsors()}</PublicOption>
              </PublicSelect>
            </PublicField>
            <PublicField controlId="participants-edition" className="w-full site-sm:w-72">
              <PublicLabel>{m.participants_filter_edition()}</PublicLabel>
              <PublicSelect value={edition} onValueChange={setEdition}>
                <PublicOption value={ALL}>{m.participants_filter_all_editions()}</PublicOption>
                {(overview?.editions ?? []).map((item) => (
                  <PublicOption key={item.id} value={item.id}>
                    {pastEditionName(item, locale)}
                  </PublicOption>
                ))}
              </PublicSelect>
            </PublicField>
            {filtered && (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setRole(ALL);
                  setEdition(ALL);
                }}
              >
                {m.participants_filter_clear()}
              </Button>
            )}
          </div>
          <p className="text-subtle" role="status">
            {m.participants_results({ count: visible.length })}
          </p>
          {visible.length === 0 ? (
            <p>{m.participants_no_match()}</p>
          ) : (
            <ul className="m-0 grid list-none grid-cols-1 gap-4 p-0 site-md:grid-cols-2">
              {visible.map(({ participant, appearances }) => (
                <ParticipantCard
                  key={participant.id}
                  participant={participant}
                  appearances={appearances}
                  editions={editions}
                />
              ))}
            </ul>
          )}
        </>
      )}
    </ArchiveColumn>
  );
}
