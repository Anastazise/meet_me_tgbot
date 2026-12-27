import { useEffect, useRef, useState } from "react";

import { ApiError, apiRequest } from "./api";
import type { Profile, Team } from "./api";
import { messages } from "./i18n";
import type { Locale } from "./i18n";
import Notice from "./Notice";
import TeamWorkspace from "./TeamWorkspace";
import type { Tab } from "./TeamWorkspace";

type ThemeMode = "system" | "light" | "dark";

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

async function openWorkspace() {
  const profile = await apiRequest<Profile>("/api/me");
  const url = new URL(window.location.href);
  const invite = url.searchParams.get("invite");
  let invitedTeamId: number | null = null;
  let inviteError: Error | null = null;
  let retryInvite = false;

  if (invite !== null) {
    try {
      const joined = await apiRequest<{ team_id: number }>("/api/join", {
        method: "POST",
        body: JSON.stringify({ invite_token: invite }),
      });
      invitedTeamId = joined.team_id;
    } catch (error) {
      inviteError = error as Error;
      retryInvite = !(error instanceof ApiError && error.status &&
        error.status >= 400 && error.status < 500 && error.status !== 429);
    }
  }

  const teams = await apiRequest<Team[]>("/api/teams");
  if (invite !== null && !retryInvite) {
    url.searchParams.delete("invite");
    window.history.replaceState(window.history.state, "", url);
  }

  const invitedTeam = teams.find((team) => team.chat_id === invitedTeamId);
  return {
    profile,
    teams,
    teamId: invitedTeam?.chat_id ?? teams[0]?.chat_id ?? null,
    inviteError,
    retryInvite,
  };
}

export default function App() {
  const [locale, setLocale] = useState<Locale>(getInitialLocale);
  const [themeMode, setThemeMode] = useState<ThemeMode>(getInitialTheme);
  const [systemTheme, setSystemTheme] = useState<"light" | "dark">(getTelegramTheme);
  const [workspace, setWorkspace] = useState<Awaited<ReturnType<typeof openWorkspace>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [openError, setOpenError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<Tab>("calendar");
  const opening = useRef<ReturnType<typeof openWorkspace> | null>(null);
  const profile = workspace?.profile;
  const teams = workspace?.teams ?? [];
  const teamId = workspace?.teamId ?? null;
  const t = messages[locale];
  const effectiveTheme = themeMode === "system" ? systemTheme : themeMode;

  useEffect(() => {
    window.localStorage.setItem("meet-me.locale", locale);
    document.documentElement.lang = locale;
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
    if (!loading) return;
    let active = true;
    opening.current ??= openWorkspace();
    void opening.current.then(
      (data) => {
        if (active) {
          setWorkspace(data);
          setLoading(false);
        }
      },
      (error: Error) => {
        if (active) {
          setOpenError(error);
          setLoading(false);
        }
      },
    );
    return () => { active = false; };
  }, [loading]);

  function retryWorkspace() {
    opening.current = null;
    setOpenError(null);
    setLoading(true);
  }

  function cycleTheme() {
    setThemeMode((current) => {
      if (current === "system") return "light";
      if (current === "light") return "dark";
      return "system";
    });
  }

  function selectTeam(id: number) {
    setWorkspace((current) => current && { ...current, teamId: id });
  }

  function leaveTeam(id: number) {
    setWorkspace((current) => {
      if (!current) return current;
      const teams = current.teams.filter((team) => team.chat_id !== id);
      return { ...current, teams, teamId: teams[0]?.chat_id ?? null };
    });
  }

  if (loading) {
    return <main className="page-state" role="status">{t.loading}</main>;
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


      {openError && (
        <Notice
          locale={locale}
          error={openError}
          onRetry={window.Telegram?.WebApp?.initData ? retryWorkspace : undefined}
        />
      )}
      {workspace?.inviteError && (
        <Notice
          locale={locale}
          error={workspace.inviteError}
          onRetry={workspace.retryInvite && !busy ? retryWorkspace : undefined}
          onClose={() => setWorkspace((current) => current && { ...current, inviteError: null })}
        />
      )}

      {workspace && (
        <section className="workspace">
          <div className="group-row">
            {teams.length > 0 ? (
              <label className="team-select">
                <span>{t.chooseTeam}</span>
                <select
                  value={teamId ?? ""}
                  disabled={busy}
                  onChange={(event) => selectTeam(Number(event.target.value))}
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
            <TeamWorkspace
              key={teamId}
              teamId={teamId}
              userId={workspace.profile.id}
              locale={locale}
              tab={tab}
              onTabChange={setTab}
              onBusyChange={setBusy}
              onLeave={leaveTeam}
            />
          )}
        </section>
      )}
    </main>
  );
}
