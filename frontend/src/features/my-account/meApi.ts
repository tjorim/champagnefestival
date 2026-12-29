import {
  deleteMyAccount as deleteAccount,
  getCommunicationPreference as readCommunicationPreference,
  updateCommunicationPreference as savePreference,
} from "@/api-client/me";
import { bearer, publicTransport } from "@/lib/api/publicTransport";
import { m } from "@/paraglide/messages";
import { apiErrorFromResponse } from "@/lib/api/apiErrors";

export type CommunicationLanguage = "nl" | "fr" | "en";

export async function getCommunicationPreference(
  accessToken: string,
): Promise<CommunicationLanguage | null> {
  const data = await readCommunicationPreference({
    request: publicTransport(() => new Error(m.my_account_preference_error()), bearer(accessToken)),
  });
  return data.preferred_language === "nl" ||
    data.preferred_language === "fr" ||
    data.preferred_language === "en"
    ? data.preferred_language
    : null;
}

export async function updateCommunicationPreference(
  accessToken: string,
  preferredLanguage: CommunicationLanguage,
): Promise<void> {
  await savePreference(
    { preferred_language: preferredLanguage },
    {
      request: publicTransport(
        () => new Error(m.my_account_preference_error()),
        bearer(accessToken),
      ),
    },
  );
}

/** Delete the signed-in visitor's portal account (DELETE /api/me). */
export async function deleteMyAccount(accessToken: string): Promise<void> {
  await deleteAccount({
    request: publicTransport(
      (response) => apiErrorFromResponse(response, m.my_account_delete_error()),
      bearer(accessToken),
    ),
  });
}
