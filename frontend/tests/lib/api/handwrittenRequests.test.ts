import { readFileSync, readdirSync } from "node:fs";
import { parseSync, Visitor } from "oxc-parser";
import { expect, it } from "vitest";

/**
 * Every request to the API goes through a generated function of `src/api-client/` (#1925), so a changed path,
 * parameter or payload fails the type check. This guard finds requests written by hand; `exceptions` holds the
 * ones that must stay, each with its reason.
 */

/** What sends a request without a generated function. */
const senders = new Set([
  "fetch",
  "EventSource",
  "XMLHttpRequest",
  "sendBeacon",
  "adminRequest",
  "fetchJsonOrThrow",
  "downloadFileOrThrow",
]);

const upload = "sends a file, and a generated function only sends JSON";
const download = "reads a file, and a generated function only reads JSON";
const transport = "is what the generated functions send with";

/**
 * The files that may write a request by hand: why, and exactly what they mention. The list is compared both ways, so a
 * second request in a listed file fails as well, and so does an entry that is no longer needed. Add one only for a
 * request that no generated function can send; `scripts/api-client-filter.mjs` says which operations have none.
 */
const exceptions: Record<string, { reason: string; mentions: string[] }> = {
  "app/providers/LiveUpdatesProvider.tsx": {
    reason: "is the address of the live stream",
    mentions: ["/api/live/stream"],
  },
  "components/OrganizationLogoPreview.tsx": {
    reason: download,
    mentions: ["fetch", "adminRequest"],
  },
  "components/OrganizationLogoUpload.tsx": { reason: upload, mentions: ["fetch", "adminRequest"] },
  "features/admin/content/NewsManagement.tsx": {
    reason: upload,
    mentions: ["adminRequest", "/api/news/${encodeURIComponent(id)}/image"],
  },
  "features/admin/content/PressKitManagement.tsx": {
    reason: "sends and reads the files of the press kit, not JSON",
    mentions: [
      "adminRequest",
      "/api/press-kit/${encodeURIComponent(id)}/file",
      "downloadFileOrThrow",
      "/api/press-kit/${encodeURIComponent(item.id)}/file",
    ],
  },
  "features/admin/content/photo-albums/AdminPhotoImage.tsx": {
    reason: download,
    mentions: ["adminRequest"],
  },
  "features/admin/content/photo-albums/useAlbumPhotoUploads.ts": {
    reason: upload,
    mentions: ["adminRequest", "/api/photo-albums/${encodeURIComponent(albumId)}/photos"],
  },
  "features/admin/organizations/OrganizationChangeReview.tsx": {
    reason: "is the address of an image for OrganizationLogoPreview",
    mentions: ["/api/organizations/changes/${change.id}/logo"],
  },
  "features/admin/organizations/OrganizationModal.tsx": {
    reason: "is the address for OrganizationLogoUpload",
    mentions: ["/api/organizations/${initial.id}/logo"],
  },
  "features/admin/people/PeopleDataTable.tsx": {
    reason: download,
    mentions: [
      "downloadFileOrThrow",
      '/api/${role === "volunteer" ? "volunteers" : "people"}/export?${params}',
    ],
  },
  "features/my-account/MyOrganizationsSection.tsx": {
    reason: "is the address for OrganizationLogoPreview and OrganizationLogoUpload",
    mentions: [
      "/api/me/organizations/${row.id}/changes/${pending.id}/logo",
      "/api/me/organizations/${row.id}/logo",
    ],
  },
  "features/signage/SignagePage.tsx": {
    reason: "is the player: it reads the ETag of the playlist and measures the clock",
    mentions: [
      "/api/signage/${encodeURIComponent(channel)}/playlist?locale=${getLocale()}",
      "fetch",
      "/api/signage/time",
      "fetch",
    ],
  },
  "features/signage/SignageVideoExports.tsx": {
    reason: "sends an Idempotency-Key header, then PNG slides, and downloads the video",
    mentions: [
      "fetchJsonOrThrow",
      "/api/signage/video-exports",
      "fetchJsonOrThrow",
      "/api/signage/video-exports/${job.id}/slides/${index}",
      "downloadFileOrThrow",
      "/api/signage/video-exports/${job.id}/download",
    ],
  },
  "features/signage/channels/SlideDialog.tsx": {
    reason: upload,
    mentions: ["fetchJsonOrThrow", "/api/signage/assets"],
  },
  "features/signage/export.tsx": {
    reason: "reads the images of the slides to capture them",
    mentions: ["fetch"],
  },
  "features/signage/templates/useTemplateEditor.tsx": {
    reason: upload,
    mentions: ["fetchJsonOrThrow", "/api/signage/assets"],
  },
  "lib/api/adminApi.ts": {
    reason: transport,
    mentions: ["/api/", "fetch", "adminRequest", "adminRequest", "adminRequest"],
  },
  "lib/api/adminFetch.ts": {
    reason: download,
    mentions: [
      "downloadFileOrThrow",
      "/api/registrations/export?event_id=${encodeURIComponent(eventId)}",
      "downloadFileOrThrow",
      '/api/registrations/transactions/export${query ? `?${query}` : ""}',
    ],
  },
  "lib/api/editionsApi.ts": {
    reason: upload,
    mentions: ["adminRequest", "/api/editions/${encodeURIComponent(editionId)}/artwork/${slot}"],
  },
  "lib/api/liveStream.ts": {
    reason: "reads the live event stream, which never ends",
    mentions: ["fetch"],
  },
  "lib/api/publicTransport.ts": { reason: transport, mentions: ["fetch"] },
};

