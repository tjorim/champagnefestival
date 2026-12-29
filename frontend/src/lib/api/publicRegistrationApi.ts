import { submitWaitlistEntry as joinWaitlist } from "@/api-client/waitlist";
import { createRegistration } from "@/api-client/registrations";
import { lookupCheckIn, checkInRegistration } from "@/api-client/check-in";
import {
  listClaimableRegistrations,
  listMyRegistrations,
  claimVerifiedEmailRegistrations as claimRegistrations,
  requestRegistrationChange,
} from "@/api-client/me";
import {
  getVisitorSessionStatus as readVisitorSessionStatus,
  redeemVisitorMagicLink as redeemMagicLink,
  requestVisitorMagicLink as requestMagicLink,
  signOutVisitorSession as signOutSession,
} from "@/api-client/visitor-sessions";
import { bearer, failedToLoad, publicTransport, ResponseError } from "@/lib/api/publicTransport";
import { getStoredAccessToken } from "@/config/oidc";
import type {
  CheckInGuestOut,
  CheckInOut,
  RegistrationGuestOut,
  OrderItemOut,
  VisitorSessionStatus as ApiVisitorSessionStatus,
} from "@/api-types";
import { apiErrorFromResponse, apiErrorMessage } from "./apiErrors";
import { orderAnswersBody } from "../editions/orderQuestions";
import { m } from "@/paraglide/messages";
import type { PaymentStatus, RegistrationFormData, RegistrationStatus } from "@/types/registration";

export type CheckInData = CheckInGuestOut;

export class CheckInError extends Error {
  code: "not_found" | "invalid_token" | "request_failed";

  constructor(code: "not_found" | "invalid_token" | "request_failed", message: string) {
    super(message);
    this.code = code;
  }
}

async function checkInError(response: Response): Promise<CheckInError> {
  if (response.status === 401) return new CheckInError("invalid_token", m.checkin_invalid_token());
  return new CheckInError(
    "request_failed",
    apiErrorMessage(await apiErrorFromResponse(response, m.checkin_error()), m.checkin_error()),
  );
}

async function checkInLookupError(response: Response): Promise<CheckInError> {
  if (response.status === 404) return new CheckInError("not_found", m.checkin_not_found());
  return checkInError(response);
}

export async function fetchCheckInRegistration(
  registrationId: string,
  checkInToken: string,
): Promise<CheckInData> {
  return lookupCheckIn(
    registrationId,
    { token: checkInToken },
    { request: publicTransport(checkInLookupError) },
  );
}

export async function submitCheckIn(
  registrationId: string,
  checkInToken: string,
): Promise<CheckInOut> {
  return checkInRegistration(
    registrationId,
    { token: checkInToken, issue_strap: false },
    { request: publicTransport(checkInError) },
  );
}

export type GuestRegistration = RegistrationGuestOut;
type GuestRegistrationResponse = RegistrationGuestOut;
type GuestOrderItemResponse = OrderItemOut;

export type RegistrationLookupRequestAcceptedResponse =
  import("@/api-types").RegistrationLookupRequestAccepted;

export class RegistrationLookupError extends Error {
  code: "invalid_email" | "invalid_token" | "request_failed";

  constructor(code: "invalid_email" | "invalid_token" | "request_failed", message: string) {
    super(message);
    this.code = code;
  }
}

