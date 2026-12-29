/** What a generated operation asks its transport to send; `fetch` accepts it as it is. */
export interface OperationInit {
  method: string;
  headers?: Record<string, string>;
  body?: string;
  signal?: AbortSignal;
}

/**
 * Sends one request and returns its answer, see {@link readAnswer}. The caller supplies it on every call, so authorization,
 * session renewal and error handling stay in the transport the screen already uses.
 */
export type OperationTransport = <T>(url: string, init: OperationInit) => Promise<T>;

/** The parsed JSON body, or `undefined` for a 204: the generated type of such an operation is `void`. */
export async function readAnswer<T>(response: Response): Promise<T> {
  return response.status === 204 ? (undefined as T) : response.json();
}

export interface OperationOptions {
  request: OperationTransport;
  signal?: AbortSignal;
}

type QueryValue = string | number | boolean | null | undefined;

interface OperationConfig {
  url: string;
  method: string;
  /** Orval passes the operation's generated `...Params` type. */
  params?: Record<string, QueryValue | readonly QueryValue[]>;
  data?: unknown;
  headers?: Record<string, string>;
}

function withQuery(url: string, params: OperationConfig["params"]): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params ?? {})) {
    // FastAPI reads a list from a repeated parameter; an absent value is left out, never sent as "null".
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null) query.append(name, String(item));
    }
  }
  const text = query.toString();
  return text ? `${url}?${text}` : url;
}

/** Orval's mutator: every generated function in `src/api-client/` calls it with the operation's own config. */
export function operationRequest<T>(
  { url, method, params, data, headers }: OperationConfig,
  { request, signal }: OperationOptions,
): Promise<T> {
  return request<T>(withQuery(url, params), {
    method,
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
  });
}
