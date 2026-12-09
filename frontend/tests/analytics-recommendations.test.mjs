import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createApiClient } from '../src/services/apiClient.js';
import {
  isListingActive,
  matchCareerRecommendations,
  normalizeBackendRecommendations,
  normalizeWorkMode,
} from '../src/utils/recommendations.js';

const ok = data => ({ ok: true, status: 200, json: async () => data });

test('analytics client fetches public summary without auth and validates shape', async () => {
  let seen;
  const sample = {
    generated_at: '2026-12-06T06:00:00Z',
    hackathons_total: 42,
    hackathons_upcoming: 12,
    hackathons_live: 18,
    hackathons_by_category: { college: 10, startup: 8 },
    hackathons_by_category_status: 'available',
    active_jobs_14d: { value: null, status: 'unavailable', reason: 'jobs table does not exist yet' },
    indexed_colleges: 54522,
    freshness: {
      latest_hackathon_collected_at: '2026-12-06T05:30:00Z',
      hackathons_collected_last_24h: 5,
      hackathons_collected_last_7d: 21,
      status: 'available',
      last_successful_ingest_by_area: null,
      ingest_runs_status: 'no_successful_runs',
    },
  };
  const client = createApiClient('/api', async (url, options) => {
    seen = { url, options };
    return ok(sample);
  });

  const result = await client.analytics();
  assert.equal(seen.url, '/api/analytics/summary');
  assert.equal(seen.options.headers.Authorization, undefined);
  assert.equal(result.indexed_colleges, 54522);
  assert.equal(result.active_jobs_14d.value, null);

  const badClient = createApiClient('/api', async () => ok({ hackathons_total: 'bad' }));
  await assert.rejects(badClient.analytics(), /Invalid analytics summary/);
});

test('work mode normalization maps equivalent remote and onsite labels', () => {
  assert.equal(normalizeWorkMode('Online'), 'remote');
  assert.equal(normalizeWorkMode('Remote'), 'remote');
  assert.equal(normalizeWorkMode('In-Person'), 'onsite');
  assert.equal(normalizeWorkMode('on-site'), 'onsite');
  assert.equal(normalizeWorkMode('Hybrid'), 'hybrid');
});

test('career recommendations filter expired 14-day/closed items and rank deterministic matches', () => {
  const now = Date.UTC(2026, 11, 6, 12, 0, 0);
  const recent = new Date(now - 2 * 24 * 60 * 60 * 1000).toISOString();
  const stale = new Date(now - 16 * 24 * 60 * 60 * 1000).toISOString();

  const listings = [
    {
      id: 'job-1',
      title: 'Junior React Engineer',
      employer: 'Acme Labs',
      location: 'Bengaluru, India',
      remote_mode: 'remote',
      skills: ['React', 'TypeScript'],
      compensation: '8 LPA',
      posted_at: recent,
      apply_url: 'https://example.com/apply/1',
      source: 'Verified Board',
    },
    {
      id: 'job-2',
      title: 'Backend Python Intern',
      employer: 'Beta Corp',
      location: 'Mumbai',
      remote_mode: 'onsite',
      skills: ['Python'],
      posted_at: recent,
      apply_url: 'javascript:alert(1)',
    },
    {
      id: 'job-stale',
      title: 'React Developer',
      employer: 'Old Co',
      location: 'Bengaluru',
      remote_mode: 'remote',
      posted_at: stale,
    },
    {
      id: 'job-closed',
      title: 'React Developer',
      employer: 'Closed Co',
      location: 'Bengaluru',
      remote_mode: 'remote',
      posted_at: recent,
      closes_at: new Date(now - 60_000).toISOString(),
    },
  ];

  assert.equal(isListingActive(listings[0], now), true);
  assert.equal(isListingActive(listings[2], now), false);
  assert.equal(isListingActive(listings[3], now), false);

  const prefs = { preferred_location: 'Bengaluru', preferred_mode: 'Online', interests: 'react, python' };
  const matches = matchCareerRecommendations(listings, prefs, 'job', { now });

  assert.equal(matches.length, 2);
  assert.equal(matches[0].id, 'job-1');
  assert.equal(matches[0].relevanceScore, 9);
  assert.equal(matches[0].applyUrl, 'https://example.com/apply/1');
  assert.equal(matches[0].isFresh, true);
  assert.deepEqual(matches[0].reasons, [
    'Matches your preferred location',
    'Matches your preferred mode',
    'Matches your interests: react',
    'Posted within 14 days',
  ]);
  assert.equal(matches[1].id, 'job-2');
  assert.equal(matches[1].applyUrl, null);
});

test('normalizeBackendRecommendations supports both event-only and cross-entity payloads', () => {
  const normalized = normalizeBackendRecommendations({
    data: [
      { event: { id: 10, title: 'Hackathon Alpha' }, reasons: ['Matches your interests: ai'], relevance_score: 2 },
      { entity_type: 'internship', id: 'int-1', title: 'ML Intern', employer: 'OpenLab', reasons: ['Matches your mode'], relevance_score: 3 },
    ],
    jobs: [
      { id: 'job-9', title: 'Platform Engineer (Fresher)', employer: 'CloudScale', reasons: ['Matches your interests: python'], relevance_score: 2 },
    ],
  });

  assert.equal(normalized.hackathons.length, 1);
  assert.equal(normalized.hackathons[0].event.title, 'Hackathon Alpha');
  assert.equal(normalized.internships.length, 1);
  assert.equal(normalized.internships[0].title, 'ML Intern');
  assert.equal(normalized.jobs.length, 1);
  assert.equal(normalized.jobs[0].title, 'Platform Engineer (Fresher)');
});

test('LivePlatform includes public analytics cards, route, and job/internship recommendations UI', () => {
  const live = readFileSync(new URL('../src/LivePlatform.jsx', import.meta.url), 'utf8');
  assert.match(live, /path="\/analytics"/);
  assert.match(live, /NavLink to="\/analytics"/);
  assert.match(live, /Verified hackathons/);
  assert.match(live, /Active 14-day jobs/);
  assert.match(live, /Indexed AISHE colleges/);
  assert.match(live, /Collection freshness/);
  assert.match(live, /Recommended for you/);
  assert.match(live, /CareerRecommendationCard/);
  assert.match(live, /Browse \{isInternship \? 'internships' : 'jobs'\}/);
});
