import { ApiError } from "./api";

export type Locale = "ru" | "en";

export const messages = {
  ru: {
    title: "Meet Me",
    calendar: "Календарь",
    common: "Общее время",
    people: "Участники",
    chooseTeam: "Выберите группу",
    noTeams: "Пока нет групп. Откройте приложение по ссылке-приглашению из группы.",
    loading: "Загружаем…",
    retry: "Повторить",
    close: "Закрыть",
    today: "Сегодня",
    monthPrevious: "Предыдущий месяц",
    monthNext: "Следующий месяц",
    selectedDay: "Выбранная дата",
    yourSlots: "Ваше свободное время",
    everyone: "Отметки участников",
    noAvailability: "Пока никто не отметил свободное время.",
    addCustom: "Добавить свой интервал",
    start: "Начало",
    end: "Конец",
    add: "Добавить",
    cancel: "Отмена",
    remove: "Удалить",
    removeSlotConfirm: "Удалить интервал и его отметки в календаре?",
    leave: "Выйти из группы",
    leaveConfirm: "Выйти из этой группы? Ваши отметки будут удалены.",
    emptyCommon: "Общего свободного времени пока нет.",
    emptyPeople: "В группе пока нет участников.",
    themeSystem: "Тема: системная",
    themeLight: "Тема: светлая",
    themeDark: "Тема: тёмная",
    language: "Язык",
    dayNames: ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
    invalidTime: "Укажите время окончания позже времени начала.",
  },
  en: {
    title: "Meet Me",
    calendar: "Calendar",
    common: "Common time",
    people: "Members",
    chooseTeam: "Choose a group",
    noTeams: "No groups yet. Open the app using an invitation link from a group.",
    loading: "Loading…",
    retry: "Retry",
    close: "Close",
    today: "Today",
    monthPrevious: "Previous month",
    monthNext: "Next month",
    selectedDay: "Selected date",
    yourSlots: "Your availability",
    everyone: "Members' availability",
    noAvailability: "No one has marked availability yet.",
    addCustom: "Add a custom interval",
    start: "Start",
    end: "End",
    add: "Add",
    cancel: "Cancel",
    remove: "Remove",
    removeSlotConfirm: "Remove this interval and its calendar entries?",
    leave: "Leave group",
    leaveConfirm: "Leave this group? Your availability will be removed.",
    emptyCommon: "There is no shared availability yet.",
    emptyPeople: "There are no members in this group yet.",
    themeSystem: "Theme: system",
    themeLight: "Theme: light",
    themeDark: "Theme: dark",
    language: "Language",
    dayNames: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    invalidTime: "End time must be later than start time.",
  },
} as const;

export function errorMessage(error: unknown, locale: Locale): string {
  const message =
    error instanceof Error ? error.message : "Something went wrong.";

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
    "Could not reach the server. Check your connection.":
      "Не удалось связаться с сервером. Проверьте подключение.",
    "The server returned an invalid response.":
      "Сервер вернул некорректный ответ.",
    "Request failed.": "Не удалось выполнить запрос.",
    "Invite token is required.": "В ссылке отсутствует приглашение.",
    "Something went wrong.": "Произошла ошибка. Попробуйте ещё раз.",
  };
  const detail = locale === "ru" ? translations[message] ?? message : message;
  return error instanceof ApiError && error.status && message === "Request failed."
    ? `${detail} (${error.status})`
    : detail;
}
