// Compile-only checks: a generated function must reject a call that does not match its operation.
import { createPerson, getPerson, listPeople } from "@/api-client/people";
import type { PersonOut } from "@/api-types";
import { operationRequest, type OperationOptions } from "@/lib/api/operationRequest";

export function checkOperationContracts(options: OperationOptions) {
  // @ts-expect-error A path parameter is required.
  void getPerson(options);
  // @ts-expect-error A path parameter has the type of the API.
  void getPerson(12, options);
  // @ts-expect-error An unknown query parameter is refused.
  void listPeople({ search: "guest" }, options);
  // @ts-expect-error A query parameter has the type of the API.
  void listPeople({ page: "2" }, options);
  // @ts-expect-error A required body field cannot be left out.
  void createPerson({}, options);
  // @ts-expect-error A body field has the type of the API.
  void createPerson({ name: 12 }, options);
  // @ts-expect-error Body fields retain their snake_case names.
  void createPerson({ name: "Guest", clubName: "Club" }, options);
  // @ts-expect-error Every call names its transport.
  void getPerson("person");
  // @ts-expect-error The transport cannot be left out of the options.
  void getPerson("person", { signal: options.signal });
  // @ts-expect-error The answer is the operation's own record.
  const person: Promise<string> = createPerson({ name: "Guest" }, options);
  const created: Promise<PersonOut> = createPerson({ name: "Guest" }, options);
  // @ts-expect-error The mutator itself requires a transport as well.
  void operationRequest({ url: "/api/people", method: "GET" }, {});
  return [person, created];
}
