import {
  getMyPoll as readMyPoll,
  getMyVolunteerIdentity as readMyVolunteerIdentity,
  answerMyPollQuestion,
  correctMyEidDocumentNumber,
  registerMyVolunteerIdentity as registerIdentity,
  saveMyPollNote as savePollNote,
} from "@/api-client/me";
import { bearer, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type {
  VolunteerIdentityOut,
  VolunteerPollOptionOut,
  VolunteerPollQuestionOut,
  VolunteerPollOut,
} from "@/api-types";
import { m } from "@/paraglide/messages";
import { apiErrorFromResponse } from "./apiErrors";

export type MyVolunteerIdentity = VolunteerIdentityOut;

/** Fetch the signed-in volunteer's own linked identity (GET /api/me/volunteer). */
export async function getMyVolunteerIdentity(accessToken: string): Promise<MyVolunteerIdentity> {
  return readMyVolunteerIdentity({
    request: publicTransport(() => new Error(m.my_eid_load_error()), bearer(accessToken)),
  });
}

/**
 * Create the signed-in volunteer's own record (POST /api/me/volunteer/register).
 * Idempotent once linked — a repeat just returns the existing identity.
 */
export async function registerMyVolunteerIdentity(
  accessToken: string,
  params: { name: string; nationalRegisterNumber: string; eidDocumentNumber: string },
): Promise<MyVolunteerIdentity> {
  return registerIdentity(
    {
      name: params.name,
      national_register_number: params.nationalRegisterNumber,
      eid_document_number: params.eidDocumentNumber,
    },
    {
      request: publicTransport(
        (response) => apiErrorFromResponse(response, m.my_eid_register_error()),
        bearer(accessToken),
      ),
    },
  );
}

/**
 * Update the signed-in volunteer's own eID document number directly
 * (POST /api/me/volunteer/eid-correction). Checksum-validated server-side,
 * same trust model as registration — see docs/decisions/1006-volunteer-identity-self-service.md.
 */
export async function updateMyEidDocumentNumber(
  accessToken: string,
  eidDocumentNumber: string,
): Promise<MyVolunteerIdentity> {
  return correctMyEidDocumentNumber(
    { eid_document_number: eidDocumentNumber },
    {
      request: publicTransport(
        (response) => apiErrorFromResponse(response, m.my_eid_correction_error()),
        bearer(accessToken),
      ),
    },
  );
}

export type PollOption = VolunteerPollOptionOut;

/** The most of one option a volunteer can ask for (the server enforces the same limit). */
export const MAX_POLL_QUANTITY = 20;

/** The most people one "yes" can stand for, the volunteer included (the server enforces the same limit). */
export const MAX_POLL_PEOPLE = 10;

/** Quantity per option id; an option with none is absent. */
type MyPollSelections = Record<string, number>;

export type MyPollQuestion = VolunteerPollQuestionOut;

export type MyPoll = VolunteerPollOut;

function savePollTransport(accessToken: string) {
  return publicTransport(
    (response) => apiErrorFromResponse(response, m.my_poll_save_error()),
    bearer(accessToken),
  );
}

/** Fetch the active edition's poll questions (in `locale`) and what this volunteer answered. */
export function getMyPoll(accessToken: string, locale: Locale): Promise<MyPoll> {
  return readMyPoll(
    { locale },
    {
      request: publicTransport(
        (response) => apiErrorFromResponse(response, m.my_poll_load_error()),
        bearer(accessToken),
      ),
    },
  );
}

/** Replace the volunteer's picks for one meals question; an option with no quantity is dropped. */
export function answerMyMealsQuestion(
  accessToken: string,
  locale: Locale,
  questionId: string,
  selections: MyPollSelections,
): Promise<MyPoll> {
  return answerMyPollQuestion(
    questionId,
    {
      selections: Object.entries(selections)
        .filter(([, quantity]) => quantity > 0)
        .map(([option_id, quantity]) => ({ option_id, quantity })),
    },
    { locale },
    { request: savePollTransport(accessToken) },
  );
}

/** Answer a yes/no question; `people` counts everyone a yes stands for, the volunteer included. */
export function answerMyYesNoQuestion(
  accessToken: string,
  locale: Locale,
  questionId: string,
  attending: boolean,
  people: number,
): Promise<MyPoll> {
  return answerMyPollQuestion(
    questionId,
    {
      attending,
      ...(attending ? { people } : {}),
    },
    { locale },
    { request: savePollTransport(accessToken) },
  );
}

/** Save the volunteer's dietary note for the meals (empty clears it). */
export function saveMyPollNote(accessToken: string, locale: Locale, note: string): Promise<MyPoll> {
  return savePollNote({ note }, { locale }, { request: savePollTransport(accessToken) });
}

/** Replace or clear one typed scalar answer. */
export function answerMyScalarQuestion(
  accessToken: string,
  locale: Locale,
  questionId: string,
  answer: { option_id: string | null } | { text: string | null } | { rating: number | null },
): Promise<MyPoll> {
  return answerMyPollQuestion(
    questionId,
    answer,
    { locale },
    { request: savePollTransport(accessToken) },
  );
}
