import { createEvent, deleteEvent, listEvents, updateEvent } from "@/api-client/events";
import type { Event, EventCreate } from "@/api-types";
import { m } from "@/paraglide/messages";
import { type EventFormData } from "@/types/event";
import { adminListTransport, adminTransport } from "./adminApi";

function datetimeLocalToIso(value: string): string {
  return new Date(value).toISOString();
}

export async function fetchEditionEvents(editionId: string): Promise<Event[]> {
  return listEvents(
    { edition_id: editionId },
    { request: adminListTransport(m.admin_content_error_load()) },
  );
}

export function eventTextBody(formData: EventFormData) {
  const text = (value: string) => value.trim() || null;
  return {
    title_nl: text(formData.title_nl),
    title_fr: text(formData.title_fr),
    title_en: text(formData.title_en),
    description_nl: text(formData.description_nl),
    description_fr: text(formData.description_fr),
    description_en: text(formData.description_en),
  };
}

export async function saveEditionEvent(payload: {
  editionId: string;
  editingEventId?: string;
  formData: EventFormData;
}): Promise<Event> {
  const body = {
    edition_id: payload.editionId,
    ...eventTextBody(payload.formData),
    date: payload.formData.date,
    start_time: payload.formData.start_time,
    end_time: payload.formData.end_time || null,
    category: payload.formData.category,
    volunteers_only: payload.formData.volunteers_only ?? false,
    members_only: payload.formData.members_only ?? false,
    registration_required: payload.formData.registration_required,
    registrations_open_from:
      payload.formData.registration_required && payload.formData.registrations_open_from
        ? datetimeLocalToIso(payload.formData.registrations_open_from)
        : null,
    registrations_close_at:
      payload.formData.registration_required && payload.formData.registrations_close_at
        ? datetimeLocalToIso(payload.formData.registrations_close_at)
        : null,
    published: payload.formData.published,
  } satisfies EventCreate;
  const options = { request: adminTransport(m.admin_content_error_save()) };
  return payload.editingEventId
    ? updateEvent(payload.editingEventId, body, options)
    : createEvent(body, options);
}

/**
 * Publish or unpublish an event (#1816). An absolute value on a named row, so repeating it after
 * an ambiguous failure reaches the same state; `docs/retry-safety.md` lists it. An unpublished
 * event is neither shown nor bookable for visitors, and keeps its registrations.
 */
export async function setEventPublished(eventId: string, published: boolean): Promise<Event> {
  return updateEvent(
    eventId,
    { published },
    {
      request: adminTransport(m.admin_content_error_save()),
    },
  );
}

export async function deleteEditionEvent(eventId: string): Promise<void> {
  await deleteEvent(eventId, { request: adminTransport(m.admin_content_error_save()) });
}

export async function fetchVolunteerPollEvents(): Promise<Event[]> {
  const events = await listEvents({}, { request: adminTransport(m.admin_content_error_load()) });
  return events.filter((event) => event.volunteers_only);
}