/** Generated code, the mock API, and the service workers: those pass on or cache requests that a page has sent. */
const skipped = /^(?:(?:api-client|api-schema|paraglide|mocks|sw)\/|sw\.ts$)/;

/** An API address, or the part of one after an interpolated origin. */
const address = /^\/api(?:\/|$)/;

/**
 * The senders and API addresses that a source file mentions, in order. Any mention counts, not only a call, so
 * `(headers ? fetch : adminRequest)(url)`, a renamed import and an address handed to another component are found
 * too. Importing a sender under its own name is not a mention, and neither is a type.
 */
export function handwrittenRequests(file: string, source: string): string[] {
  const found: { start: number; text: string }[] = [];
  const ignored = new Set<number>();
  const add = (start: number, text: string) => found.push({ start, text });
  new Visitor({
    ImportSpecifier(node) {
      ignored.add(node.local.start);
      // A renamed sender counts, because its new name hides it below.
      if (node.imported.start !== node.local.start) ignored.delete(node.imported.start);
    },
    ExportSpecifier(node) {
      ignored.add(node.exported.start);
    },
    // A declared or passed-along name is not a request: `{ fetch: true }`, `function adminRequest() {}`.
    ObjectExpression(node) {
      for (const property of node.properties)
        if (property.type === "Property" && !property.computed && !property.shorthand)
          ignored.add(property.key.start);
    },
    TSPropertySignature(node) {
      ignored.add(node.key.start);
    },
    TSTypeQuery(node) {
      ignored.add(node.exprName.start);
    },
    FunctionDeclaration(node) {
      if (node.id) ignored.add(node.id.start);
    },
    Identifier(node) {
      if (senders.has(node.name)) add(node.start, node.name);
    },
    Literal(node) {
      if (typeof node.value === "string" && address.test(node.value)) add(node.start, node.value);
    },
    TemplateLiteral(node) {
      if (node.quasis.some((quasi) => address.test(quasi.value.raw)))
        add(node.start, source.slice(node.start + 1, node.end - 1));
    },
  }).visit(parseSync(file, source).program);
  return found
    .filter(({ start }) => !ignored.has(start))
    .sort((a, b) => a.start - b.start)
    .map(({ text }) => text);
}

it("sends every API request through a generated function, except the listed ones", () => {
  const actual: Record<string, string[]> = {};
  for (const entry of readdirSync("src", { recursive: true })) {
    const file = String(entry).replaceAll("\\", "/");
    if (!/\.tsx?$/.test(file) || skipped.test(file)) continue;
    const mentions = handwrittenRequests(file, readFileSync(`src/${file}`, "utf8"));
    if (mentions.length > 0) actual[file] = mentions;
  }
  expect(actual).toEqual(
    Object.fromEntries(Object.entries(exceptions).map(([file, { mentions }]) => [file, mentions])),
  );
});

it.each([
  ['fetch("/api/faq");', ["fetch", "/api/faq"]],
  ["window.fetch(url);", ["fetch"]],
  ["const send = fetch; send(url);", ["fetch"]],
  ["const { fetch: send } = window;", ["fetch"]],
  ["(headers ? fetch : adminRequest)(url);", ["fetch", "adminRequest"]],
  ['import { adminRequest as send } from "@/lib/api/adminApi";', ["adminRequest"]],
  ["fetchJsonOrThrow<Faq>(`/api/faq/${id}`, {}, text);", ["fetchJsonOrThrow", "/api/faq/${id}"]],
  ["new EventSource(`${origin}/api/live`);", ["EventSource", "${origin}/api/live"]],
  ['<Preview url="/api/logo" />;', ["/api/logo"]],
])("finds the handwritten request in %s", (source, mentions) => {
  expect(handwrittenRequests("screen.tsx", source)).toEqual(mentions);
});

it.each([
  'import { adminRequest } from "@/lib/api/adminApi";',
  'import { listNews } from "@/api-client/news"; listNews({ request: publicTransport(toError) });',
  'throw new Error("Invalid /api/people response");',
  "const options = { fetch: true };",
  "type Send = typeof fetch;",
  "query.refetch();",
])("accepts %s", (source) => {
  expect(handwrittenRequests("screen.tsx", source)).toEqual([]);
});
