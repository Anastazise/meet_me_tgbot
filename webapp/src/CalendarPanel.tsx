import { useState } from "react";
import type { FormEvent } from "react";

import type { CalendarData, TimeRange } from "./api";
import {
  calendarCells,
  dateKey,
  formatDate,
  formatMonth,
  localDate,
  monthIndex,
  rangeLabel,
  sameRange,
} from "./calendar";
import { messages } from "./i18n";
import type { Locale } from "./i18n";

const DEFAULT_SLOTS: TimeRange[] = [
  { start: "09:00", end: "12:00" },
  { start: "12:00", end: "17:00" },
  { start: "17:00", end: "21:00" },
];

interface CalendarPanelProps {
  calendar: CalendarData;
  userId: number;
  locale: Locale;
  hidden: boolean;
  disabled: boolean;
  onToggle: (day: string, range: TimeRange, available: boolean) => void;
  onAdd: (day: string, range: TimeRange) => Promise<boolean>;
  onRemove: (range: TimeRange) => void;
  onInvalidTime: () => void;
}

export default function CalendarPanel({
  calendar, userId, locale, hidden, disabled, onToggle, onAdd, onRemove, onInvalidTime,
}: CalendarPanelProps) {
  const { start, end } = calendar.window;
  const [pickedDate, setSelectedDate] = useState(start);
  const [pickedMonth, setVisibleMonth] = useState(() => localDate(start));
  const selectedDate = pickedDate >= start && pickedDate <= end ? pickedDate : start;
  const minimumMonth = monthIndex(localDate(start));
  const maximumMonth = monthIndex(localDate(end));
  const visibleMonth = monthIndex(pickedMonth) >= minimumMonth &&
    monthIndex(pickedMonth) <= maximumMonth ? pickedMonth : localDate(start);
  const cells = calendarCells(visibleMonth);
  const selectedAvailability = calendar.days[selectedDate] ?? {};
  const myAvailability = selectedAvailability[String(userId)] ?? [];
  const slots = [
    ...DEFAULT_SLOTS.map((range) => ({ range, isCustom: false })),
    ...calendar.custom_slots
      .filter((range) => !DEFAULT_SLOTS.some((slot) => sameRange(slot, range)))
      .map((range) => ({ range, isCustom: true })),
  ];
  const t = messages[locale];

  async function addCustomSlot(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;

    const form = event.currentTarget;
    const values = new FormData(form);
    const start = String(values.get("start") ?? "");
    const end = String(values.get("end") ?? "");
    if (!start || !end || start >= end) {
      onInvalidTime();
      return;
    }
    if (await onAdd(selectedDate, { start, end })) form.reset();
  }

  return (
    <section className="panel calendar-panel" hidden={hidden}>
      <div className="month-heading">
        <button
          className="icon-button"
          type="button"
          aria-label={t.monthPrevious}
          disabled={monthIndex(visibleMonth) <= minimumMonth}
          onClick={() =>
            setVisibleMonth(new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() - 1, 1))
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
            setVisibleMonth(new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1))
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
            {slots.map(({ range, isCustom }) => {
              const selected = myAvailability.some((item) =>
                sameRange(item, range),
              );
              return (
                <div className="slot-row" key={rangeLabel(range)}>
                  <button
                    className={
                      selected ? "slot-button slot-selected" : "slot-button"
                    }
                    type="button"
                    disabled={disabled}
                    aria-pressed={selected}
                    onClick={() => onToggle(selectedDate, range, !selected)}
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
                      disabled={disabled}
                      onClick={() => onRemove(range)}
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
                  name="start"
                  disabled={disabled}
                  required
                />
              </label>
              <label>
                <span>{t.end}</span>
                <input
                  type="time"
                  name="end"
                  disabled={disabled}
                  required
                />
              </label>
              <button className="primary-button" type="submit" disabled={disabled}>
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
  );
}
