import type { AdminTableState } from "./adminTableState";

/** Which part of a queue is showing; an absent URL filter means the actionable default. */
export type QueueStatus = "unhandled" | "handled" | "all";

export function queueStatus(state: AdminTableState): QueueStatus {
  const value = state.filters.status;
  return value === "handled" || value === "all" ? value : "unhandled";
}

/** Server paging and filtering parameters; the server owns the totals. */
export function queueParams(state: AdminTableState) {
  return {
    status: queueStatus(state),
    page: state.page + 1,
    limit: state.pageSize,
    ...(state.search ? { q: state.search } : {}),
  };
}

/** The part of a queue page's query key that names its parameters. */
export function queueKey(params: Record<string, string | number>): string {
  return new URLSearchParams(
    Object.entries(params).map(([name, value]) => [name, String(value)]),
  ).toString();
}
