import type { ParticipantsOut } from "@/api-types";

/**
 * The producers and sponsors of the public previous editions (#1804), with their descriptions in
 * `locale`. Empty while no previous edition is public.
 */
export async function fetchParticipants(locale: string): Promise<ParticipantsOut> {
  const response = await fetch(`/api/editions/participants?locale=${encodeURIComponent(locale)}`);
  if (!response.ok) throw new Error(`Failed to load the participants: ${response.status}`);
  return (await response.json()) as ParticipantsOut;
}
