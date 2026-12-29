import * as pollOptions from "@/api-client/poll-options";
import * as pollQuestions from "@/api-client/poll-questions";
import type { Locale } from "@/paraglide/runtime";
import type { PollOptionOut, PollQuestionOut, PollQuestionUpdate } from "@/api-types";
import type { PollOrdersOut } from "@/api-types";
import { m } from "@/paraglide/messages";
import type { DietaryTag } from "../editions/dietaryTags";
import { type PollQuestionKind } from "../editions/pollKinds";
import { adminListTransport, adminTransport } from "./adminApi";

export const DIETARY_TAGS: readonly DietaryTag[] = [
  "vegetarian",
  "vegan",
  "gluten_free",
  "lactose_free",
  "contains_nuts",
];

export type { PollQuestionKind };

export type PollOption = PollOptionOut;

/** The editable text of an option; a blank French or English label is cleared. */
export interface PollOptionWrite {
  labelNl: string;
  labelFr: string;
  labelEn: string;
  dietaryTags: DietaryTag[];
}

export type PollQuestion = PollQuestionOut;

/** The editable texts of a question; a blank French or English text is cleared. */
export interface PollQuestionWrite {
  eventId?: string | null;
  titleNl: string;
  titleFr: string;
  titleEn: string;
  descriptionNl: string;
  descriptionFr: string;
  descriptionEn: string;
}

function pollOptionBody(write: PollOptionWrite) {
  return {
    label_nl: write.labelNl.trim(),
    label_fr: write.labelFr.trim() || null,
    label_en: write.labelEn.trim() || null,
    dietary_tags: write.dietaryTags,
  };
}

function pollQuestionBody(write: PollQuestionWrite): PollQuestionUpdate {
  return {
    ...(write.eventId === undefined ? {} : { event_id: write.eventId || null }),
    title_nl: write.titleNl.trim(),
    title_fr: write.titleFr.trim() || null,
    title_en: write.titleEn.trim() || null,
    description_nl: write.descriptionNl.trim() || null,
    description_fr: write.descriptionFr.trim() || null,
    description_en: write.descriptionEn.trim() || null,
  };
}

export async function fetchPollQuestions(editionId: string): Promise<PollQuestion[]> {
  return pollQuestions.listPollQuestions(
    { edition_id: editionId },
    { request: adminListTransport(m.admin_content_error_load()) },
  );
}

export async function createPollQuestion(
  payload: { editionId: string; kind: PollQuestionKind } & PollQuestionWrite,
): Promise<PollQuestion> {
  return pollQuestions.createPollQuestion(
    {
      edition_id: payload.editionId,
      kind: payload.kind,
      ...pollQuestionBody(payload),
    },
    { request: adminTransport(m.admin_content_error_save()) },
  );
}

export async function updatePollQuestion(
  questionId: string,
  write: PollQuestionWrite,
): Promise<PollQuestion> {
  return pollQuestions.updatePollQuestion(questionId, pollQuestionBody(write), {
    request: adminTransport(m.admin_content_error_save()),
  });
}

/** Set when a question closes (a past time closes it now); `null` reopens it. */
export async function setPollQuestionClosing(
  questionId: string,
  closesAt: string | null,
): Promise<PollQuestion> {
  return pollQuestions.updatePollQuestion(
    questionId,
    { closes_at: closesAt },
    { request: adminTransport(m.admin_content_error_save()) },
  );
}

/** Delete a question; `confirmAnswers` is required when volunteers already answered it. */
export async function deletePollQuestion(
  questionId: string,

  confirmAnswers = false,
  notify = true,
): Promise<void> {
  await pollQuestions.deletePollQuestion(
    questionId,
    { notify, confirm_answers: confirmAnswers || undefined },
    { request: adminTransport(m.admin_content_error_save()) },
  );
}

export async function reorderPollQuestions(
  editionId: string,
  orderedIds: string[],
): Promise<PollQuestion[]> {
  return pollQuestions.reorderPollQuestions(
    { edition_id: editionId, ordered_ids: orderedIds },
    { request: adminListTransport(m.admin_content_error_save()) },
  );
}

