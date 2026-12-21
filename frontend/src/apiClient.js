/**
 * Investor directory API module.
 *
 * Reuses the existing API client and utilities from `./services/apiClient.js`
 * without creating a duplicate HTTP client, and exports the canonical investor
 * data normalizers from `./utils/investorData.js`.
 *
 * NOTE: As confirmed by backend inspection, no investor-related endpoints,
 * models, or schemas exist in the FastAPI backend yet. Rather than inventing
 * unverified endpoint contracts or silently returning fake data, `getInvestors`
 * and `getInvestorById` throw an explicit 501 error matching the `forgotPassword()`
 * pattern in `./services/apiClient.js`.
 */
import {
  api,
  createApiClient,
  safeEventUrl,
  validateApiBase,
} from './services/apiClient.js';
import {
  INVESTOR_TYPES,
  UNKNOWN_VALUE,
  formatCheckSizeRange,
  formatCheckSizeValue,
  formatListOrUnknown,
  getCheckSizeSourceUrl,
  normalizeCheckSizeAmount,
  normalizeFactSourceUrl,
  normalizeInvestor,
  normalizeInvestorList,
  normalizeInvestorType,
  normalizeSourceUrls,
  normalizeStringArray,
  normalizeText,
} from './utils/investorData.js';

export {
  INVESTOR_TYPES,
  UNKNOWN_VALUE,
  api,
  createApiClient,
  formatCheckSizeRange,
  formatCheckSizeValue,
  formatListOrUnknown,
  getCheckSizeSourceUrl,
  normalizeCheckSizeAmount,
  normalizeFactSourceUrl,
  normalizeInvestor,
  normalizeInvestorList,
  normalizeInvestorType,
  normalizeSourceUrls,
  normalizeStringArray,
  normalizeText,
  safeEventUrl,
  validateApiBase,
};

const BACKEND_UNSUPPORTED_MESSAGE =
  'Investor directory is not supported by this backend yet. No investor API endpoints exist.';

function createUnsupportedError(message = BACKEND_UNSUPPORTED_MESSAGE) {
  const error = new Error(message);
  error.status = 501;
  error.code = 'INVESTOR_API_NOT_IMPLEMENTED';
  return error;
}

function throwIfAborted(signal) {
  if (signal?.aborted) {
    throw signal.reason instanceof Error
      ? signal.reason
      : new DOMException('The operation was aborted.', 'AbortError');
  }
}

/**
 * Builds query parameters for a future backend `/investors` endpoint.
 */
export function buildInvestorQueryParams({
  industry,
  country,
  stage,
  portfolioStartup,
  q,
  page = 1,
  pageSize = 12,
} = {}) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (q?.trim()) params.set('q', q.trim());
  if (industry?.trim()) params.set('industry', industry.trim());
  if (country?.trim()) params.set('country', country.trim());
  if (stage?.trim()) params.set('stage', stage.trim());
  if (portfolioStartup?.trim()) params.set('portfolio_startup', portfolioStartup.trim());
  return params;
}

/**
 * Fetch the paginated/filtered investor directory.
 *
 * Supported filter parameters once backend endpoints are implemented:
 * - industry
 * - country
 * - stage (investment stage)
 * - portfolioStartup (portfolio startup)
 * - q (search query)
 * - page, pageSize
 */
export async function getInvestors(filters = {}, signal) {
  throwIfAborted(signal);
  buildInvestorQueryParams(filters);
  throw createUnsupportedError();
}

/**
 * Fetch individual investor details by ID.
 */
export async function getInvestorById(id, signal) {
  throwIfAborted(signal);
  if (id === undefined || id === null || String(id).trim() === '') {
    throw new Error('Invalid investor ID.');
  }
  throw createUnsupportedError();
}
