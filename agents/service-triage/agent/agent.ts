import { createOpenAI } from "@ai-sdk/openai";
import { defineAgent } from "eve";
import { observeOpenAIPlatformFetch } from "../../../apps/web/features/site-runtime-logging/server/openai-platform-fetch";

const openai = createOpenAI({
  baseURL: "https://api.openai.com/v1",
  fetch: observeOpenAIPlatformFetch(
    (...args) => globalThis.fetch(...args),
    "agent_demos_eve"
  ),
});

export default defineAgent({
  model: openai.responses("gpt-5-mini"),
  modelContextWindowTokens: 400_000,
});
