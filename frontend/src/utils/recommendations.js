/** Deterministic, explainable cross-entity recommendation helpers (hackathons, jobs, internships). */
import { safeEventUrl } from '../services/apiClient.js';

const FRESHNESS_WINDOW_MS = 14 * 24 * 60 * 60 * 1000;

export function normalizeText(value) {
  return String(value ?? '').toLowerCase().trim().replace(/\s+/g, ' ');
}

function tokenize(value) {
  return new Set(normalizeText(value).match(/\w+/g) || []);
}

export function normalizeWorkMode(value) {
  const norm = normalizeText(value);
  if (!norm) return '';
  if (['remote', 'online', 'work from home', 'wfh', 'virtual'].includes(norm)) return 'remote';
  if (['onsite', 'on-site', 'in-person', 'in person', 'offline'].includes(norm)) return 'onsite';
  if (norm === 'hybrid') return 'hybrid';
  return norm;
}

function parseTimestamp(value) {
  if (!value) return null;
  const parsed = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(String(value)) ? value : `${value}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function getListingDates(item) {
  const postedRaw = item?.posted_at ?? item?.published_at ?? item?.first_published_at ?? item?.created_at ?? null;
  const updatedRaw = item?.last_updated ?? item?.updated_at ?? item?.source_refreshed_at ?? null;
  const closesRaw = item?.closes_at ?? item?.closing_date ?? item?.deadline ?? null;
  return {
    postedRaw,
    updatedRaw,
    closesRaw,
    postedAt: parseTimestamp(postedRaw),
    updatedAt: parseTimestamp(updatedRaw),
    closesAt: parseTimestamp(closesRaw),
  };
}

export function isListingActive(item, now = Date.now()) {
  const { postedAt, closesAt } = getListingDates(item);
  if (closesAt && closesAt.getTime() < now) return false;
  if (postedAt) {
    const age = now - postedAt.getTime();
    if (age > FRESHNESS_WINDOW_MS) return false;
  }
  return true;
}

export function isListingFresh(item, now = Date.now()) {
  const { postedAt } = getListingDates(item);
  if (!postedAt) return false;
  const age = now - postedAt.getTime();
  return age >= 0 && age <= FRESHNESS_WINDOW_MS;
}

export function normalizeCareerItem(item, kind = 'job', reasons = [], relevanceScore = 0, now = Date.now()) {
  const { postedRaw, updatedRaw } = getListingDates(item);
  const title = item?.title ?? item?.role ?? 'Role not specified';
  const employer = item?.employer ?? item?.company ?? item?.organization ?? 'Employer not disclosed';
  const location = item?.location || 'Location not disclosed';
  const mode = item?.remote_mode ?? item?.mode ?? 'Work mode not disclosed';
  const compensation = item?.compensation ?? item?.salary ?? 'Unknown';
  const skills = Array.isArray(item?.skills) ? item.skills.filter(Boolean) : [];
  const applyUrl = safeEventUrl(item?.apply_url ?? item?.url);
  const id = String(item?.id ?? item?.url ?? item?.apply_url ?? `${kind}-${title}-${employer}`);

  return {
    entityType: kind,
    id,
    title,
    employer,
    location,
    mode,
    employmentType: item?.employment_type ?? (kind === 'internship' ? 'Internship' : 'Job'),
    compensation,
    skills,
    description: item?.description || '',
    source: item?.source || 'Unknown',
    postedAt: postedRaw,
    updatedAt: updatedRaw,
    isFresh: isListingFresh(item, now),
    applyUrl,
    reasons,
    relevanceScore,
  };
}

/**
 * Match jobs or internships to stated user discovery preferences using transparent deterministic rules.
 * Scores are rule sums, never prediction probabilities.
 */
export function matchCareerRecommendations(items = [], preferences = {}, kind = 'job', options = {}) {
  const { now = Date.now(), limit = 6 } = options;
  const preferredLocation = normalizeText(preferences?.preferred_location);
  const preferredMode = normalizeWorkMode(preferences?.preferred_mode);
  const interests = [...new Set(
    String(preferences?.interests ?? '')
      .split(',')
      .map(normalizeText)
      .filter(Boolean),
  )].sort();

  const ranked = [];

  for (const item of items) {
    if (!item || !isListingActive(item, now)) continue;

    let score = 0;
    const reasons = [];
    const location = normalizeText(item.location);
    const mode = normalizeWorkMode(item.remote_mode ?? item.mode);

    if (preferredLocation && location && location.includes(preferredLocation)) {
      score += 4;
      reasons.push('Matches your preferred location');
    }

    if (preferredMode && mode && preferredMode === mode) {
      score += 3;
      reasons.push('Matches your preferred mode');
    }

    const skillsText = Array.isArray(item.skills) ? item.skills.join(' ') : '';
    const searchable = [
      item.title,
      item.role,
      item.description,
      item.employer ?? item.company ?? item.organization,
      item.eligibility,
      skillsText,
    ].filter(Boolean).join(' ');
    const tokens = tokenize(searchable);

    const matchedInterests = interests.filter(interest => {
      const interestTokens = [...tokenize(interest)];
      return interestTokens.length > 0 && interestTokens.every(token => tokens.has(token));
    });

    if (matchedInterests.length > 0) {
      score += Math.min(matchedInterests.length, 3) * 2;
      reasons.push(`Matches your interests: ${matchedInterests.join(', ')}`);
    }

    if (score > 0) {
      if (isListingFresh(item, now)) {
        reasons.push('Posted within 14 days');
      }
      ranked.push(normalizeCareerItem(item, kind, reasons, score, now));
    }
  }

  ranked.sort((a, b) => {
    if (b.relevanceScore !== a.relevanceScore) return b.relevanceScore - a.relevanceScore;
    const aTime = parseTimestamp(a.postedAt)?.getTime() ?? 0;
    const bTime = parseTimestamp(b.postedAt)?.getTime() ?? 0;
    if (bTime !== aTime) return bTime - aTime;
    return a.title.localeCompare(b.title);
  });

  return ranked.slice(0, limit);
}

/**
 * Normalize backend /account/recommendations payloads, supporting hackathon events
 * as well as optional backend-returned job/internship recommendation items.
 */
export function normalizeBackendRecommendations(payload, now = Date.now()) {
  const hackathons = [];
  const jobs = [];
  const internships = [];

  for (const entry of payload?.data || []) {
    if (!entry) continue;
    const reasons = Array.isArray(entry.reasons) ? entry.reasons : [];
    const score = Number(entry.relevance_score ?? 0);

    if (entry.event) {
      hackathons.push({
        entityType: 'hackathon',
        id: String(entry.event.id),
        event: entry.event,
        reasons,
        relevanceScore: score,
      });
    } else if (entry.job || entry.entity_type === 'job') {
      jobs.push(normalizeCareerItem(entry.job || entry, 'job', reasons, score, now));
    } else if (entry.internship || entry.entity_type === 'internship') {
      internships.push(normalizeCareerItem(entry.internship || entry, 'internship', reasons, score, now));
    }
  }

  for (const entry of payload?.jobs || []) {
    if (!entry) continue;
    const item = entry.job || entry;
    const reasons = Array.isArray(entry.reasons) ? entry.reasons : [];
    const score = Number(entry.relevance_score ?? 0);
    jobs.push(normalizeCareerItem(item, 'job', reasons, score, now));
  }

  for (const entry of payload?.internships || []) {
    if (!entry) continue;
    const item = entry.internship || entry;
    const reasons = Array.isArray(entry.reasons) ? entry.reasons : [];
    const score = Number(entry.relevance_score ?? 0);
    internships.push(normalizeCareerItem(item, 'internship', reasons, score, now));
  }

  return { hackathons, jobs, internships };
}
