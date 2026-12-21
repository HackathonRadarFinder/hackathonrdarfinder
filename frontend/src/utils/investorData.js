/**
 * @file investorData.js
 * @description Canonical investor data structure and normalization helpers
 * for individual investors, firms, and funds.
 */

import { safeEventUrl } from '../services/apiClient.js';

export const UNKNOWN_VALUE = 'Unknown';

export const INVESTOR_TYPES = Object.freeze({
  INDIVIDUAL: 'individual',
  FIRM: 'firm',
  FUND: 'fund',
});

const INVESTOR_TYPE_ALIASES = Object.freeze({
  individual: INVESTOR_TYPES.INDIVIDUAL,
  angel: INVESTOR_TYPES.INDIVIDUAL,
  'angel investor': INVESTOR_TYPES.INDIVIDUAL,
  firm: INVESTOR_TYPES.FIRM,
  vc: INVESTOR_TYPES.FIRM,
  'vc firm': INVESTOR_TYPES.FIRM,
  'venture firm': INVESTOR_TYPES.FIRM,
  fund: INVESTOR_TYPES.FUND,
  'vc fund': INVESTOR_TYPES.FUND,
  'venture fund': INVESTOR_TYPES.FUND,
  'corporate fund': INVESTOR_TYPES.FUND,
  accelerator: INVESTOR_TYPES.FUND,
});

/**
 * Normalizes a scalar string field, returning `'Unknown'` for null, undefined,
 * non-string, or blank values.
 */
export function normalizeText(value, fallback = UNKNOWN_VALUE) {
  if (typeof value !== 'string') {
    return fallback;
  }
  const trimmed = value.trim();
  if (!trimmed || trimmed.toLowerCase() === 'nan' || trimmed.toLowerCase() === 'undefined') {
    return fallback;
  }
  return trimmed;
}

/**
 * Normalizes investor type into `'individual'`, `'firm'`, `'fund'`, or `'Unknown'`.
 */
export function normalizeInvestorType(value) {
  if (typeof value !== 'string') {
    return UNKNOWN_VALUE;
  }
  const key = value.trim().toLowerCase();
  return INVESTOR_TYPE_ALIASES[key] || UNKNOWN_VALUE;
}

/**
 * Normalizes a list field (array or comma-separated string) into a deduplicated
 * array of non-empty strings.
 */
export function normalizeStringArray(value) {
  const items = Array.isArray(value)
    ? value
    : typeof value === 'string'
      ? value.split(',')
      : [];

  const seen = new Set();
  const result = [];

  for (const item of items) {
    if (typeof item !== 'string') continue;
    const trimmed = item.trim();
    if (!trimmed) continue;
    const lower = trimmed.toLowerCase();
    if (lower === 'nan' || lower === 'undefined' || lower === 'null') continue;
    if (!seen.has(lower)) {
      seen.add(lower);
      result.push(trimmed);
    }
  }

  return result;
}

/**
 * Formats a non-empty string array as a comma-separated string, or `'Unknown'`.
 */
export function formatListOrUnknown(list) {
  if (!Array.isArray(list) || list.length === 0) {
    return UNKNOWN_VALUE;
  }
  return list.join(', ');
}

/**
 * Normalizes a numeric check size amount. Returns `null` for undisclosed,
 * non-numeric, negative, NaN, or non-finite values.
 */
export function normalizeCheckSizeAmount(value) {
  if (value === null || value === undefined || value === '') {
    return null;
  }
  if (typeof value === 'boolean') {
    return null;
  }
  const parsed = typeof value === 'number' ? value : Number(String(value).replace(/[$,_\s]/g, ''));
  if (!Number.isFinite(parsed) || parsed < 0) {
    return null;
  }
  return parsed;
}

/**
 * Formats a single check size amount, returning `'Unknown'` if undisclosed or invalid.
 */
export function formatCheckSizeValue(value, currency = '$') {
  const amount = normalizeCheckSizeAmount(value);
  if (amount === null) {
    return UNKNOWN_VALUE;
  }
  if (amount >= 1_000_000) {
    const millions = amount / 1_000_000;
    const formatted = Number.isInteger(millions) ? String(millions) : millions.toFixed(1).replace(/\.0$/, '');
    return `${currency}${formatted}M`;
  }
  if (amount >= 1_000) {
    const thousands = amount / 1_000;
    const formatted = Number.isInteger(thousands) ? String(thousands) : thousands.toFixed(1).replace(/\.0$/, '');
    return `${currency}${formatted}K`;
  }
  return `${currency}${amount.toLocaleString('en-US')}`;
}

/**
 * Formats a min/max check size range, returning `'Unknown'` when both bounds
 * are undisclosed. Never returns `NaN` or `undefined`.
 */
