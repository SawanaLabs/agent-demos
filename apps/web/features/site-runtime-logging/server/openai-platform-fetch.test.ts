import { createOpenAI } from "@ai-sdk/openai";
import { afterEach, describe, expect, it, vi } from "vitest";
import { register } from "@/instrumentation";

import { observeOpenAIPlatformFetch } from "./openai-platform-fetch";

describe("OpenAI Platform response logging", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("records only bounded metadata for a real SDK embedding request", async () => {
    const log = vi.spyOn(console, "info").mockImplementation(() => undefined);
    const upstream = vi.fn<typeof fetch>().mockResolvedValue(
      Response.json(
        {
          data: [{ embedding: [0.5], index: 0 }],
          usage: { prompt_tokens: 1 },
        },
        { headers: { "x-request-id": "req_embedding123" } }
      )
    );
    vi.stubEnv("NEXT_RUNTIME", "nodejs");
    vi.stubGlobal("fetch", upstream);
    await register();
    const client = createOpenAI({
      apiKey: "fixture-secret",
      baseURL: "https://api.openai.com/v1",
    });

    const result = await client.embedding("text-embedding-3-small").doEmbed({
      values: ["fixture-private-input"],
    });

    expect(result.embeddings).toEqual([[0.5]]);
    expect(upstream).toHaveBeenCalledTimes(1);
    expect(log).toHaveBeenCalledTimes(1);
    expect(JSON.parse(log.mock.lastCall?.[0] ?? "{}")).toEqual({
      endpoint: "/v1/embeddings",
      event: "openai.platform_response",
      http_status: 200,
      model: "text-embedding-3-small",
      openai_request_id: "req_embedding123",
      service: "agent_demos_web",
      timestamp: expect.any(String),
    });
  });

  it("passes other requests through and preserves the upstream stream and errors", async () => {
    const log = vi.spyOn(console, "info").mockImplementation(() => undefined);
    const response = new Response("streamed event", {
      headers: { "x-request-id": "untrusted header value" },
      status: 429,
    });
    const failure = new Error("private transport failure");
    const upstream = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(response)
      .mockResolvedValueOnce(response)
      .mockRejectedValueOnce(failure);
    const observed = observeOpenAIPlatformFetch(upstream, "agent_demos_eve");

    await observed("https://ai-gateway.vercel.sh/v1/responses");
    expect(log).not.toHaveBeenCalled();
    const result = await observed("https://api.openai.com/v1/responses", {
      body: JSON.stringify({ model: "private input" }),
      method: "POST",
    });
    expect(result).toBe(response);
    expect(await result.text()).toBe("streamed event");
    expect(JSON.parse(log.mock.lastCall?.[0] ?? "{}")).toEqual({
      endpoint: "/v1/responses",
      event: "openai.platform_response",
      http_status: 429,
      service: "agent_demos_eve",
      timestamp: expect.any(String),
    });
    await expect(observed("https://api.openai.com/v1/responses")).rejects.toBe(
      failure
    );
    expect(log).toHaveBeenCalledTimes(1);
  });
});
