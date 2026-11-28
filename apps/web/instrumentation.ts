export async function register() {
  // biome-ignore lint/style/noProcessEnv: Next.js uses this check to select Node-only instrumentation.
  if (process.env.NEXT_RUNTIME === "nodejs") {
    const { observeOpenAIPlatformFetch } = await import(
      "./features/site-runtime-logging/server/openai-platform-fetch"
    );
    globalThis.fetch = observeOpenAIPlatformFetch(
      globalThis.fetch,
      "agent_demos_web"
    );
  }
}
