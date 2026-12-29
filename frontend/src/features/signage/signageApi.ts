import {
  createSignageTemplate,
  getSignagePlaylist,
  listSignageSlides,
  listSignageTemplates,
  previewSignagePlaylist,
  updateSignageTemplate,
} from "@/api-client/signage";
import type { PlaylistPreview, TemplateWrite } from "@/api-types";
import type { OperationOptions } from "@/lib/api/operationRequest";
import type { Locale } from "@/paraglide/runtime";
import type { Template } from "./editorModel";
import type { Slide } from "./playlistModel";
import type { Playlist } from "./types";

// The server fills in every default of a stored background, layer and slide content. The generated types cannot
// say so, because these nested documents are also request bodies, where the defaults may be left out. The
// editors' types do, so the assertion is made here once instead of in every screen.

export function readTemplates(options: OperationOptions) {
  return listSignageTemplates(options) as Promise<Template[]>;
}

export function readSlides(options: OperationOptions) {
  return listSignageSlides(options) as Promise<Slide[]>;
}

export function readPlaylist(channel: string, locale: Locale, options: OperationOptions) {
  return getSignagePlaylist(channel, { locale }, options) as Promise<Playlist>;
}

/** Creates a template (`id` null) or replaces one. */
export function saveTemplate(
  id: string | null,
  template: TemplateWrite,
  options: OperationOptions,
) {
  return (
    id === null
      ? createSignageTemplate(template, options)
      : updateSignageTemplate(id, template, options)
  ) as Promise<Template>;
}

export function previewPlaylist(
  preview: PlaylistPreview,
  locale: Locale,
  options: OperationOptions,
) {
  return previewSignagePlaylist(preview, { locale }, options) as Promise<Playlist>;
}
