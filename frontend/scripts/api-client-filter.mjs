// Which operations of the backend's OpenAPI document get a generated function in `src/api-client/`.
//
// A generated function sends JSON and reads JSON, so an operation that needs anything else is left out
// instead of getting a function that compiles and then fails. `api-client-filter.test.mjs` lists every
// operation that is left out, so a new one is a visible decision.

/** Why an operation is left out, or `null` when the generated client can call it. */
export function omissionReason(operation) {
  const body = Object.keys(operation.requestBody?.content ?? {});
  if (body.some((type) => type !== "application/json")) return "sends a file";
  if (operation.parameters?.some((parameter) => ["header", "cookie"].includes(parameter.in))) {
    return "takes a header";
  }
  const answers = Object.entries(operation.responses).filter(([status]) => status.startsWith("2"));
  if (answers.some(([status]) => status === "204")) return "answers 204";
  const types = answers.flatMap(([, response]) => Object.keys(response.content ?? {}));
  if (types.length === 0 || types.some((type) => type !== "application/json")) {
    return "answers something other than JSON";
  }
  return null;
}

/** Orval's input transformer: the document without the operations that are left out. */
export default function callableOperations(document) {
  const paths = {};
  for (const [path, operations] of Object.entries(document.paths)) {
    const kept = Object.entries(operations).filter(([, operation]) => !omissionReason(operation));
    if (kept.length > 0) paths[path] = Object.fromEntries(kept);
  }
  return { ...document, paths };
}
