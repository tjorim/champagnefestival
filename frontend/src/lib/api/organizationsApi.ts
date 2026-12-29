import {
  archiveOrganization,
  createOrganization,
  deleteOrganization as deleteOrganizationOperation,
  listOrganizations,
  restoreOrganization,
  updateOrganization,
} from "@/api-client/organizations";
import type { Organization, OrganizationCreate } from "@/api-types";
import { m } from "@/paraglide/messages";
import { adminListTransport, adminTransport } from "./adminApi";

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
  return id === null
    ? createOrganization(body, {
        request: adminTransport(m.admin_api_create_organization()),
      })
    : updateOrganization(id, body, {
        request: adminTransport(m.admin_api_update_organization()),
      });
}

/**
 * Archive or restore an organisation without touching its other fields. Both are
 * convergent: repeating one changes nothing (docs/retry-safety.md).
 */
export async function setOrganizationArchived(
  id: number,
  archived: boolean,
): Promise<Organization> {
  return (archived ? archiveOrganization : restoreOrganization)(id, {
    request: adminTransport(
      archived ? m.admin_api_archive_organization() : m.admin_api_restore_organization(),
    ),
  });
}

export async function deleteOrganization(id: number): Promise<void> {
  await deleteOrganizationOperation(id, {
    request: adminTransport(m.admin_api_delete_organization()),
  });
}
