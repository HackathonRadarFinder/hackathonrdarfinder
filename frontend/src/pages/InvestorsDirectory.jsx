/**
 * @file InvestorsDirectory.jsx
 * @description Investor Directory page for browsing, searching, and filtering
 * investors, investment firms, and funds at `/investors`.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Building2, ExternalLink, Landmark, User } from 'lucide-react';
import { getInvestors } from '../apiClient';
import { DEMO_INVESTORS_NOTICE, demoInvestors } from '../demo/investorDemoData';
import ReportIssueModal from '../components/ReportIssueModal';
import {
  INVESTOR_TYPES,
  UNKNOWN_VALUE,
  extractInvestorFilterOptions,
  filterInvestors,
  formatCheckSizeRange,
  formatListOrUnknown,
  getCheckSizeSourceUrl,
  normalizeInvestorList,
} from '../utils/investorData';

const INVESTOR_TYPE_LABELS = Object.freeze({
  [INVESTOR_TYPES.INDIVIDUAL]: 'Individual Investor',
  [INVESTOR_TYPES.FIRM]: 'Investment Firm',
  [INVESTOR_TYPES.FUND]: 'Investment Fund',
});

const EMPTY_FILTERS = Object.freeze({
  q: '',
  industry: '',
  country: '',
  stage: '',
  portfolioStartup: '',
});

function formatInvestorTypeLabel(type) {
  return INVESTOR_TYPE_LABELS[type] || UNKNOWN_VALUE;
}

function InvestorTypeIcon({ type }) {
  if (type === INVESTOR_TYPES.FIRM) return <Building2 size={18} aria-hidden="true" />;
  if (type === INVESTOR_TYPES.FUND) return <Landmark size={18} aria-hidden="true" />;
  return <User size={18} aria-hidden="true" />;
}

export function InvestorCard({ investor, demoMode = false }) {
    const [reportOpen, setReportOpen] = useState(false);
  const closeReport = useCallback(() => setReportOpen(false), []);
  const detailPath = investor.id
    ? `/investors/${encodeURIComponent(investor.id)}`
    : '/investors';
  const linkState = demoMode ? { demoMode: true } : undefined;
  const checkSizeDisplay =
    investor.minCheckSize !== null || investor.maxCheckSize !== null
      ? formatCheckSizeRange(investor.minCheckSize, investor.maxCheckSize)
      : investor.checkSizeLabel || UNKNOWN_VALUE;
  const checkSizeSourceUrl =
    checkSizeDisplay !== UNKNOWN_VALUE ? getCheckSizeSourceUrl(investor) : null;

  return (
    <article className="platform-card">
      <div className="platform-card-top">
        <span className="platform-org">
          <InvestorTypeIcon type={investor.investorType} />
          {formatInvestorTypeLabel(investor.investorType)}
        </span>
      </div>
      <h2>
        <Link to={detailPath} state={linkState}>{investor.name || UNKNOWN_VALUE}</Link>
      </h2>
      <p>{investor.description || UNKNOWN_VALUE}</p>
      <dl>
        <div>
          <dt>Country</dt>
          <dd>{investor.country || UNKNOWN_VALUE}</dd>
        </div>
        <div>
          <dt>Industries</dt>
          <dd>{formatListOrUnknown(investor.industries)}</dd>
        </div>
        <div>
          <dt>Investment stages</dt>
          <dd>{formatListOrUnknown(investor.investmentStages)}</dd>
        </div>
        <div>
          <dt>Check size</dt>
          <dd>
            <span>{checkSizeDisplay}</span>
            {checkSizeSourceUrl && (
              <>
                {' '}
                <a
                  href={checkSizeSourceUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Source <ExternalLink size={14} aria-hidden="true" />
                </a>
              </>
            )}
          </dd>
        </div>
      </dl>
           <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', marginTop: '0.75rem' }}>
        <Link className="platform-action" to={detailPath} state={linkState}>
          View details →
        </Link>
        <button type="button" style={{ fontSize: '0.85rem', padding: '0.25rem 0.6rem' }} onClick={() => setReportOpen(true)}>Report an issue</button>
      </div>
            <ReportIssueModal open={reportOpen} onClose={closeReport} listingType="investor" listingId={investor.id} listingName={investor.name} />
    </article>
  );
}

function getActiveFilters(filters) {
  const active = [];
  if (filters.q.trim()) active.push({ key: 'q', label: 'Search', value: filters.q.trim() });
  if (filters.industry) active.push({ key: 'industry', label: 'Industry', value: filters.industry });
  if (filters.country) active.push({ key: 'country', label: 'Country', value: filters.country });
  if (filters.stage) active.push({ key: 'stage', label: 'Stage', value: filters.stage });
  if (filters.portfolioStartup) {
    active.push({
      key: 'portfolioStartup',
      label: 'Portfolio startup',
      value: filters.portfolioStartup,
    });
  }
  return active;
}

export default function InvestorsDirectory() {
  const [state, setState] = useState({
    loading: true,
    investors: [],
    error: null,
  });
  const [revision, setRevision] = useState(0);
  const [showDemo, setShowDemo] = useState(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);

  const retry = useCallback(() => {
    setShowDemo(false);
    setState({ loading: true, investors: [], error: null });
    setRevision((value) => value + 1);
  }, []);

  const clearFilters = useCallback(() => {
    setFilters(EMPTY_FILTERS);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    getInvestors({}, controller.signal)
      .then((response) => {
        if (!active || controller.signal.aborted) return;
        const rawList = Array.isArray(response)
          ? response
          : Array.isArray(response?.data)
            ? response.data
            : [];
        setState({
          loading: false,
          investors: normalizeInvestorList(rawList),
          error: null,
        });
      })
      .catch((error) => {
        if (!active || controller.signal.aborted) return;
        setState({
          loading: false,
          investors: [],
          error,
        });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [revision]);

  const isApiUnsupported = state.error?.code === 'INVESTOR_API_NOT_IMPLEMENTED';
  const sourceRecords = useMemo(
    () => (showDemo ? demoInvestors : state.investors),
    [showDemo, state.investors]
  );
  const filterOptions = useMemo(
    () => extractInvestorFilterOptions(sourceRecords),
    [sourceRecords]
  );
  const filteredRecords = useMemo(
    () => filterInvestors(sourceRecords, filters),
    [sourceRecords, filters]
  );
  const activeFilters = useMemo(() => getActiveFilters(filters), [filters]);
  const canFilterRecords = !state.loading && (showDemo || !state.error);

  return (
    <section aria-label="Investor directory" aria-busy={state.loading}>
      <span className="platform-eyebrow">INVESTOR DIRECTORY</span>
      <h1>Investors, firms, and funds</h1>
      <p className="platform-muted">
        Browse investors, venture firms, and funds. Undisclosed figures are shown as{' '}
        {UNKNOWN_VALUE}.
      </p>

      {state.loading && <p role="status">Loading…</p>}

      {!state.loading && state.error && !showDemo && (
        <div role="alert" className="platform-error">
          <p>{state.error.message || 'Unable to load the investor directory.'}</p>
          {state.error.requestId && (
            <small>Request reference: {state.error.requestId}</small>
          )}
          <div>
            <button type="button" onClick={retry}>
              Try again
            </button>
            {isApiUnsupported && (
              <button
                type="button"
                className="platform-primary"
                onClick={() => setShowDemo(true)}
              >
                Preview demonstration records
              </button>
            )}
          </div>
        </div>
      )}

      {canFilterRecords && (
        <div className="platform-explore">
          <aside className="platform-filter" aria-label="Filter investors">
            <h2>Search &amp; filters</h2>
            <form onSubmit={(event) => event.preventDefault()}>
              <label>
                Search
                <input
                  type="search"
                  value={filters.q}
                  maxLength={255}
                  placeholder="Investor, firm, or fund name"
                  onChange={(event) =>
                    setFilters((prev) => ({ ...prev, q: event.target.value }))
                  }
                />
              </label>

              <label>
                Industry
                <select
                  value={filters.industry}
                  onChange={(event) =>
                    setFilters((prev) => ({ ...prev, industry: event.target.value }))
                  }
                >
                  <option value="">All industries</option>
                  {filterOptions.industries.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Country
                <select
                  value={filters.country}
                  onChange={(event) =>
                    setFilters((prev) => ({ ...prev, country: event.target.value }))
                  }
                >
                  <option value="">All countries</option>
                  {filterOptions.countries.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Investment stage
                <select
                  value={filters.stage}
                  onChange={(event) =>
                    setFilters((prev) => ({ ...prev, stage: event.target.value }))
                  }
                >
                  <option value="">All stages</option>
                  {filterOptions.stages.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Portfolio startup
                <select
                  value={filters.portfolioStartup}
                  onChange={(event) =>
                    setFilters((prev) => ({
                      ...prev,
                      portfolioStartup: event.target.value,
                    }))
                  }
                >
                  <option value="">All portfolio startups</option>
                  {filterOptions.portfolioStartups.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="button"
                disabled={activeFilters.length === 0}
                onClick={clearFilters}
              >
                Clear All Filters
              </button>
            </form>
          </aside>

          <section aria-label="Investor results">
            {showDemo && (
              <div role="status" className="platform-empty">
                <p>
                  <strong>Demonstration Mode:</strong> {DEMO_INVESTORS_NOTICE}
                </p>
                <button type="button" onClick={retry}>
                  Retry live API
                </button>
              </div>
            )}

            <p role="status">
              Showing {filteredRecords.length} of {sourceRecords.length}{' '}
              {showDemo ? 'demonstration records' : 'investors'}
            </p>

            {activeFilters.length > 0 && (
              <div className="platform-muted" aria-label="Active filters">
                Active filters:{' '}
                {activeFilters.map((item, index) => (
                  <span key={item.key}>
                    {index > 0 ? ' · ' : ''}
                    <strong>{item.label}:</strong> {item.value}
                  </span>
                ))}
              </div>
            )}

            {filteredRecords.length === 0 ? (
              <div className="platform-empty">
                <h2>
                  {sourceRecords.length === 0
                    ? 'No investors found'
                    : 'No matching investors'}
                </h2>
                <p>
                  {sourceRecords.length === 0
                    ? 'No investor records are currently available from the backend.'
                    : 'Try adjusting your search or clearing active filters.'}
                </p>
                {activeFilters.length > 0 && (
                  <button type="button" onClick={clearFilters}>
                    Clear All Filters
                  </button>
                )}
              </div>
            ) : (
              <div className="platform-grid">
                {filteredRecords.map((investor) => (
                  <InvestorCard key={investor.id} investor={investor} demoMode={showDemo} />
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </section>
  );
}
