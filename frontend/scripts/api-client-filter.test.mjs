import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import callableOperations, { omissionReason, tagFiles } from "./api-client-filter.mjs";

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
    "upload_video_export_slide",
  ],
  "takes a header": ["create_video_export"],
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

it("gives every operation a file of its own and exports it from its tag's file", () => {
  const generated = Object.values(callableOperations(document).paths).flatMap((methods) =>
    Object.values(methods),
  );
  for (const operation of generated) expect(operation.tags).toEqual([operation.operationId]);

  const files = tagFiles(document);
  expect(files.get("news.ts")).toContain(
    'export { createNewsItem } from "./operations/create-news-item";\n',
  );
  const exported = [...files.values()].join("").match(/^export /gm);
  expect(exported).toHaveLength(generated.length);
});