/** Copy the questions (with their options) of another edition; returns the questions created. */
export async function copyPollQuestions(
  fromEditionId: string,
  toEditionId: string,
): Promise<PollQuestion[]> {
  return pollQuestions.copyPollQuestions(
    { from_edition_id: fromEditionId, to_edition_id: toEditionId },
    { request: adminListTransport(m.admin_content_error_save()) },
  );
}

export async function createPollOption(
  payload: { questionId: string } & PollOptionWrite,
): Promise<PollOption> {
  return pollOptions.createPollOption(
    { question_id: payload.questionId, ...pollOptionBody(payload) },
    { request: adminTransport(m.admin_content_error_save()) },
  );
}

export async function updatePollOption(
  optionId: string,
  write: PollOptionWrite,
): Promise<PollOption> {
  return pollOptions.updatePollOption(optionId, pollOptionBody(write), {
    request: adminTransport(m.admin_content_error_save()),
  });
}

/** Delete an option; `confirmSelections` is required when volunteers already picked it. */
export async function deletePollOption(
  optionId: string,

  confirmSelections = false,
  notify = true,
): Promise<void> {
  await pollOptions.deletePollOption(
    optionId,
    { notify, confirm_selections: confirmSelections || undefined },
    { request: adminTransport(m.admin_content_error_save()) },
  );
}

export async function reorderPollOptions(
  questionId: string,
  orderedIds: string[],
): Promise<PollOption[]> {
  return pollOptions.reorderPollOptions(
    { question_id: questionId, ordered_ids: orderedIds },
    { request: adminListTransport(m.admin_content_error_save()) },
  );
}

/** A volunteer's answer to a yes/no question; `attending` null means not answered. */
export interface PollAttendance {
  attending: boolean | null;
  /** Everyone a yes stands for, the volunteer included. */
  people: number;
}

export type PollOrders = PollOrdersOut;

/**
 * Enter or correct one volunteer's answers (for example from an email): `quantities` replaces all their meal
 * picks for the edition, `attendance` their yes/no answers (a null answer leaves the question unanswered) and
 * `note` their dietary note (empty clears it). `confirmClosed` is required for a change to a closed question.
 */
export async function setVolunteerPollOrder(
  editionId: string,
  volunteerId: string,
  payload: {
    quantities: Record<string, number>;
    attendance: Record<string, PollAttendance>;
    choices: Record<string, string>;
    texts: Record<string, string>;
    ratings: Record<string, number>;
    note: string;
    confirmClosed: boolean;
  },
): Promise<void> {
  await pollQuestions.setVolunteerPollOrder(
    volunteerId,
    {
      selections: Object.entries(payload.quantities)
        .filter(([, quantity]) => quantity > 0)
        .map(([option_id, quantity]) => ({ option_id, quantity })),
      attendance: Object.entries(payload.attendance).flatMap(
        ([question_id, { attending, people }]) =>
          attending === null ? [] : [{ question_id, attending, people: attending ? people : 0 }],
      ),
      choices: Object.entries(payload.choices).map(([question_id, option_id]) => ({
        question_id,
        option_id,
      })),
      texts: Object.entries(payload.texts)
        .filter(([, text]) => text.trim())
        .map(([question_id, text]) => ({ question_id, text: text.trim() })),
      ratings: Object.entries(payload.ratings).map(([question_id, rating]) => ({
        question_id,
        rating,
      })),
      note: payload.note.trim(),
      confirm_closed: payload.confirmClosed,
    },
    { edition_id: editionId },
    { request: adminTransport(m.admin_content_error_save()) },
  );
}

export async function fetchPollOrders(editionId: string, locale: Locale): Promise<PollOrders> {
  return pollQuestions.listPollOrders(
    { edition_id: editionId, locale },
    { request: adminTransport(m.admin_content_error_load()) },
  );
}
