export interface TimeRange {
  start: string;
  end: string;
}

export interface Team {
  chat_id: number;
  title: string;
  member_count: number;
}

export interface Member {
  user_id: number;
  name: string;
}

export interface CalendarData {
  team: {
    chat_id: number;
    title: string;
  };
  members: Member[];
  days: Record<string, Record<string, TimeRange[]>>;
  common: Record<string, TimeRange[]>;
  custom_slots: TimeRange[];
  window: {
    start: string;
    end: string;
  };
}

export interface Profile {
  id: number;
  name: string;
  username: string | null;
  language_code: string | null;
}

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const initData = window.Telegram?.WebApp?.initData ?? "";
  if (!initData) {
    throw new ApiError("Open this page from your Telegram bot to continue.");
  }

  const headers = new Headers(options.headers);
  if (options.body) headers.set("Content-Type", "application/json");
  headers.set("Authorization", `tma ${initData}`);
  let response: Response;
  try {
    response = await fetch(path, { ...options, headers });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError("Could not reach the server. Check your connection.");
  }
  const payload: unknown = await response.json().catch((error: unknown) => {
    if (options.signal?.aborted) throw error;
    return null;
  });

  if (!response.ok) {
    const detail =
      typeof payload === "object" &&
      payload !== null &&
      "detail" in payload &&
      typeof payload.detail === "string"
        ? payload.detail
        : "Request failed.";
    throw new ApiError(detail, response.status);
  }
  if (typeof payload !== "object" || payload === null) {
    throw new ApiError("The server returned an invalid response.");
  }
  return payload as T;
}
