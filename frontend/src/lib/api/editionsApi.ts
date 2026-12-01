import type { Edition, EditionCreate, EditionLineupEntryIn } from "@/api-types";
import { m } from "@/paraglide/messages";
import { adminRequest } from "./adminApi";

export async function fetchEditions(): Promise<Edition[]> {
  const response = await adminRequest(
    "/api/editions?include_not_current=true",
    {},
    m.admin_api_load_editions(),
  );

  const data = (await response.json()) as Edition[];
  return Array.isArray(data) ? data : [];
}

export async function saveEdition(
  payload: {
    id: string;
    year: number;
    month: EditionCreate["month"];
    edition_type: Edition["edition_type"];
    venueId: string;
    /** Make this the current edition of its type (supersedes the previous one). */
    isCurrent: boolean;
    /** The lineup entries (organisation, role, sponsor level), in display order. */
    lineup: EditionLineupEntryIn[];
    /**
     * Omit to leave an existing co-organizer untouched; pass `null` to clear it.
     * The backend only acts on the field when it is present in the payload.
     */
    coOrganizerOrganizationId?: number | null;
  },

  initialId?: string,
): Promise<Edition> {
  const isEdit = Boolean(initialId);
  const response = await adminRequest(
    isEdit ? `/api/editions/${initialId}` : "/api/editions",
    {
      method: isEdit ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...(isEdit ? {} : { id: payload.id }),
        year: payload.year,
        month: payload.month,
        venue_id: payload.venueId,
        edition_type: payload.edition_type,
        is_current: payload.isCurrent,
        // Always send `lineup` explicitly (even `[]` for off-festival editions) so the
        // backend receives an intentional instruction rather than treating the omitted
        // field as "leave the existing lineup alone".
        lineup: payload.edition_type === "festival" ? payload.lineup : [],
        // Independent of the lineup: any edition type may name a co-organizer.
        ...(payload.coOrganizerOrganizationId === undefined
          ? {}
          : { co_organizer_organization_id: payload.coOrganizerOrganizationId }),
      }),
    },
    isEdit ? m.admin_api_update_edition() : m.admin_api_create_edition(),
  );

  return (await response.json()) as Edition;
}

/**
 * Publish or unpublish an edition in the public archive of previous editions (#1803). An absolute
 * value on a named row, so repeating it after an ambiguous failure reaches the same state;
 * `docs/retry-safety.md` lists it. It only shows once the edition has ended and is not current.
 */
export async function setEditionPublished(editionId: string, published: boolean): Promise<Edition> {
  const response = await adminRequest(
    `/api/editions/${encodeURIComponent(editionId)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ published }),
    },
    m.admin_api_update_edition(),
  );
  return (await response.json()) as Edition;
}

export async function deleteEditionById(editionId: string): Promise<string> {
  await adminRequest(
    `/api/editions/${editionId}`,
    { method: "DELETE" },
    m.admin_content_error_save(),
  );
  return editionId;
}

export type EditionArtworkSlot = "flyer" | "hero" | "share";

/**
 * Publish a flyer, hero photo or sharing image for an edition (#1224). Multipart,
 * so the browser sets the boundary header; live immediately. Not retried: after an
 * ambiguous failure, reload the edition before uploading again.
 */
export async function uploadEditionArtwork(
  editionId: string,
  slot: EditionArtworkSlot,
  file: File,
): Promise<Edition> {
  const body = new FormData();
  body.append("file", file);
  const response = await adminRequest(
    `/api/editions/${encodeURIComponent(editionId)}/artwork/${slot}`,
    { method: "POST", body },
    m.admin_edition_artwork_error(),
  );
  return (await response.json()) as Edition;
}

/** Empty an artwork slot so the site falls back to its static image. Clearing an empty slot is harmless. */
export async function clearEditionArtwork(
  editionId: string,
  slot: EditionArtworkSlot,
): Promise<Edition> {
  const response = await adminRequest(
    `/api/editions/${encodeURIComponent(editionId)}/artwork/${slot}`,
    { method: "DELETE" },
    m.admin_edition_artwork_error(),
  );
  return (await response.json()) as Edition;
}
