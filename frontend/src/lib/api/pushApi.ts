import {
  getVapidPublicKey as readVapidPublicKey,
  sendTestPush as sendTestPushOperation,
  subscribeToPush as subscribe,
  unsubscribeFromPush as unsubscribe,
} from "@/api-client/push";
import { publicTransport } from "@/lib/api/publicTransport";
import type { VapidPublicKeyOut, PushSubscriptionOut } from "@/api-types";
import { adminTransport } from "./adminApi";
import { m } from "@/paraglide/messages";
import { apiErrorFromResponse } from "./apiErrors";

export type VapidPublicKeyResponse = VapidPublicKeyOut;

function pushTransport() {
  return publicTransport((response) => apiErrorFromResponse(response, m.push_error_generic()));
}

export async function getVapidPublicKey(): Promise<VapidPublicKeyResponse> {
  return readVapidPublicKey({
    request: pushTransport(),
  });
}

export interface PushSubscribeInput {
  endpoint: string;
  p256dh: string;
  auth: string;
  locale: "nl" | "fr" | "en";
}

export type PushSubscriptionResult = PushSubscriptionOut;

export async function subscribeToPush(input: PushSubscribeInput): Promise<PushSubscriptionResult> {
  return subscribe(
    {
      endpoint: input.endpoint,
      keys: { p256dh: input.p256dh, auth: input.auth },
      locale: input.locale,
    },
    { request: pushTransport() },
  );
}

export async function unsubscribeFromPush(endpoint: string): Promise<void> {
  await unsubscribe({ endpoint }, { request: pushTransport() });
}

export async function sendTestPush(subscriptionId: string): Promise<void> {
  await sendTestPushOperation(
    { subscription_id: subscriptionId },
    { request: adminTransport(m.push_error_generic()) },
  );
}
