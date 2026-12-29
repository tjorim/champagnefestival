import { listPeople, listPeopleByEmail } from "@/api-client/people";
import { listVolunteers } from "@/api-client/volunteers";
import type { Person, PersonListEnvelope, VolunteerListEnvelope } from "@/api-types";
import { adminTransport } from "../api/adminApi";
import { m } from "@/paraglide/messages";

export interface PeopleListParams {
  page: number;
  limit: number;
  q?: string;
  sort?: "name" | "email" | "created" | "updated" | "registration_count" | "last_attended";
  sort_dir?: "asc" | "desc";
  role?: string;
  active?: boolean;
  reward_due?: boolean;
}

export type PeoplePage = Omit<PersonListEnvelope, "items"> & { items: Person[] };

/** Only the list contract is accepted: unsupported predicates must not be ignored. */
function rejectUnsupportedParams(params: PeopleListParams): void {
  const allowed = ["page", "limit", "q", "sort", "sort_dir", "role", "active", "reward_due"];
  for (const key of Object.keys(params)) {
    if (!allowed.includes(key)) throw new Error(`Unsupported people list parameter: ${key}`);
  }
}

export function peopleListSearchParams(params: PeopleListParams): URLSearchParams {
  rejectUnsupportedParams(params);
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) search.set(key, String(value));
  }
  return search;
}

export async function fetchPeoplePage(
  params: PeopleListParams,
  signal: AbortSignal,
): Promise<PeoplePage> {
  rejectUnsupportedParams(params);
  const options = { request: adminTransport(m.admin_error_load_data()), signal };
  let payload: PersonListEnvelope | VolunteerListEnvelope;
  if (params.role === "volunteer") {
    // Volunteers use their own endpoint so help periods belong to this bounded page.
    const { role: _role, sort, ...rest } = params;
    if (sort === "email" || sort === "registration_count" || sort === "last_attended") {
      throw new Error(`Unsupported volunteer sort: ${sort}`);
    }
    payload = await listVolunteers({ ...rest, sort }, options);
  } else {
    payload = await listPeople(params, options);
  }
  signal.throwIfAborted();
  if (
    !Array.isArray(payload.items) ||
    !Number.isInteger(payload.total) ||
    !Number.isInteger(payload.page) ||
    !Number.isInteger(payload.limit)
  ) {
    throw new Error("Invalid people page: expected {items, total, page, limit}.");
  }
  return payload;
}

export type PeopleCountParams = Pick<PeopleListParams, "q" | "role" | "active" | "reward_due">;

export async function fetchPeopleByEmail(
  email: string,
  excludePersonId: string,
  signal: AbortSignal,
): Promise<PeoplePage> {
  const page = await listPeopleByEmail(
    { email, exclude_person_id: excludePersonId, limit: 100, page: 1 },
    { request: adminTransport(m.admin_error_load_data()), signal },
  );
  signal.throwIfAborted();
  return page;
}
