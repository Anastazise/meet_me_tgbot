export {};

declare global {
  interface TelegramUser {
    id: number;
    language_code?: string;
  }

  interface TelegramWebApp {
    initData: string;
    initDataUnsafe?: {
      user?: TelegramUser;
    };
    colorScheme?: "light" | "dark";
    ready(): void;
    expand(): void;
    onEvent(event: "themeChanged", handler: () => void): void;
    offEvent(event: "themeChanged", handler: () => void): void;
  }

  interface Window {
    Telegram?: {
      WebApp: TelegramWebApp;
    };
  }
}
