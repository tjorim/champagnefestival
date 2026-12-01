import { displayLocale } from "@/lib/format/dateUtils";
import { m } from "@/paraglide/messages";

/** The month vocabulary of an edition (`EditionMonth` in the backend), January first. */
const MONTHS = [
  "january",
  "february",
  "march",
  "april",
  "may",
  "june",
  "july",
  "august",
  "september",
  "october",
  "november",
  "december",
] as const;

function typeLabel(editionType: string): string {
  switch (editionType) {
    case "bourse":
      return m.edition_type_bourse();
    case "capsule_exchange":
      return m.edition_type_capsule_exchange();
    default:
      return m.festival_name();
  }
}

/**
 * The visitor-facing name of an edition in the interface language ("Champagnefestival maart
 * 2025"). The admin's `editionDisplayName` shows the month as typed; visitors get it translated.
 * The backend builds the same string for the server-rendered pages (`past_edition_name` in
 * `backend/app/services/frontend_i18n_snippets.py`); keep the two in step.
 */
export function pastEditionName(
  edition: { edition_type: string; month: string; year: number },
  locale: string,
): string {
  const index = MONTHS.indexOf(edition.month.trim().toLowerCase() as (typeof MONTHS)[number]);
  const month =
    index < 0
      ? edition.month
      : new Intl.DateTimeFormat(displayLocale(locale), { month: "long" }).format(
          new Date(2000, index, 1),
        );
  return `${typeLabel(edition.edition_type)} ${month} ${edition.year}`;
}
