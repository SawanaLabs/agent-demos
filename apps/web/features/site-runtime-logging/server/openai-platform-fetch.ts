const platformOrigin = "https://api.openai.com";
const endpoints = new Set([
  "/v1/chat/completions",
  "/v1/embeddings",
  "/v1/images/edits",
  "/v1/images/generations",
  "/v1/realtime/client_secrets",
  "/v1/responses",
]);
const modelPattern =
  /^(?:gpt-|chatgpt-|o[1-9]|text-embedding-|dall-e-)[a-z0-9._-]{0,90}$/u;
const requestIdPattern = /^req_[a-zA-Z0-9_-]{1,96}$/u;

function requestModel(body: RequestInit["body"]) {
  let model: unknown;
  if (body instanceof FormData) {
    model = body.get("model");
  } else if (typeof body === "string" && body.length <= 65_536) {
    try {
      const parsed = JSON.parse(body);
      model = parsed?.model ?? parsed?.session?.model;
    } catch {
      return;
    }
  }

  return typeof model === "string" && modelPattern.test(model)
    ? model
    : undefined;
}

export function observeOpenAIPlatformFetch(
  fetch: typeof globalThis.fetch,
  service: "agent_demos_eve" | "agent_demos_web"
): typeof globalThis.fetch {
  function record(
    endpoint: string,
    body: RequestInit["body"],
    response: Response
  ) {
    try {
      if (response.redirected) {
        return;
      }
      const requestId = response.headers.get("x-request-id");
      console.info(
        JSON.stringify({
          endpoint,
          event: "openai.platform_response",
          http_status: response.status,
          model: requestModel(body),
          openai_request_id:
            requestId && requestIdPattern.test(requestId)
              ? requestId
              : undefined,
          service,
          timestamp: new Date().toISOString(),
        })
      );
    } catch {
      // Logging must never change the upstream response.
    }
  }

  // Preserve the underlying fetch properties, including Next's fetch markers.
  return new Proxy(fetch, {
    apply(target, thisArg, args: Parameters<typeof globalThis.fetch>) {
      const [input, init] = args;
      const result = Reflect.apply(target, thisArg, args) as Promise<Response>;
      let url: URL;
      try {
        url = new URL(input instanceof Request ? input.url : input);
      } catch {
        return result;
      }
      if (url.origin !== platformOrigin || !endpoints.has(url.pathname)) {
        return result;
      }
      return result.then((response) => {
        record(url.pathname, init?.body, response);
        return response;
      });
    },
  });
}
