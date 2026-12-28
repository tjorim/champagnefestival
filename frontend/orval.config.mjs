// Orval writes two directories from the backend's OpenAPI document: the API types (`src/api-schema/`, one file per
// schema) and one typed function per operation (`src/api-client/`, one file per tag).
// `scripts/api-types.mjs` runs it (`pnpm api:generate` / `pnpm api:check`) and sets `API_OUTPUT_DIR` to a scratch
// directory, so a failed generation never touches the committed files.
//
// `useTypeOverInterfaces` makes every record a `type` alias, so a record is assignable to a generic row
// (`Record<string, unknown>`) the way the screens pass them; an interface is not.
const output = process.env.API_OUTPUT_DIR;
if (!output) throw new Error("Run Orval through `pnpm api:generate` or `pnpm api:check`.");

export default {
  schema: {
    input: "./openapi.json",
    output: {
      schemas: `${output}/api-schema`,
      override: { useTypeOverInterfaces: true },
    },
  },
  client: {
    input: {
      target: "./openapi.json",
      override: { transformer: "./scripts/api-client-filter.mjs" },
    },
    output: {
      // Mode "tags" names each file after its tag; the target only supplies the directory.
      target: `${output}/api-client/index.ts`,
      mode: "tags",
      // The functions import the types above. Orval still writes its own copy to `path`, which is discarded with
      // the scratch directory; it must not be `api-schema`, whose files it would overwrite.
      schemas: { path: `${output}/unused-types`, importPath: "@/api-schema" },
      // "axios" is only the shape of the functions: with a mutator they never import axios.
      client: "axios-functions",
      httpClient: "axios",
      // Resolves the `@/` path of the mutator.
      tsconfig: "./tsconfig.app.json",
      urlEncodeParameters: true,
      optionsParamRequired: true,
      override: {
        mutator: { path: "@/lib/api/operationRequest", name: "operationRequest" },
      },
    },
  },
};
