import type { CurrentDrop } from './protocol';

/** Seconds left of the current minute, counted down since the time the state arrived. */
export function secondsLeft(drop: CurrentDrop, elapsedMs: number): number {
  if (!drop.counting) return drop.seconds;
  return Math.max(0, drop.seconds - Math.floor(elapsedMs / 1000));
}

/** The same rule as MinuteCountdown.remaining: the current minute is counted in seconds. */
export function remainingSeconds(minutes: number, seconds: number): number {
  const fullMinutes = seconds < 60 && minutes > 0 ? minutes - 1 : minutes;
  return fullMinutes * 60 + (seconds % 60);
}

export function formatDuration(totalSeconds: number): string {
  const pad = (value: number): string => String(value).padStart(2, '0');
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor(totalSeconds / 60) % 60;
  return `${hours}:${pad(minutes)}:${pad(totalSeconds % 60)}`;
}

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const timeOnly = new Intl.DateTimeFormat(undefined, { timeStyle: 'medium' });
const number = new Intl.NumberFormat();

export const formatDateTime = (time: number): string => dateTime.format(time);
export const formatTime = (time: number): string => timeOnly.format(time);
export const formatNumber = (value: number): string => number.format(value);
export const formatPercent = (value: number): string => `${(value * 100).toFixed(1)}%`;
