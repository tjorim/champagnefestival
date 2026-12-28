import { listOrganizations } from "@/api-client/organizations";
import type { Organization, OrganizationCreate } from "@/api-types";
import { m } from "@/paraglide/messages";
import { adminListTransport, adminRequest } from "./adminApi";

const JSON_HEADERS = { "Content-Type": "application/json" };

export async function fetchOrganizations(): Promise<Organization[]> {
  return listOrganizations({}, { request: adminListTransport(m.admin_api_load_organizations()) });
}

/**
 * Create (`id` null) or replace the editable fields of an organisation. The
 * server mints the id, so the id is never part of the body. Not retried: a
 * create is not retry safe (docs/retry-safety.md).
 */
export async function saveOrganization(
  id: number | null,
  body: OrganizationCreate,
): Promise<Organization> {
  const response =
    id === null
      ? await adminRequest(
          "/api/organizations",
          { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) },
          m.admin_api_create_organization(),
        )
      : await adminRequest(
          `/api/organizations/${id}`,
          { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify(body) },
          m.admin_api_update_organization(),
        );
  return response.json();
}

/**
 * Archive or restore an organisation without touching its other fields. Both are
 * convergent: repeating one changes nothing (docs/retry-safety.md).
 */
export async function setOrganizationArchived(
  id: number,
  archived: boolean,
): Promise<Organization> {
  const response = await adminRequest(
    `/api/organizations/${id}/${archived ? "archive" : "restore"}`,
    { method: "POST" },
    archived ? m.admin_api_archive_organization() : m.admin_api_restore_organization(),
  );
  return response.json();
}

export async function deleteOrganization(id: number): Promise<void> {
  await adminRequest(
    `/api/organizations/${id}`,
    { method: "DELETE" },
    m.admin_api_delete_organization(),
  );
}
