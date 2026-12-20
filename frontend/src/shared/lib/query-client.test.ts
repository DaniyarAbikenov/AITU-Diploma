import { QueryObserver } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { ApiError } from "@/shared/api/client";
import { createQueryClient } from "./query-client";

async function refetchFailing(error: ApiError) {
  const client = createQueryClient();
  let fail = false;
  const observer = new QueryObserver(client, {
    queryKey: ["x"],
    retry: false,
    queryFn: async () => {
      if (fail) throw error;
      return 1;
    },
  });
  const stop = observer.subscribe(() => {});
  await observer.refetch();
  fail = true;
  await observer.refetch();
  const result = observer.getCurrentResult();
  stop();
  return result;
}

describe("query client without a connection", () => {
  it("keeps the loaded data and reports no error", async () => {
    const r = await refetchFailing(new ApiError(0, "нет связи"));
    expect([r.data, r.isError]).toEqual([1, false]);
  });
  it("leaves a refusal of the server as an error", async () => {
    const r = await refetchFailing(new ApiError(403, "нельзя"));
    expect(r.isError).toBe(true);
  });
});
