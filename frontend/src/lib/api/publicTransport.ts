import { readAnswer, type OperationTransport } from "./operationRequest";

/** A failed read that only needs its status: the message is a diagnostic, never interface copy. */
export class ResponseError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** The error of a public read, for example `Failed to load the pages: 500`. */
export function failedToLoad(what: string) {
  return ({ status }: Response) => new ResponseError(`Failed to load ${what}: ${status}`, status);
}

/** The Authorization header of the signed-in person; empty without a token. */
export function bearer(accessToken: string | null | undefined): Record<string, string> {
  return accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
}

/**
 * The `request` of a generated operation (`src/api-client/`) that a visitor or account holder calls. It never
 * reads a stored token: pass `bearer(token)` as `headers` when the call is made as the signed-in person. Without it the
 * browser still sends the visitor session cookie. `toError` turns a refused response into the caller's error.
 */
export function publicTransport(
  toError: (response: Response) => Error | Promise<Error>,
  headers?: Record<string, string>,
): OperationTransport {
  return async (url, init) => {
    const response = await fetch(url, {
      ...init,
      headers: { ...init.headers, ...headers },
    });
    if (!response.ok) throw await toError(response);
    return readAnswer(response);
  };
}

/** `null` when the record is not public (404); every other failure stays an error. */
export async function nullWhenMissing<T>(read: Promise<T>): Promise<T | null> {
  try {
    return await read;
  } catch (error) {
    if (error instanceof ResponseError && error.status === 404) return null;
    throw error;
  }
}
