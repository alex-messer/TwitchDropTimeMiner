import type { Campaign, Drop, PriorityMode, Settings } from './protocol';

export interface Filters {
  not_linked: boolean;
  upcoming: boolean;
  expired: boolean;
  excluded: boolean;
  finished: boolean;
}

export type CampaignStatus = 'active' | 'upcoming' | 'expired';

export function campaignStatus(campaign: Campaign, now: number): CampaignStatus {
  if (!campaign.valid || now >= campaign.ends_at) return 'expired';
  return now < campaign.starts_at ? 'upcoming' : 'active';
}

export function claimedDrops(campaign: Campaign): number {
  return campaign.drops.filter((drop) => drop.claimed).length;
}

function isFinished(campaign: Campaign): boolean {
  return campaign.drops.every((drop) => drop.claimed || drop.required_minutes <= 0);
}

function isWanted(game: string, settings: Settings): boolean {
  if (settings.exclude.includes(game)) return false;
  return settings.priority_mode !== 'priority_only' || settings.priority.includes(game);
}

function matchesStatus(campaign: Campaign, filters: Filters, now: number): boolean {
  const status = campaignStatus(campaign, now);
  return status === 'active' || filters[status];
}

function matchesText(campaign: Campaign, text: string): boolean {
  const needle = text.trim().toLowerCase();
  return `${campaign.game}\n${campaign.name}`.toLowerCase().includes(needle);
}

export function isVisible(
  campaign: Campaign,
  filters: Filters,
  settings: Settings,
  text: string,
  now: number,
): boolean {
  return (
    // campaigns that only need a subscription can't be mined
    campaign.drops.some((drop) => drop.required_minutes > 0) &&
    (filters.not_linked || campaign.eligible) &&
    matchesStatus(campaign, filters, now) &&
    (filters.excluded || isWanted(campaign.game, settings)) &&
    (filters.finished || !isFinished(campaign)) &&
    matchesText(campaign, text)
  );
}

export function defaultFilters(mode: PriorityMode): Filters {
  return {
    not_linked: mode === 'priority_only',
    upcoming: true,
    expired: false,
    excluded: false,
    finished: false,
  };
}

/** The campaigns that can be mined after the current one, the likely next one first. */
export function upNext(
  campaigns: Iterable<Campaign>,
  settings: Settings,
  currentId: string | undefined,
  now: number,
): Campaign[] {
  const rank = (campaign: Campaign): number => {
    const index = settings.priority.indexOf(campaign.game);
    return index < 0 ? settings.priority.length : index;
  };
  return [...campaigns]
    .filter(
      (campaign) =>
        campaign.id !== currentId &&
        campaign.eligible &&
        campaignStatus(campaign, now) === 'active' &&
        isWanted(campaign.game, settings) &&
        !isFinished(campaign),
    )
    .sort((a, b) => rank(a) - rank(b) || a.ends_at - b.ends_at);
}

export function rewardsText(rewards: Drop['rewards']): string {
  return rewards.map((reward) => reward.name).join(', ');
}
