import { useCallback, useEffect, useRef, useState } from "react";

import { apiRequest } from "./api";
import type { CalendarData, TimeRange } from "./api";
import { formatDate, rangeLabel } from "./calendar";
import CalendarPanel from "./CalendarPanel";
import { messages } from "./i18n";
import type { Locale } from "./i18n";
import Notice from "./Notice";

export type Tab = "calendar" | "common" | "people";

interface TeamWorkspaceProps {
  teamId: number;
  userId: number;
  locale: Locale;
  tab: Tab;
  onTabChange: (tab: Tab) => void;
  onBusyChange: (busy: boolean) => void;
  onLeave: (id: number) => void;
}

export default function TeamWorkspace({
  teamId, userId, locale, tab, onTabChange, onBusyChange, onLeave,
}: TeamWorkspaceProps) {
  const [calendar, setCalendar] = useState<CalendarData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<Error | null>(null);
  const [editError, setEditError] = useState<Error | null>(null);
  const [invalidTime, setInvalidTime] = useState(false);
  const [busy, setBusy] = useState(false);
  const editing = useRef(false);
  const path = `/api/teams/${teamId}`;
  const t = messages[locale];

  const loadCalendar = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await apiRequest<CalendarData>(`${path}/calendar`, { signal });
      if (!signal?.aborted) setCalendar(data);
    } catch (error) {
      if (!signal?.aborted) setLoadError(error as Error);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    const controller = new AbortController();
    void loadCalendar(controller.signal);
    return () => controller.abort();
  }, [loadCalendar]);

  async function runEdit(edit: () => Promise<void>, refresh = true) {
    if (editing.current || loading || loadError) return false;
    editing.current = true;
    setBusy(true);
    onBusyChange(true);
    setEditError(null);
    setInvalidTime(false);
    let successful = false;
    try {
      await edit();
      successful = true;
    } catch (error) {
      setEditError(error as Error);
    } finally {
      if (refresh) await loadCalendar();
      onBusyChange(false);
      editing.current = false;
      setBusy(false);
    }
    return successful;
  }

  function putAvailability(day: string, range: TimeRange, available: boolean) {
    return apiRequest(`${path}/calendar/${day}/availability`, {
      method: "PUT",
      body: JSON.stringify({ ...range, available }),
    });
  }

  function toggleAvailability(day: string, range: TimeRange, available: boolean) {
    void runEdit(async () => {
      await putAvailability(day, range, available);
    });
  }

  function addCustomSlot(day: string, range: TimeRange) {
    return runEdit(async () => {
      await apiRequest(`${path}/custom-slots`, {
        method: "POST",
        body: JSON.stringify(range),
      });
      await putAvailability(day, range, true);
    });
  }

  function removeCustomSlot(range: TimeRange) {
    if (!window.confirm(t.removeSlotConfirm)) return;
    void runEdit(async () => {
      const query = new URLSearchParams({ start: range.start, end: range.end });
      await apiRequest(`${path}/custom-slots?${query}`, { method: "DELETE" });
    });
  }

  async function leaveTeam() {
    if (!window.confirm(t.leaveConfirm)) return;
    const left = await runEdit(async () => {
      await apiRequest(`${path}/membership`, { method: "DELETE" });
    }, false);
    if (left) onLeave(teamId);
  }

  const disabled = busy || loading || loadError !== null;
  return (
    <>
      <nav className="tabs" aria-label="Application sections">
        {(["calendar", "common", "people"] as const).map((value) => (
          <button
            key={value}
            type="button"
            className={tab === value ? "tab active" : "tab"}
            onClick={() => onTabChange(value)}
          >
            {t[value]}
          </button>
        ))}
      </nav>

      {(loading || busy) && <div className="loading-line" role="status">{t.loading}</div>}
      {loadError && <Notice locale={locale} error={loadError} onRetry={() => void loadCalendar()} />}
      {(editError || invalidTime) && (
        <Notice
          locale={locale}
          error={editError ?? t.invalidTime}
          onClose={() => {
            setEditError(null);
            setInvalidTime(false);
          }}
        />
      )}

      {calendar && (
        <CalendarPanel
          calendar={calendar}
          userId={userId}
          locale={locale}
          hidden={tab !== "calendar"}
          disabled={disabled}
          onToggle={toggleAvailability}
          onAdd={addCustomSlot}
          onRemove={removeCustomSlot}
          onInvalidTime={() => {
            setEditError(null);
            setInvalidTime(true);
          }}
        />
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
              disabled={disabled}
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
  );
}
