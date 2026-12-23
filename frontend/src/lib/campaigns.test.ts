import { describe, expect, it } from 'vitest';
import { campaignStatus, defaultFilters, isVisible, upNext } from './campaigns';
import type { Campaign, Drop, Settings } from './protocol';

const NOW = 1000;

function drop(values: Partial<Drop> = {}): Drop {
  return {
    id: 'drop',
    rewards: [],
    minutes: 0,
    required_minutes: 60,
    claimed: false,
    claimable: false,
    starts_at: 0,
    ends_at: 2000,
    ...values,
  };
}

function campaign(values: Partial<Campaign> = {}): Campaign {
  return {
    id: 'campaign',
    name: 'Season',
    game: 'Game',
    image: '',
    link_url: '',
    eligible: true,
    valid: true,
    starts_at: 0,
    ends_at: 2000,
    channels: [],
    drops: [drop()],
    ...values,
  };
}

function settings(values: Partial<Settings> = {}): Settings {
  return { priority_mode: 'priority_only', priority: ['Game'], exclude: [], ...values } as Settings;
}

describe('campaignStatus', () => {
  it('follows the time', () => {
    expect(campaignStatus(campaign({ starts_at: NOW + 1 }), NOW)).toBe('upcoming');
    expect(campaignStatus(campaign({ starts_at: NOW }), NOW)).toBe('active');
    expect(campaignStatus(campaign({ ends_at: NOW }), NOW)).toBe('expired');
    expect(campaignStatus(campaign({ valid: false }), NOW)).toBe('expired');
  });
});

describe('isVisible', () => {
  const none = { not_linked: false, upcoming: false, expired: false, excluded: false, finished: false };
  const visible = (
    values: Partial<Campaign>,
    filters = {},
    changes: Partial<Settings> = {},
    text = '',
  ): boolean => isVisible(campaign(values), { ...none, ...filters }, settings(changes), text, NOW);

  it('shows active campaigns of wanted games', () => {
    expect(visible({})).toBe(true);
    expect(visible({ game: 'Other' })).toBe(false);
    expect(visible({ game: 'Other' }, { excluded: true })).toBe(true);
    expect(visible({ game: 'Other' }, {}, { priority_mode: 'ending_soonest' })).toBe(true);
    expect(
      visible({ game: 'Other' }, {}, { priority_mode: 'ending_soonest', exclude: ['Other'] }),
    ).toBe(false);
  });

  it('leaves out excluded games, even if they have a priority', () => {
    expect(visible({}, {}, { exclude: ['Game'] })).toBe(false);
    expect(visible({}, {}, { exclude: ['Game'], priority_mode: 'ending_soonest' })).toBe(false);
    expect(upNext([campaign()], settings({ exclude: ['Game'] }), undefined, NOW)).toEqual([]);
  });

  it.each([
    ['not_linked', { eligible: false }],
    ['upcoming', { starts_at: NOW + 1 }],
    ['expired', { ends_at: NOW - 1 }],
    ['finished', { drops: [drop({ claimed: true })] }],
  ])('needs the filter %s', (filter, values) => {
    expect(visible(values)).toBe(false);
    expect(visible(values, { [filter]: true })).toBe(true);
  });

  it('never shows campaigns that need a subscription', () => {
    const everything = { not_linked: true, upcoming: true, expired: true, excluded: true, finished: true };
    expect(visible({ drops: [drop({ required_minutes: 0 })] }, everything)).toBe(false);
  });

  it('searches in the name and the game', () => {
    expect(visible({}, {}, {}, ' sEaS')).toBe(true);
    expect(visible({}, {}, {}, 'game')).toBe(true);
    expect(visible({}, {}, {}, 'nothing')).toBe(false);
  });
});

it('shows not linked campaigns by default only when mining the priority list', () => {
  expect(defaultFilters('priority_only').not_linked).toBe(true);
  expect(defaultFilters('ending_soonest').not_linked).toBe(false);
});

it('sorts the next campaigns by priority, then by their end', () => {
  const campaigns = [
    campaign({ id: 'current' }),
    campaign({ id: 'late', game: 'B', ends_at: 5000 }),
    campaign({ id: 'soon', game: 'C', ends_at: 3000 }),
    campaign({ id: 'first', game: 'A', ends_at: 9000 }),
    campaign({ id: 'done', game: 'A', drops: [drop({ claimed: true })] }),
    campaign({ id: 'unlinked', game: 'A', eligible: false }),
  ];
  const result = upNext(
    campaigns,
    settings({ priority_mode: 'ending_soonest', priority: ['A'] }),
    'current',
    NOW,
  );
  expect(result.map(({ id }) => id)).toEqual(['first', 'soon', 'late']);
});
