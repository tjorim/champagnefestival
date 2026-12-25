// Entry of the test build (vite.e2e.config.ts), served as /e2e/mocks.js. Specs import it in the page to change what
// the running mock API answers, so it must hand out the same instances the app started with.
export { http, HttpResponse } from "msw/http";
export { worker } from "../src/mocks/browser";
export { seedRegistrations, sharedStore } from "../src/mocks/data/registrations";
