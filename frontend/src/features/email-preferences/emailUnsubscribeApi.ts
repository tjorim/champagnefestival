import {
  getUnsubscribeCategory as readUnsubscribeCategory,
  unsubscribeFromMail,
} from "@/api-client/member-mail";
import { publicTransport } from "@/lib/api/publicTransport";
import { m } from "@/paraglide/messages";
import { apiErrorFromResponse } from "@/lib/api/apiErrors";

/** The category a mailed unsubscribe link ends consent for (#1407). Changes nothing. */
export async function getUnsubscribeCategory(
  token: string,
  locale: string,
  signal?: AbortSignal,
): Promise<import("@/api-types").MemberMailUnsubscribeCategoryOut> {
  return readUnsubscribeCategory(
    { token, locale },
    {
      request: publicTransport((response) =>
        apiErrorFromResponse(response, m.email_unsubscribe_error()),
      ),
      signal,
    },
  );
}

/** End the consent the signed token names. Safe to repeat. */
export async function unsubscribeByToken(token: string): Promise<void> {
  await unsubscribeFromMail(
    { token },
    {
      request: publicTransport((response) =>
        apiErrorFromResponse(response, m.email_unsubscribe_error()),
      ),
    },
  );
}
