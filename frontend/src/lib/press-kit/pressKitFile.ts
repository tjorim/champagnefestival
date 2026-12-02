/** Helpers for the files of the press kit (#1806). */
import { m } from "@/paraglide/messages";
import { displayLocale } from "@/lib/format/dateUtils";

/** Where a download is served; anything else is not trusted as a link (`/api/press-kit/<id>/download`). */
const DOWNLOAD_PATH = /^\/api\/press-kit\/[A-Za-z0-9_-]+\/download$/;

/** The path when it is a press kit download, else `null` (so a bad value can never reach an `href`). */
export function pressKitDownloadHref(path: string): string | null {
  return DOWNLOAD_PATH.test(path) ? path : null;
}

const UNITS = ["B", "KB", "MB", "GB"] as const;

/**
 * "1.2 MB" / "1,2 MB": binary multiples with at most one decimal, in the interface language. The server
 * fragment (`format_file_size` in the backend) prints the same text.
 */
export function formatFileSize(bytes: number, locale: string): string {
  let value = Math.max(0, bytes);
  let unit = 0;
  while (value >= 1024 && unit < UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  const number = new Intl.NumberFormat(displayLocale(locale), {
    maximumFractionDigits: unit === 0 ? 0 : 1,
  }).format(unit === 0 ? Math.round(value) : value);
  return `${number} ${UNITS[unit]}`;
}

/** "Image", "PDF" or "ZIP file" for a media type of the allowlist; the media type itself for anything else. */
export function fileTypeLabel(mediaType: string): string {
  if (mediaType.startsWith("image/")) return m.press_file_type_image();
  if (mediaType === "application/pdf") return m.press_file_type_pdf();
  if (mediaType === "application/zip") return m.press_file_type_zip();
  return mediaType;
}
