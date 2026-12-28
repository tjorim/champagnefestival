import { listParticipants } from "@/api-client/editions";
import { failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { ParticipantsOut } from "@/api-types";

/**
 * The producers and sponsors of the public previous editions (#1804), with their descriptions in
 * `locale`. Empty while no previous edition is public.
 */
export async function fetchParticipants(locale: Locale): Promise<ParticipantsOut> {
  return listParticipants(
    { locale },
    { request: publicTransport(failedToLoad("the participants")) },
  );
}
