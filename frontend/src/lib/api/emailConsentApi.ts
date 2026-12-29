import { confirmEmailConsent as confirmConsent } from "@/api-client/email-consents";
import {
  getEmailPreferences as readEmailPreferences,
  updateEmailPreferences as saveEmailPreferences,
} from "@/api-client/me";
import { bearer, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { EmailPreferenceOut, EmailPreferencesOut } from "@/api-types";
import { m } from "@/paraglide/messages";
import { apiErrorFromResponse } from "./apiErrors";

export type EmailPreference = EmailPreferenceOut;

export type EmailPreferences = EmailPreferencesOut;

export async function getEmailPreferences(
  accessToken: string | null | undefined,
  locale: Locale,
  signal?: AbortSignal,
): Promise<EmailPreferences> {
  // An OIDC bearer token, or without one the emailed-link session cookie, authenticates this.
  return readEmailPreferences(
    { locale },
    {
      request: publicTransport(
        (response) => apiErrorFromResponse(response, m.email_preferences_load_error()),
        bearer(accessToken),
      ),
      signal,
    },
  );
}

/** Absolute state per listed category; the others are left as they are. Safe to repeat. */
export async function updateEmailPreferences(
  accessToken: string | null | undefined,
  consents: Record<string, boolean>,
  locale: Locale,
): Promise<EmailPreferences> {
  return saveEmailPreferences(
    { consents },
    { locale },
    {
      request: publicTransport(
        (response) => apiErrorFromResponse(response, m.email_preferences_save_error()),
        bearer(accessToken),
      ),
    },
  );
}

/** Activate the consent behind an emailed confirmation link. The link works once. */
export async function confirmEmailConsent(
  token: string,
  locale: Locale,
): Promise<import("@/api-types").EmailConsentConfirmedOut> {
  return confirmConsent(
    { token, locale },
    {
      request: publicTransport((response) =>
        apiErrorFromResponse(response, m.email_consent_confirm_error()),
      ),
    },
  );
}
