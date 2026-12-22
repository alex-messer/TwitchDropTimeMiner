/** The names of the files in the folder "lang", which are what the user selects from. */
const CODES: Record<string, string> = {
  Indonesian: 'id',
  Dansk: 'da',
  Deutsch: 'de',
  Español: 'es',
  Français: 'fr',
  Italiano: 'it',
  Magyar: 'hu',
  Nederlandse: 'nl',
  Norsk: 'no',
  Polski: 'pl',
  Português: 'pt',
  Română: 'ro',
  Türkçe: 'tr',
  Čeština: 'cs',
  Русский: 'ru',
  Українська: 'uk',
  العربية: 'ar',
  日本語: 'ja',
  简体中文: 'zh-Hans',
  繁體中文: 'zh-Hant',
};

export const languageCode = (name: string): string => CODES[name] ?? 'en';
export const isRightToLeft = (name: string): boolean => languageCode(name) === 'ar';
