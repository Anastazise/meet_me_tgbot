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

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const initData = window.Telegram?.WebApp?.initData ?? "";
  if (!initData) {
    throw new Error("Open this page from your Telegram bot to continue.");
  }

  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  headers.set("Authorization", `tma ${initData}`);
  const response = await fetch(path, {
    ...options,
    headers,
  });
  const payload: unknown = await response.json();

  if (!response.ok) {
    const detail =
      typeof payload === "object" &&
      payload !== null &&
      "detail" in payload &&
      typeof payload.detail === "string"
        ? payload.detail
        : `Request failed (${response.status}).`;
    throw new Error(detail);
  }
  return payload as T;
}
