import type { IconName } from '../parts/Icon.svelte';

export type PageName =
  | 'overview'
  | 'campaigns'
  | 'channels'
  | 'followers'
  | 'settings'
  | 'diagnostics'
  | 'help';

export interface Page {
  name: PageName & IconName;
  /** The path of its title in the translation. */
  title: string;
  /** Narrow windows only have space for some pages, the others are linked from the settings. */
  secondary?: boolean;
}

export const PAGES: Page[] = [
  { name: 'overview', title: 'gui.web.overview' },
  { name: 'campaigns', title: 'gui.web.campaigns' },
  { name: 'channels', title: 'gui.channels.name' },
  { name: 'followers', title: 'gui.tabs.followers' },
  { name: 'settings', title: 'gui.tabs.settings' },
  { name: 'diagnostics', title: 'gui.web.diagnostics', secondary: true },
  { name: 'help', title: 'gui.tabs.help', secondary: true },
];