export function isRegistrationLookupError(error: unknown): error is RegistrationLookupError {
  return error instanceof RegistrationLookupError;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isRegistrationStatus(value: unknown): value is RegistrationStatus {
  return value === "pending" || value === "confirmed" || value === "cancelled";
}

function isPaymentStatus(value: unknown): value is PaymentStatus {
  return value === "unpaid" || value === "partial" || value === "paid";
}

function isGuestOrderItemResponse(value: unknown): value is GuestOrderItemResponse {
  return (
    isRecord(value) &&
    typeof value.product_id === "string" &&
    typeof value.name === "string" &&
    typeof value.quantity === "number" &&
    (value.delivered_quantity === undefined ||
      value.delivered_quantity === null ||
      typeof value.delivered_quantity === "number") &&
    typeof value.price === "number" &&
    typeof value.category === "string" &&
    typeof value.delivered === "boolean"
  );
}

function isGuestRegistrationResponse(value: unknown): value is GuestRegistrationResponse {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.event_title === "string" &&
    (value.event_date === undefined ||
      value.event_date === null ||
      typeof value.event_date === "string") &&
    typeof value.check_in_token === "string" &&
    typeof value.guest_count === "number" &&
    isRegistrationStatus(value.status) &&
    isPaymentStatus(value.payment_status) &&
    typeof value.checked_in === "boolean" &&
    (value.checked_in_at === undefined ||
      value.checked_in_at === null ||
      typeof value.checked_in_at === "string") &&
    typeof value.strap_issued === "boolean" &&
    typeof value.created_at === "string" &&
    Array.isArray(value.order_items) &&
    value.order_items.every(isGuestOrderItemResponse)
  );
}

function parseGuestRegistrationsResponse(value: unknown): GuestRegistrationResponse[] {
  if (!Array.isArray(value) || !value.every(isGuestRegistrationResponse)) {
    throw new Error("Invalid guest registrations response.");
  }
  return value;
}

function parseRegistrationLookupRequestAccepted(
  value: unknown,
): RegistrationLookupRequestAcceptedResponse {
  if (
    !isRecord(value) ||
    typeof value.ok !== "boolean" ||
    value.delivery_mode !== "email" ||
    typeof value.expires_in_minutes !== "number"
  ) {
    throw new Error("Invalid registration lookup request response.");
  }
  return value as RegistrationLookupRequestAcceptedResponse;
}

function registrationLookupError({ status }: Response): RegistrationLookupError {
  return status === 401
    ? new RegistrationLookupError("invalid_token", m.my_registrations_invalid_token())
    : new RegistrationLookupError("request_failed", m.my_registrations_error());
}

export async function fetchOwnedRegistrations(accessToken: string): Promise<GuestRegistration[]> {
  return parseGuestRegistrationsResponse(
    await listMyRegistrations({
      request: publicTransport(registrationLookupError, bearer(accessToken)),
    }),
  );
}

/** Preview registrations under the caller's own verified email — read-only,
 * nothing is linked (#1044). Empty when the account has no verified email
 * on file, which is not an error. */
export async function fetchClaimableRegistrations(
  accessToken: string,
): Promise<GuestRegistration[]> {
  return parseGuestRegistrationsResponse(
    await listClaimableRegistrations({
      request: publicTransport(registrationLookupError, bearer(accessToken)),
    }),
  );
}

/** Link the registrations previewed by `fetchClaimableRegistrations` — only
 * called after the caller explicitly confirms it's them. */
export async function claimVerifiedEmailRegistrations(
  accessToken: string,
): Promise<GuestRegistration[]> {
  return parseGuestRegistrationsResponse(
    await claimRegistrations({
      request: publicTransport(registrationLookupError, bearer(accessToken)),
    }),
  );
}

export async function requestBookingChange(
  registrationId: string,
  requestType: "change" | "cancellation",
  details: string,
  submissionId: string,
  accessToken?: string | null,
): Promise<void> {
  await requestRegistrationChange(
    registrationId,
    { submission_id: submissionId, request_type: requestType, details },
    {
      request: publicTransport(
        () => new Error(m.my_registrations_request_change_error()),
        bearer(accessToken),
      ),
    },
  );
}

// --- Passwordless visitor "My orders" session (#953) -----------------------
//
// Distinct from the request/access pair above: redeeming a magic link here
// establishes a persistent HttpOnly-cookie session instead of a one-shot
// read, so a visitor can check back days or weeks later without a fresh
// email. No Authorization header and no explicit `credentials` option is
// needed on any of these — frontend and API are same-origin (in dev via the
// Vite proxy, in production per DEPLOYMENT.md), and fetch's default
// "same-origin" credentials mode already sends and stores cookies for
// same-origin requests.

