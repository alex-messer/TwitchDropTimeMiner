/** What the server sends. This has to match web_state.py and webui.py. */

export interface Reward {
  name: string;
  image: string;
}

export interface Drop {
  id: string;
  rewards: Reward[];
  minutes: number;
  required_minutes: number;
  claimed: boolean;
  claimable: boolean;
  starts_at: number;
  ends_at: number;
}

export interface Campaign {
  id: string;
  name: string;
  game: string;
  image: string;
  link_url: string;
  eligible: boolean;
  valid: boolean;
  starts_at: number;
  ends_at: number;
  channels: string[];
  drops: Drop[];
}

export interface Channel {
  id: string;
  name: string;
  /** The id of the image, empty if it's unknown. */
  logo: string;
  status: 'online' | 'pending' | 'offline';
  game: string;
  viewers: number | null;
  drops: boolean;
  acl: boolean;
}

export interface Follower {
  id: string;
  name: string;
  /** The id of the image, empty if it's unknown. */
  logo: string;
  url: string;
  game: string;
  viewers: number | null;
  title: string;
  points: number | null;
  change: number | null;
  earned: number;
  claimed: number;
  streak: number;
  changed: boolean;
}

export interface Websocket {
  id: string;
  status: string;
  topics: number;
}

export interface LogLine {
  id: string;
  time: number;
  text: string;
}

export interface CurrentDrop {
  id: string;
  campaign_id: string;
  campaign: string;
  game: string;
  rewards: Reward[];
  progress: number;
  remaining_minutes: number;
  campaign_progress: number;
  campaign_remaining_minutes: number;
  claimed_drops: number;
  total_drops: number;
  /** Seconds left of the current minute. */
  seconds: number;
  counting: boolean;
}

export interface Login {
  status: string;
  user_id: number | null;
  can_logout: boolean;
  /** The login page, while the user has to log in. */
  url: string | null;
}

export type PriorityMode = 'priority_only' | 'ending_soonest' | 'low_avbl_first';

export type NotificationEvent = 'claimed_drop' | 'fatal_error';

export interface Notifications {
  /** Only the host is real, as long as it's the saved one. */
  webhook_url: string;
  webhook_events: NotificationEvent[];
  smtp_host: string;
  smtp_port: number;
  smtp_user: string;
  /** Replaced by a mask, as long as it's the saved one. */
  smtp_password: string;
  smtp_from: string;
  smtp_to: string;
  email_events: NotificationEvent[];
}

export interface Settings {
  language: string;
  web_dark_mode: boolean;
  auto_restart: boolean;
  autostart: boolean;
  autostart_tray: boolean;
  tray_notifications: boolean;
  autoclaim_points: boolean;
  extend_streaks: boolean;
  enable_badges_emotes: boolean;
  available_drops_check: boolean;
  priority_mode: PriorityMode;
  priority: string[];
  exclude: string[];
  proxy: string;
  notifications: Notifications;
}

export type BooleanSetting = {
  [Key in keyof Settings]: Settings[Key] extends boolean ? Key : never;
}[keyof Settings];

/** A part of the translation, see translate.py. */
export interface Texts {
  [key: string]: string | Texts;
}

export interface Values {
  title: string;
  texts: Texts;
  languages: string[];
  can_minimize: boolean;
  can_autostart: boolean;
  status: string;
  icon: string;
  login: Login;
  stale: boolean;
  games: string[];
  /** The result of the last test message. */
  notification_test: string;
  watching: string | null;
  selected: string | null;
  followers_status: string;
  drop: CurrentDrop | null;
  settings: Settings;
}

export interface Collections {
  channels: Channel;
  campaigns: Campaign;
  followers: Follower;
  websockets: Websocket;
  log: LogLine;
}

export type FullState = Values & { [Name in keyof Collections]: Collections[Name][] };

type Item = Collections[keyof Collections];

export type Update =
  | { kind: 'set'; section: keyof Values; value: Values[keyof Values] }
  | { kind: 'put'; section: keyof Collections; value: Item }
  | { kind: 'remove'; section: keyof Collections; id: string }
  | { kind: 'clear'; section: keyof Collections };

export type Message = { kind: 'state'; state: FullState } | { kind: 'updates'; updates: Update[] };

export type Command =
  | { name: 'switch_channel'; id: string | null }
  | { name: 'reload' | 'refresh_followers' | 'test_notification' | 'minimize' | 'logout' | 'quit' }
  | { name: 'open_url'; url: string }
  | { name: 'login'; address: string }
  | { name: 'set_setting'; key: keyof Settings; value: Settings[keyof Settings] };
