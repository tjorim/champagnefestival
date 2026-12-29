import {
  checkInRegistrationAsVolunteer,
  searchRegistrations,
  updateVolunteerRegistration as updateRegistration,
} from "@/api-client/volunteer";
import type { CheckInOut, VolunteerRegistrationUpdate } from "@/api-types";
import { m } from "@/paraglide/messages";
import { adminListTransport, adminTransport } from "@/lib/api/adminApi";
import type { CheckInData } from "@/lib/api/publicRegistrationApi";

export async function searchVolunteerRegistrations(
  query: string,
  authHeaders: () => Record<string, string>,
  signal?: AbortSignal,
): Promise<CheckInData[]> {
  return searchRegistrations(
    { q: query, limit: 10 },
    { request: adminListTransport(m.checkin_search_error(), authHeaders()), signal },
  );
}

export async function submitVolunteerCheckIn(
  registrationId: string,
  authHeaders: () => Record<string, string>,
): Promise<CheckInOut> {
  return checkInRegistrationAsVolunteer(
    registrationId,
    { issue_strap: false },
    { request: adminTransport(m.checkin_error(), authHeaders()) },
  );
}

export async function updateVolunteerRegistration(
  registrationId: string,
  payload: { order_items?: CheckInData["order_items"]; strap_issued?: boolean },
  authHeaders: () => Record<string, string>,
): Promise<CheckInData> {
  const body: VolunteerRegistrationUpdate = {};
  if (payload.order_items) {
    body.order_items = payload.order_items.map((order) => ({
      product_id: order.product_id,
      delivered_quantity: order.delivered_quantity,
    }));
  }
  if (payload.strap_issued !== undefined) {
    body.strap_issued = payload.strap_issued;
  }

  return updateRegistration(registrationId, body, {
    request: adminTransport(m.admin_error_update_registration(), authHeaders()),
  });
}