export async function requestVisitorMagicLink(
  email: string,
): Promise<RegistrationLookupRequestAcceptedResponse> {
  return parseRegistrationLookupRequestAccepted(
    await requestMagicLink(
      { email },
      {
        request: publicTransport(({ status }) =>
          status === 422
            ? new RegistrationLookupError("invalid_email", m.my_registrations_invalid_email())
            : new RegistrationLookupError("request_failed", m.my_registrations_error()),
        ),
      },
    ),
  );
}

export async function redeemVisitorMagicLink(token: string): Promise<GuestRegistration[]> {
  return parseGuestRegistrationsResponse(
    await redeemMagicLink({ token }, { request: publicTransport(registrationLookupError) }),
  );
}

export async function fetchOwnedRegistrationsViaSession(): Promise<GuestRegistration[]> {
  return parseGuestRegistrationsResponse(
    await listMyRegistrations({ request: publicTransport(registrationLookupError) }),
  );
}

export type VisitorSessionStatus = ApiVisitorSessionStatus;

export async function getVisitorSessionStatus(): Promise<VisitorSessionStatus> {
  try {
    return await readVisitorSessionStatus({
      request: publicTransport(failedToLoad("the visitor session")),
    });
  } catch (error) {
    // A refused read means "not signed in"; a lost connection stays an error.
    if (error instanceof ResponseError) return { authenticated: false, expires_at: null };
    throw error;
  }
}

export async function signOutVisitorSession(): Promise<void> {
  // The caller must not clear local "signed in" state on a failed sign-out
  // — the server session and cookie are still valid, and showing the sign-in
  // form anyway would be misleading (PR #1012 review).
  await signOutSession({
    request: publicTransport(
      () => new RegistrationLookupError("request_failed", m.my_registrations_error()),
    ),
  });
}

/**
 * Headers for a public form. A signed-in administrator's token goes along, because the server
 * refuses these forms to everyone else during maintenance.
 */
export function publicFormHeaders(): Record<string, string> {
  return bearer(getStoredAccessToken());
}

export class RegistrationSubmitError extends Error {
  constructor(message: string) {
    super(message);
  }
}

function submitError(fallback: string) {
  return async (response: Response) =>
    new RegistrationSubmitError(
      apiErrorMessage(await apiErrorFromResponse(response, fallback), fallback),
    );
}

export async function submitRegistration(
  payload: RegistrationFormData,
  accessToken?: string | null,
): Promise<import("@/api-types").RegistrationPublicOut> {
  if (!navigator.onLine) throw new RegistrationSubmitError(m.public_offline_write());
  const data = await createRegistration(
    {
      name: payload.name,
      email: payload.email,
      phone: payload.phone,
      preferred_language: payload.preferredLanguage,
      event_id: payload.eventId,
      guest_count: payload.guestCount,
      // The server resolves name/price/category from the event's real products —
      // see OrderItemRequest in the backend schema — so only these two are sent.
      order_items: payload.orderItems.map((order) => ({
        product_id: order.product_id,
        quantity: order.quantity,
      })),
      notes: payload.notes,
      ...(payload.orderAnswers ? { order_answers: orderAnswersBody(payload.orderAnswers) } : {}),
      new_editions_opt_in: payload.newEditionsOptIn,
      honeypot: payload.honeypot ?? "",
      form_start_time: payload.formStartTime,
    },
    { request: publicTransport(submitError(m.registration_error()), bearer(accessToken)) },
  );
  if (typeof data.id !== "string") throw new RegistrationSubmitError(m.registration_error());
  return data;
}

export interface WaitlistJoinPayload {
  productId: string;
  name: string;
  email: string;
  phone: string;
  guestCount: number;
  notes: string;
}

/** Ask to be contacted if a sold-out product frees up (POST /api/waitlist). */
export async function submitWaitlistEntry(
  payload: WaitlistJoinPayload,
  submissionId: string,
): Promise<void> {
  if (!navigator.onLine) throw new RegistrationSubmitError(m.public_offline_write());
  await joinWaitlist(
    {
      submission_id: submissionId,
      product_id: payload.productId,
      name: payload.name,
      email: payload.email,
      phone: payload.phone || null,
      guest_count: payload.guestCount,
      notes: payload.notes,
    },
    { request: publicTransport(submitError(m.registration_waitlist_error()), publicFormHeaders()) },
  );
}
