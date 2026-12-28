import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import callableOperations, { omissionReason } from "./api-client-filter.mjs";

const document = JSON.parse(readFileSync(new URL("../openapi.json", import.meta.url), "utf8"));
const operations = Object.values(document.paths).flatMap((methods) => Object.values(methods));

// Every operation without a generated function. Add an endpoint here only when it cannot be plain JSON.
const omitted = {
  "sends a file": [
    "upload_album_photo",
    "upload_edition_artwork",
    "upload_my_organization_logo",
    "upload_news_image",
    "upload_organization_logo",
    "upload_press_kit_file",
    "upload_signage_asset",
  ],
  "takes a header": ["create_video_export"],
  // To be supported, in the filter and the transport together, before the deletes are migrated (#1925).
  "answers 204": [
    "deactivate_member",
    "deactivate_volunteer",
    "delete_album_photo",
    "delete_announcement",
    "delete_area",
    "delete_edition",
    "delete_email_category",
    "delete_event",
    "delete_event_category",
    "delete_faq_item",
    "delete_layout",
    "delete_my_account",
    "delete_news_item",
    "delete_organization",
    "delete_pebble_token",
    "delete_person",
    "delete_photo_album",
    "delete_poll_option",
    "delete_poll_question",
    "delete_press_kit_item",
    "delete_product",
    "delete_product_category",
    "delete_registration",
    "delete_room",
    "delete_signage_channel",
    "delete_signage_slide",
    "delete_signage_template",
    "delete_table",
    "delete_table_type",
    "delete_venue",
    "delete_waitlist_entry",
    "discard_policy_draft",
    "reactivate_member",
    "reactivate_volunteer",
    "sign_out_visitor_session",
    "unsubscribe_from_mail",
    "unsubscribe_from_push",
  ],
  "answers something other than JSON": [
    "download_press_kit_file",
    "download_press_kit_file_admin",
    "download_video_export",
    "export_payment_transactions_csv",
    "export_people_csv",
    "export_registrations_csv",
    "export_volunteers_csv",
    "get_album_photo",
    "get_edition_artwork",
    "get_my_organization_change_logo",
    "get_news_image",
    "get_organization_change_logo",
    "get_organization_logo",
    "get_photo_file_admin",
    "get_signage_asset",
    "stream_live_updates",
  ],
};

it("leaves out exactly the listed operations", () => {
  const actual = {};
  for (const operation of operations) {
    const reason = omissionReason(operation);
    if (reason) (actual[reason] ??= []).push(operation.operationId);
  }
  for (const names of Object.values(actual)) names.sort();
  expect(actual).toEqual(omitted);
});

it("keeps every other operation and the document's schemas", () => {
  const result = callableOperations(document);
  const kept = Object.values(result.paths).flatMap((methods) => Object.values(methods));
  expect(kept).toHaveLength(operations.length - Object.values(omitted).flat().length);
  expect(result.components).toBe(document.components);
});