export function formatCheckSizeRange(minValue, maxValue, labelOverride = null) {
  const min = normalizeCheckSizeAmount(minValue);
  const max = normalizeCheckSizeAmount(maxValue);

  if (min === null && max === null) {
    const safeOverride = normalizeText(labelOverride, UNKNOWN_VALUE);
    return safeOverride;
  }
  if (min !== null && max !== null) {
    if (min > max) {
      return `${formatCheckSizeValue(max)} – ${formatCheckSizeValue(min)}`;
    }
    if (min === max) {
      return formatCheckSizeValue(min);
    }
    return `${formatCheckSizeValue(min)} – ${formatCheckSizeValue(max)}`;
  }
  if (min !== null) {
    return `From ${formatCheckSizeValue(min)}`;
  }
  return `Up to ${formatCheckSizeValue(max)}`;
}

/**
 * Normalizes and sanitizes source URLs using `safeEventUrl()`.
 * Accepts strings or `{ label, url }` objects.
 */
export function normalizeSourceUrls(value) {
  if (!Array.isArray(value)) {
    return [];
  }

  const seen = new Set();
  const result = [];

  for (const entry of value) {
    const rawUrl = typeof entry === 'string' ? entry : entry?.url;
    const safeUrl = safeEventUrl(rawUrl);
    if (!safeUrl || seen.has(safeUrl)) {
      continue;
    }
    seen.add(safeUrl);
    const label =
      typeof entry === 'object' && entry !== null
        ? normalizeText(entry.label, 'Source')
        : 'Source';
    result.push({ label, url: safeUrl });
  }

  return result;
}

/**
 * Returns a readable label for a normalized source entry (custom label or domain),
 * falling back to `'General source'` if no hostname can be parsed.
 */
export function formatSourceLabel(entry) {
  const rawUrl = typeof entry === 'string' ? entry : entry?.url;
  const safeUrl = safeEventUrl(rawUrl);
  const label =
    typeof entry === 'object' && entry !== null ? normalizeText(entry.label, '') : '';
  if (label && label !== UNKNOWN_VALUE && label.toLowerCase() !== 'source') {
    return label;
  }
  if (safeUrl) {
    try {
      return new URL(safeUrl).hostname.replace(/^www\./, '');
    } catch {
      return 'General source';
    }
  }
  return 'General source';
}

/**
 * Validates an optional fact-level source URL (HTTP/HTTPS only, no credentials).
 * Returns `null` if missing, empty, malformed, or unsafe.
 */
export function normalizeFactSourceUrl(value) {
  const rawUrl = typeof value === 'string' ? value : value?.url;
  return safeEventUrl(rawUrl);
}

/**
 * Returns the check-size-specific source URL only when the investor has a known
 * check size and a valid HTTP/HTTPS `checkSizeSourceUrl`. Never substitutes
 * general investor URLs or displays a link for `Unknown` check sizes.
 */
export function getCheckSizeSourceUrl(investor) {
  if (!investor || typeof investor !== 'object') {
    return null;
  }
  const hasKnownBound =
    normalizeCheckSizeAmount(investor.minCheckSize) !== null ||
    normalizeCheckSizeAmount(investor.maxCheckSize) !== null;
  const hasKnownLabel =
    typeof investor.checkSizeLabel === 'string' &&
    investor.checkSizeLabel.trim() !== '' &&
    investor.checkSizeLabel !== UNKNOWN_VALUE;
  if (!hasKnownBound && !hasKnownLabel) {
    return null;
  }
  return normalizeFactSourceUrl(investor.checkSizeSourceUrl);
}

/**
 * Normalizes a raw investor, firm, or fund record into the canonical frontend
 * data structure, ensuring undisclosed fields default safely to `'Unknown'`,
 * `null` (for numeric check sizes), or `[]` (for collections).
 *
 * @param {Record<string, unknown> | null | undefined} raw
 */
