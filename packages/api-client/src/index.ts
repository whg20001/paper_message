import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export function createApiClient(baseUrl = "") {
  return createClient<paths>({ baseUrl });
}

export type { components, paths } from "./schema";
