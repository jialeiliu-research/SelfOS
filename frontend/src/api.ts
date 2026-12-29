export class ApiError extends Error {
  constructor(
    public code: string,
    public status = 0,
  ) {
    super(code);
    this.name = "ApiError";
  }
}
export async function request<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      credentials: "same-origin",
      redirect: "error",
      cache: "no-store",
      headers:
        body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("unavailable");
  }
  const data = await response.json().catch(() => {
    throw new ApiError("invalid_response", response.status);
  });
  if (!response.ok) {
    if (response.status === 401)
      window.dispatchEvent(new Event("selfos-auth-required"));
    throw new ApiError(
      data.code || data.error_code || "request_failed",
      response.status,
    );
  }
  return data as T;
}
export async function upload(file: File, signal?: AbortSignal): Promise<void> {
  const response = await fetch("/__knowledge_upload__", {
    method: "POST",
    credentials: "same-origin",
    redirect: "error",
    headers: {
      "Content-Type": "application/octet-stream",
      "X-SelfOS-Filename": encodeURIComponent(file.name),
    },
    body: file,
    signal,
  });
  if (response.status === 401)
    window.dispatchEvent(new Event("selfos-auth-required"));
  if (!response.ok) {
    const data = await response.json();
    throw new ApiError(data.code || "upload_failed", response.status);
  }
}
export interface StreamEvent {
  line?: string;
  done?: boolean;
  ok?: boolean;
  cancelled?: boolean;
  error?: string;
}
export async function stream(
  path: string,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(path, {
    credentials: "same-origin",
    redirect: "error",
    cache: "no-store",
    signal,
  });
  if (!response.ok) {
    if (response.status === 401)
      window.dispatchEvent(new Event("selfos-auth-required"));
    throw new ApiError("import_failed", response.status);
  }
  if (!response.body) throw new ApiError("invalid_response");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "",
    finished = false;
  try {
    while (!finished) {
      const chunk = await reader.read();
      buffer += decoder.decode(chunk.value, { stream: !chunk.done });
      let end;
      while ((end = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, end).trimEnd();
        buffer = buffer.slice(end + 1);
        if (line.startsWith("data: ")) {
          const event = JSON.parse(line.slice(6)) as StreamEvent;
          onEvent(event);
          if (event.done) {
            finished = true;
            if (!event.ok && !event.cancelled)
              throw new ApiError("import_failed");
            break;
          }
        }
      }
      if (chunk.done) {
        if (!finished) throw new ApiError("incomplete_stream");
        break;
      }
      if (buffer.length > 1_000_000) throw new ApiError("invalid_response");
    }
  } finally {
    // Do not wait for the server socket to close after its terminal event.
    void reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