export function normalizeInvestor(raw) {
  const record = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {};

  const rawId = record.id ?? record.investor_id;
  const id =
    rawId === null || rawId === undefined
      ? ''
      : typeof rawId === 'number' && !Number.isFinite(rawId)
        ? ''
        : String(rawId).trim();

  const industries = normalizeStringArray(
    record.industries ?? record.industry ?? record.sectors
  );
  const investmentStages = normalizeStringArray(
    record.investmentStages ?? record.investment_stages ?? record.stages ?? record.stage
  );
  const minCheckSize = normalizeCheckSizeAmount(
    record.minCheckSize ?? record.min_check_size ?? record.checkSizeMin ?? record.check_size_min
  );
  const maxCheckSize = normalizeCheckSizeAmount(
    record.maxCheckSize ?? record.max_check_size ?? record.checkSizeMax ?? record.check_size_max
  );
  const checkSizeLabel = formatCheckSizeRange(
    minCheckSize,
    maxCheckSize,
    record.checkSizeLabel ?? record.check_size_label
  );
  const rawCheckSizeSourceUrl = normalizeFactSourceUrl(
    record.checkSizeSourceUrl ?? record.check_size_source_url
  );
  const checkSizeSourceUrl =
    checkSizeLabel !== UNKNOWN_VALUE ? rawCheckSizeSourceUrl : null;

  const portfolioStartups = normalizeStringArray(
    record.portfolioStartups ?? record.portfolio_startups ?? record.portfolio
  );
  const coInvestors = normalizeStringArray(
    record.coInvestors ?? record.co_investors
  );
  const sourceUrls = normalizeSourceUrls(
    record.sourceUrls ?? record.source_urls ?? record.sourceLinks ?? record.source_links
  );

  return {
    id,
    name: normalizeText(record.name),
    description: normalizeText(record.description),
    investorType: normalizeInvestorType(
      record.investorType ?? record.investor_type ?? record.type
    ),
    firm: normalizeText(record.firm ?? record.firm_name),
    fund: normalizeText(record.fund ?? record.fund_name),
    country: normalizeText(record.country ?? record.location),
    industries,
    industryLabel: formatListOrUnknown(industries),
    investmentStages,
    investmentStageLabel: formatListOrUnknown(investmentStages),
    minCheckSize,
    maxCheckSize,
    checkSizeLabel,
    checkSizeSourceUrl,
    portfolioStartups,
    coInvestors,
    sourceUrls,
  };
}

/**
 * Normalizes an array of raw investor records.
 */
export function normalizeInvestorList(records) {
  if (!Array.isArray(records)) {
    return [];
  }
  return records
    .filter((entry) => entry && typeof entry === 'object' && !Array.isArray(entry))
    .map(normalizeInvestor);
}

/**
 * Extracts sorted, unique filter options from a list of normalized investors.
 */
export function extractInvestorFilterOptions(investors) {
  const list = Array.isArray(investors) ? investors : [];
  const industries = new Set();
  const countries = new Set();
  const stages = new Set();
  const portfolioStartups = new Set();

  for (const investor of list) {
    if (!investor || typeof investor !== 'object') continue;
    for (const item of investor.industries || []) industries.add(item);
    if (investor.country && investor.country !== UNKNOWN_VALUE) {
      countries.add(investor.country);
    }
    for (const item of investor.investmentStages || []) stages.add(item);
    for (const item of investor.portfolioStartups || []) portfolioStartups.add(item);
  }

  const sortAlpha = (set) => [...set].sort((a, b) => a.localeCompare(b));
  return {
    industries: sortAlpha(industries),
    countries: sortAlpha(countries),
    stages: sortAlpha(stages),
    portfolioStartups: sortAlpha(portfolioStartups),
  };
}

/**
 * Filters normalized investor records by search query (name, firm, fund)
 * and optional industry, country, investment stage, and portfolio startup.
 */
export function filterInvestors(
  investors,
  { q = '', industry = '', country = '', stage = '', portfolioStartup = '' } = {}
) {
  const list = Array.isArray(investors) ? investors : [];
  const query = typeof q === 'string' ? q.trim().toLowerCase() : '';
  const industryFilter = typeof industry === 'string' ? industry.trim().toLowerCase() : '';
  const countryFilter = typeof country === 'string' ? country.trim().toLowerCase() : '';
  const stageFilter = typeof stage === 'string' ? stage.trim().toLowerCase() : '';
  const startupFilter =
    typeof portfolioStartup === 'string' ? portfolioStartup.trim().toLowerCase() : '';

  return list.filter((investor) => {
    if (!investor || typeof investor !== 'object') return false;

    if (query) {
      const matchesQuery =
        (investor.name || '').toLowerCase().includes(query) ||
        (investor.firm || '').toLowerCase().includes(query) ||
        (investor.fund || '').toLowerCase().includes(query);
      if (!matchesQuery) return false;
    }

    if (industryFilter) {
      const matchesIndustry = (investor.industries || []).some(
        (item) => item.toLowerCase() === industryFilter
      );
      if (!matchesIndustry) return false;
    }

    if (countryFilter) {
      if ((investor.country || '').toLowerCase() !== countryFilter) return false;
    }

    if (stageFilter) {
      const matchesStage = (investor.investmentStages || []).some(
        (item) => item.toLowerCase() === stageFilter
      );
      if (!matchesStage) return false;
    }

    if (startupFilter) {
      const matchesStartup = (investor.portfolioStartups || []).some((item) =>
        item.toLowerCase().includes(startupFilter)
      );
      if (!matchesStartup) return false;
    }

    return true;
  });
}
