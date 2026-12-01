/**
 * "Archived" has one meaning on the dashboard (docs/frontend-ui.md, "Active,
 * archived, published, current and revoked"): `archived_at` is set. A row is
 * kept for history but no longer offered for new use.
 */
export interface Archivable {
  archived_at: string | null;
}

export function isArchived(row: Archivable): boolean {
  return row.archived_at !== null;
}

/** A row that can still be offered: not archived. */
export function isOffered(row: Archivable): boolean {
  return row.archived_at === null;
}

/** Splits rows into the ones offered and the archived ones, keeping their order. */
export function partitionArchived<T extends Archivable>(
  rows: readonly T[],
): { offered: T[]; archived: T[] } {
  const offered: T[] = [];
  const archived: T[] = [];
  for (const row of rows) (isArchived(row) ? archived : offered).push(row);
  return { offered, archived };
}
