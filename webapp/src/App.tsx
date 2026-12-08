import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";

import { apiRequest } from "./api";
import type { CalendarData, Profile, Team, TimeRange } from "./api";
import { messages } from "./i18n";
import type { Locale } from "./i18n";

type ThemeMode = "system" | "light" | "dark";
type Tab = "calendar" | "common" | "people";

const DEFAULT_SLOTS: TimeRange[] = [
  { start: "09:00", end: "12:00" },
  { start: "12:00", end: "17:00" },
  { start: "17:00", end: "21:00" },
];

function localDate(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function dateKey(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function monthIndex(value: Date): number {
  return value.getFullYear() * 12 + value.getMonth();
}

function formatMonth(value: Date, locale: Locale): string {
  return new Intl.DateTimeFormat(locale === "ru" ? "ru-RU" : "en-US", {
    month: "long",
    year: "numeric",
  }).format(value);
}

function formatDate(value: string, locale: Locale): string {
  return new Intl.DateTimeFormat(locale === "ru" ? "ru-RU" : "en-US", {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(localDate(value));
}

function sameRange(left: TimeRange, right: TimeRange): boolean {
  return left.start === right.start && left.end === right.end;
}

function rangeLabel(range: TimeRange): string {
  return `${range.start}–${range.end}`;
}

function getInitialLocale(): Locale {
  const saved = window.localStorage.getItem("meet-me.locale");
  if (saved === "ru" || saved === "en") {
    return saved;
  }
  const telegramLanguage =
    window.Telegram?.WebApp?.initDataUnsafe?.user?.language_code?.split("-")[0];
  return telegramLanguage === "en" ? "en" : "ru";
}

function getInitialTheme(): ThemeMode {
  const saved = window.localStorage.getItem("meet-me.theme");
  if (saved === "light" || saved === "dark") {
    return saved;
  }
  return "system";
}

function getTelegramTheme(): "light" | "dark" {
  const telegramTheme = window.Telegram?.WebApp?.colorScheme;
  if (telegramTheme === "light" || telegramTheme === "dark") {
    return telegramTheme;
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function calendarCells(month: Date): Array<Date | null> {
  const firstDay = new Date(month.getFullYear(), month.getMonth(), 1);
  const offset = (firstDay.getDay() + 6) % 7;
  const daysInMonth = new Date(
    month.getFullYear(),
    month.getMonth() + 1,
    0,
  ).getDate();
  const cellCount = Math.ceil((offset + daysInMonth) / 7) * 7;

  return Array.from({ length: cellCount }, (_, index) => {
    const day = index - offset + 1;
    if (day < 1 || day > daysInMonth) {
      return null;
    }
    return new Date(month.getFullYear(), month.getMonth(), day);
  });
}

function errorMessage(error: unknown, locale: Locale): string {
  const message =
    error instanceof Error ? error.message : "Something went wrong.";
  if (locale === "en") {
    return message;
  }
  const translations: Record<string, string> = {
    "Open this page from your Telegram bot to continue.":
      "Откройте приложение через Telegram.",
    "Telegram authentication required.":
      "Не удалось подтвердить вход через Telegram.",
    "Telegram authentication data is invalid or expired.":
      "Данные входа Telegram устарели. Закройте и снова откройте приложение.",
    "This group invitation is invalid.":
      "Ссылка-приглашение недействительна или отозвана.",
    "You do not belong to this group.":
      "Вы не состоите в этой группе.",
    "You are not a member of this group.":
      "Вы не состоите в этой группе.",
    "Availability can only be changed within the next 30 days.":
      "Отмечать доступность можно только в пределах ближайших 30 дней.",
    "The interval end must be later than its start.":
      "Конец интервала должен быть позже начала.",
    "Join the group before creating a custom interval.":
      "Сначала вступите в группу, затем добавьте интервал.",
    "Join the group before marking availability.":
      "Сначала вступите в группу, затем отметьте доступность.",
    "Add this custom interval before selecting it.":
      "Сначала добавьте пользовательский интервал.",
    "Custom interval not found.": "Пользовательский интервал не найден.",
    "Something went wrong.": "Произошла ошибка. Попробуйте ещё раз.",
  };
  return translations[message] ?? message;
}

export default function App() {
  const [locale, setLocale] = useState<Locale>(getInitialLocale);
  const [themeMode, setThemeMode] = useState<ThemeMode>(getInitialTheme);
  const [systemTheme, setSystemTheme] = useState<"light" | "dark">(
    getTelegramTheme,
  );
  const [profile, setProfile] = useState<Profile | null>(null);
  const [teams, setTeams] = useState<Team[]>([]);
  const [teamId, setTeamId] = useState<number | null>(null);
  const [calendar, setCalendar] = useState<CalendarData | null>(null);
  const [selectedDate, setSelectedDate] = useState(dateKey(new Date()));
  const [visibleMonth, setVisibleMonth] = useState(() => {
    const today = new Date();
    return new Date(today.getFullYear(), today.getMonth(), 1);
  });
  const [tab, setTab] = useState<Tab>("calendar");
  const [loading, setLoading] = useState(true);
  const [calendarLoading, setCalendarLoading] = useState(false);
  const [error, setError] = useState("");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const t = messages[locale];
  const effectiveTheme = themeMode === "system" ? systemTheme : themeMode;

  useEffect(() => {
    window.localStorage.setItem("meet-me.locale", locale);
  }, [locale]);

  useEffect(() => {
    window.localStorage.setItem("meet-me.theme", themeMode);
    document.documentElement.dataset.theme = effectiveTheme;
  }, [effectiveTheme, themeMode]);

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const updateSystemTheme = () => setSystemTheme(getTelegramTheme());
    media.addEventListener("change", updateSystemTheme);
    const telegram = window.Telegram?.WebApp;
    telegram?.onEvent("themeChanged", updateSystemTheme);
    return () => {
      media.removeEventListener("change", updateSystemTheme);
      telegram?.offEvent("themeChanged", updateSystemTheme);
    };
  }, []);

  useEffect(() => {
    let active = true;
    async function initialize() {
      setLoading(true);
      setError("");
      try {
        const me = await apiRequest<Profile>("/api/me");
        if (!active) return;
        setProfile(me);

        const invite = new URLSearchParams(window.location.search).get("invite");
        let invitedTeamId: number | null = null;
        let inviteError = "";
        if (invite) {
          try {
            const joined = await apiRequest<{ team_id: number }>("/api/join", {
              method: "POST",
              body: JSON.stringify({ invite_token: invite }),
            });
            invitedTeamId = joined.team_id;
          } catch (requestError) {
            inviteError = errorMessage(requestError, locale);
          } finally {
            window.history.replaceState({}, "", window.location.pathname);
          }
        }

        const currentTeams = await apiRequest<Team[]>("/api/teams");
        if (!active) return;
        setTeams(currentTeams);
        setTeamId(
          invitedTeamId ??
            (currentTeams.length > 0 ? currentTeams[0].chat_id : null),
        );
        setError(inviteError);
      } catch (requestError) {
        if (active) {
          setError(errorMessage(requestError, locale));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }
    void initialize();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (teamId === null) {
      setCalendar(null);
      return;
    }
    let active = true;
    setCalendarLoading(true);
    apiRequest<CalendarData>(`/api/teams/${teamId}/calendar`)
      .then((data) => {
        if (!active) return;
        setCalendar(data);
        const today = data.window.start;
        const end = data.window.end;
        if (selectedDate < today || selectedDate > end) {
          setSelectedDate(today);
          setVisibleMonth(() => {
            const current = localDate(today);
            return new Date(current.getFullYear(), current.getMonth(), 1);
          });
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(errorMessage(requestError, locale));
      })
      .finally(() => {
        if (active) setCalendarLoading(false);
      });
    return () => {
      active = false;
    };
  }, [teamId, refreshKey]);

  const cells = useMemo(() => calendarCells(visibleMonth), [visibleMonth]);
  const minimumMonth = calendar
    ? monthIndex(localDate(calendar.window.start))
    : monthIndex(new Date());
  const maximumMonth = calendar
    ? monthIndex(localDate(calendar.window.end))
    : minimumMonth;
  const selectedAvailability = calendar?.days[selectedDate] ?? {};
  const myAvailability = profile
    ? selectedAvailability[String(profile.id)] ?? []
    : [];
  const availableSlots = [
    ...DEFAULT_SLOTS,
    ...(calendar?.custom_slots ?? []),
  ];

  function reloadCalendar() {
    setRefreshKey((value) => value + 1);
  }

  function cycleTheme() {
    setThemeMode((current) => {
      if (current === "system") return "light";
      if (current === "light") return "dark";
      return "system";
    });
  }

  async function toggleAvailability(range: TimeRange) {
    if (teamId === null) return;
    const currentlyAvailable = myAvailability.some((item) =>
      sameRange(item, range),
    );
    setError("");
    try {
      await apiRequest(
        `/api/teams/${teamId}/calendar/${selectedDate}/availability`,
        {
          method: "PUT",
          body: JSON.stringify({
            start: range.start,
            end: range.end,
            available: !currentlyAvailable,
          }),
        },
      );
      reloadCalendar();
    } catch (requestError) {
      setError(errorMessage(requestError, locale));
    }
  }

  async function addCustomSlot(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!customStart || !customEnd || customStart >= customEnd) {
      setError(t.invalidTime);
      return;
    }
    if (teamId === null) return;
    setError("");
    try {
      await apiRequest(`/api/teams/${teamId}/custom-slots`, {
        method: "POST",
        body: JSON.stringify({ start: customStart, end: customEnd }),
      });
      await apiRequest(
        `/api/teams/${teamId}/calendar/${selectedDate}/availability`,
        {
          method: "PUT",
          body: JSON.stringify({
            start: customStart,
            end: customEnd,
            available: true,
          }),
        },
      );
      setCustomStart("");
      setCustomEnd("");
      reloadCalendar();
    } catch (requestError) {
      setError(errorMessage(requestError, locale));
    }
  }

  async function removeCustomSlot(range: TimeRange) {
    if (
      teamId === null ||
      !window.confirm(t.removeSlotConfirm)
    ) {
      return;
    }
    setError("");
    try {
      const query = new URLSearchParams({
        start: range.start,
        end: range.end,
      }).toString();
      await apiRequest(
        `/api/teams/${teamId}/custom-slots?${query}`,
        { method: "DELETE" },
      );
      reloadCalendar();
    } catch (requestError) {
      setError(errorMessage(requestError, locale));
    }
  }

  async function leaveTeam() {
    if (
      teamId === null ||
      !window.confirm(t.leaveConfirm)
    ) {
      return;
    }
    setError("");
    try {
      await apiRequest(`/api/teams/${teamId}/membership`, {
        method: "DELETE",
      });
      const remainingTeams = teams.filter((team) => team.chat_id !== teamId);
      setTeams(remainingTeams);
      setTeamId(
        remainingTeams.length > 0 ? remainingTeams[0].chat_id : null,
      );
      setCalendar(null);
    } catch (requestError) {
      setError(errorMessage(requestError, locale));
    }
  }

  if (loading) {
    return <main className="page-state">{t.loading}</main>;
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            M
          </div>
          <div>
            <h1>{t.title}</h1>
            {profile && <p>{profile.name}</p>}
          </div>
        </div>
        <div className="topbar-actions">
          <button
            className="icon-button"
            type="button"
            onClick={cycleTheme}
            aria-label={
              themeMode === "system"
                ? t.themeSystem
                : themeMode === "light"
                  ? t.themeLight
                  : t.themeDark
            }
            title={
              themeMode === "system"
                ? t.themeSystem
                : themeMode === "light"
                  ? t.themeLight
                  : t.themeDark
            }
          >
            {effectiveTheme === "dark" ? "☾" : "☀"}
          </button>
          <button
            className="language-button"
            type="button"
            onClick={() => setLocale((value) => (value === "ru" ? "en" : "ru"))}
            aria-label={t.language}
          >
            {locale.toUpperCase()}
          </button>
        </div>
      </header>

      {error && (
        <div
          className="notice"
          role="status"
        >
          <span>{error}</span>
          <button type="button" onClick={() => setError("")} aria-label="Close">
            ×
          </button>
        </div>
      )}

      <section className="workspace">
        <div className="group-row">
          {teams.length > 0 ? (
            <label className="team-select">
              <span>{t.chooseTeam}</span>
              <select
                value={teamId ?? ""}
                onChange={(event) => {
                  setError("");
                  setCalendar(null);
                  setTeamId(Number(event.target.value));
                }}
              >
                {teams.map((team) => (
                  <option key={team.chat_id} value={team.chat_id}>
                    {team.title}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <div className="empty-panel">{t.noTeams}</div>
          )}
        </div>

        {teamId !== null && (
          <>
            <nav className="tabs" aria-label="Application sections">
              {(["calendar", "common", "people"] as const).map((value) => (
                <button
                  key={value}
                  type="button"
                  className={tab === value ? "tab active" : "tab"}
                  onClick={() => setTab(value)}
                >
                  {t[value]}
                </button>
              ))}
            </nav>

            {calendarLoading && <div className="loading-line">{t.loading}</div>}

            {calendar && tab === "calendar" && (
              <section className="panel calendar-panel">
                <div className="month-heading">
                  <button
                    className="icon-button"
                    type="button"
                    aria-label={t.monthPrevious}
                    disabled={monthIndex(visibleMonth) <= minimumMonth}
                    onClick={() =>
                      setVisibleMonth(
                        (month) =>
                          new Date(month.getFullYear(), month.getMonth() - 1, 1),
                      )
                    }
                  >
                    ‹
                  </button>
                  <h2>{formatMonth(visibleMonth, locale)}</h2>
                  <button
                    className="icon-button"
                    type="button"
                    aria-label={t.monthNext}
                    disabled={monthIndex(visibleMonth) >= maximumMonth}
                    onClick={() =>
                      setVisibleMonth(
                        (month) =>
                          new Date(month.getFullYear(), month.getMonth() + 1, 1),
                      )
                    }
                  >
                    ›
                  </button>
                </div>

                <div className="calendar-grid" role="grid">
                  {t.dayNames.map((dayName) => (
                    <div className="weekday" key={dayName} role="columnheader">
                      {dayName}
                    </div>
                  ))}
                  {cells.map((day, index) => {
                    if (!day) {
                      return <div className="day-empty" key={`empty-${index}`} />;
                    }
                    const key = dateKey(day);
                    const isToday = key === calendar.window.start;
                    const enabled =
                      key >= calendar.window.start && key <= calendar.window.end;
                    const selected = key === selectedDate;
                    const hasAvailability = Object.values(
                      calendar.days[key] ?? {},
                    ).some((ranges) => ranges.length > 0);
                    const classes = [
                      "day-button",
                      enabled ? "" : "day-disabled",
                      isToday ? "day-today" : "",
                      selected ? "day-selected" : "",
                      hasAvailability ? "day-has-slots" : "",
                    ]
                      .filter(Boolean)
                      .join(" ");
                    return (
                      <button
                        key={key}
                        className={classes}
                        type="button"
                        role="gridcell"
                        disabled={!enabled}
                        aria-pressed={selected}
                        onClick={() => setSelectedDate(key)}
                      >
                        <span>{day.getDate()}</span>
                        {hasAvailability && <i aria-hidden="true" />}
                      </button>
                    );
                  })}
                </div>

                <div className="date-detail">
                  <div className="section-heading">
                    <div>
                      <span className="eyebrow">{t.selectedDay}</span>
                      <h3>{formatDate(selectedDate, locale)}</h3>
                    </div>
                  </div>
                  <div className="availability-options">
                    <h4>{t.yourSlots}</h4>
                    <div className="slot-list">
                      {availableSlots.map((range) => {
                        const selected = myAvailability.some((item) =>
                          sameRange(item, range),
                        );
                        const isCustom = !DEFAULT_SLOTS.some((item) =>
                          sameRange(item, range),
                        );
                        return (
                          <div className="slot-row" key={rangeLabel(range)}>
                            <button
                              className={
                                selected ? "slot-button slot-selected" : "slot-button"
                              }
                              type="button"
                              aria-pressed={selected}
                              onClick={() => void toggleAvailability(range)}
                            >
                              <span className="slot-check">
                                {selected ? "✓" : ""}
                              </span>
                              {rangeLabel(range)}
                            </button>
                            {isCustom && (
                              <button
                                className="remove-slot"
                                type="button"
                                onClick={() => void removeCustomSlot(range)}
                                aria-label={`${t.remove} ${rangeLabel(range)}`}
                              >
                                ×
                              </button>
                            )}
                          </div>
                        );
                      })}
                    </div>

                    <form className="custom-slot-form" onSubmit={addCustomSlot}>
                      <h4>{t.addCustom}</h4>
                      <div className="time-inputs">
                        <label>
                          <span>{t.start}</span>
                          <input
                            type="time"
                            value={customStart}
                            onChange={(event) => setCustomStart(event.target.value)}
                            required
                          />
                        </label>
                        <label>
                          <span>{t.end}</span>
                          <input
                            type="time"
                            value={customEnd}
                            onChange={(event) => setCustomEnd(event.target.value)}
                            required
                          />
                        </label>
                        <button className="primary-button" type="submit">
                          {t.add}
                        </button>
                      </div>
                    </form>
                  </div>

                  <div className="member-availability">
                    <h4>{t.everyone}</h4>
                    {calendar.members.map((member) => {
                      const ranges =
                        selectedAvailability[String(member.user_id)] ?? [];
                      return (
                        <div className="member-row" key={member.user_id}>
                          <span className="member-avatar">
                            {member.name.slice(0, 1).toUpperCase()}
                          </span>
                          <span className="member-name">{member.name}</span>
                          <span className="member-times">
                            {ranges.length > 0
                              ? ranges.map(rangeLabel).join(", ")
                              : "—"}
                          </span>
                        </div>
                      );
                    })}
                    {calendar.members.length === 0 && (
                      <p className="muted">{t.noAvailability}</p>
                    )}
                  </div>
                </div>
              </section>
            )}

            {calendar && tab === "common" && (
              <section className="panel list-panel">
                <h2>{t.common}</h2>
                {Object.keys(calendar.common).length === 0 ? (
                  <p className="muted">{t.emptyCommon}</p>
                ) : (
                  <div className="common-list">
                    {Object.entries(calendar.common)
                      .sort(([left], [right]) => left.localeCompare(right))
                      .map(([day, ranges]) => (
                        <article className="common-day" key={day}>
                          <div className="common-date">{formatDate(day, locale)}</div>
                          <div className="range-chips">
                            {ranges.map((range) => (
                              <span className="range-chip" key={rangeLabel(range)}>
                                {rangeLabel(range)}
                              </span>
                            ))}
                          </div>
                        </article>
                      ))}
                  </div>
                )}
              </section>
            )}

            {calendar && tab === "people" && (
              <section className="panel list-panel">
                <div className="section-heading">
                  <h2>{t.people}</h2>
                  <button
                    className="text-button danger"
                    type="button"
                    onClick={() => void leaveTeam()}
                  >
                    {t.leave}
                  </button>
                </div>
                {calendar.members.length === 0 ? (
                  <p className="muted">{t.emptyPeople}</p>
                ) : (
                  <div className="people-list">
                    {calendar.members.map((member) => (
                      <div className="member-row" key={member.user_id}>
                        <span className="member-avatar">
                          {member.name.slice(0, 1).toUpperCase()}
                        </span>
                        <span className="member-name">{member.name}</span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </section>
    </main>
  );
}
