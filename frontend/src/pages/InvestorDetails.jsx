/**
 * @file InvestorDetails.jsx
 * @description Individual investor details page at `/investors/:id`.
 */

import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { ExternalLink } from 'lucide-react';
import { getInvestorById, safeEventUrl } from '../apiClient';
import { DEMO_INVESTORS_NOTICE, demoInvestors } from '../demo/investorDemoData';
import {
  INVESTOR_TYPES,
  UNKNOWN_VALUE,
  formatCheckSizeValue,
  formatListOrUnknown,
  formatSourceLabel,
  getCheckSizeSourceUrl,
  normalizeInvestor,
} from '../utils/investorData';

import ReportIssueModal from '../components/ReportIssueModal';

const INVESTOR_TYPE_LABELS = Object.freeze({
  [INVESTOR_TYPES.INDIVIDUAL]: 'Individual Investor',
  [INVESTOR_TYPES.FIRM]: 'Investment Firm',
  [INVESTOR_TYPES.FUND]: 'Investment Fund',
});

function formatInvestorTypeLabel(type) {
  return INVESTOR_TYPE_LABELS[type] || UNKNOWN_VALUE;
}

export default function InvestorDetails() {
  const { id } = useParams();
  const location = useLocation();
  const initialDemoMode = Boolean(location.state?.demoMode);

    const [reportOpen, setReportOpen] = useState(false);
  const closeReport = useCallback(() => setReportOpen(false), []);

  const [state, setState] = useState({
    loading: true,
    investor: null,
    error: null,
    notFound: false,
  });
  const [revision, setRevision] = useState(0);
  const [showDemo, setShowDemo] = useState(initialDemoMode);

  const retry = useCallback(() => {
    setShowDemo(false);
    setState({ loading: true, investor: null, error: null, notFound: false });
    setRevision((value) => value + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    getInvestorById(id, controller.signal)
      .then((response) => {
        if (!active || controller.signal.aborted) return;
        const raw = response && typeof response === 'object' && 'data' in response
          ? response.data
          : response;
        if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
          setState({ loading: false, investor: null, error: null, notFound: true });
          return;
        }
        const normalized = normalizeInvestor(raw);
        if (!normalized.id) {
          setState({ loading: false, investor: null, error: null, notFound: true });
          return;
        }
        setState({
          loading: false,
          investor: normalized,
          error: null,
          notFound: false,
        });
      })
      .catch((error) => {
        if (!active || controller.signal.aborted) return;
        const isNotFound =
          error?.status === 404 || error?.message === 'Invalid investor ID.';
        setState({
          loading: false,
          investor: null,
          error: isNotFound ? null : error,
          notFound: isNotFound,
        });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [id, revision]);

  const isApiUnsupported = state.error?.code === 'INVESTOR_API_NOT_IMPLEMENTED';
  const demoMatch = demoInvestors.find((item) => item.id === id) || null;
  const activeInvestor = showDemo && isApiUnsupported ? demoMatch : state.investor;
  const isDemoNotFound = showDemo && isApiUnsupported && !demoMatch;
  const portfolioStartups = Array.isArray(activeInvestor?.portfolioStartups)
    ? activeInvestor.portfolioStartups
    : [];
  const coInvestors = Array.isArray(activeInvestor?.coInvestors)
    ? activeInvestor.coInvestors
    : [];
  const validSources = (
    Array.isArray(activeInvestor?.sourceUrls) ? activeInvestor.sourceUrls : []
  )
    .map((entry) => {
      const rawUrl = typeof entry === 'string' ? entry : entry?.url;
      const url = safeEventUrl(rawUrl);
      if (!url) return null;
      return {
        url,
        label: formatSourceLabel(entry),
      };
    })
    .filter(Boolean);
  const minCheckSizeDisplay = formatCheckSizeValue(activeInvestor?.minCheckSize);
  const maxCheckSizeDisplay = formatCheckSizeValue(activeInvestor?.maxCheckSize);
  const checkSizeSourceUrl = getCheckSizeSourceUrl(activeInvestor);
  const minCheckSizeSourceUrl =
    minCheckSizeDisplay !== UNKNOWN_VALUE ? checkSizeSourceUrl : null;
  const maxCheckSizeSourceUrl =
    maxCheckSizeDisplay !== UNKNOWN_VALUE ? checkSizeSourceUrl : null;

  return (
    <section
      className="platform-detail"
      aria-label="Investor details"
      aria-busy={state.loading}
    >
      <Link to="/investors">← Back to investors</Link>

      {state.loading && <p role="status">Loading…</p>}

      {!state.loading && (state.notFound || isDemoNotFound) && (
        <div className="platform-empty">
          <h1>Investor not found</h1>
          <p>No investor profile matches ID “{id || UNKNOWN_VALUE}”.</p>
          <Link className="platform-action" to="/investors">
            Return to investor directory
          </Link>
        </div>
      )}

      {!state.loading && state.error && !showDemo && (
        <div role="alert" className="platform-error">
          <p>{state.error.message || 'Unable to load investor details.'}</p>
          {state.error.requestId && (
            <small>Request reference: {state.error.requestId}</small>
          )}
          <div>
            <button type="button" onClick={retry}>
              Try again
            </button>
            {isApiUnsupported && demoMatch && (
              <button
                type="button"
                className="platform-primary"
                onClick={() => setShowDemo(true)}
              >
                Preview demonstration record
              </button>
            )}
          </div>
        </div>
      )}

      {!state.loading && activeInvestor && (
        <>
          {showDemo && isApiUnsupported && (
            <div role="status" className="platform-empty">
              <p>
                <strong>Demonstration Mode:</strong> {DEMO_INVESTORS_NOTICE}
              </p>
              <button type="button" onClick={retry}>
                Retry live API
              </button>
            </div>
          )}

          <span className="platform-eyebrow">INVESTOR DETAILS</span>
          <h1>{activeInvestor.name || UNKNOWN_VALUE}</h1>

           <button type="button" style={{ fontSize: '0.85rem', padding: '0.25rem 0.6rem' }} onClick={() => setReportOpen(true)}>Report an issue</button>
          <ReportIssueModal open={reportOpen} onClose={closeReport} listingType="investor" listingId={activeInvestor.id} listingName={activeInvestor.name} />

          <p className="platform-description">
            {activeInvestor.description || UNKNOWN_VALUE}
          </p>

          <section aria-label="Basic information">
            <h2>Basic Information</h2>
            <dl>
              <div>
                <dt>Investor type</dt>
                <dd>{formatInvestorTypeLabel(activeInvestor.investorType)}</dd>
              </div>
              <div>
                <dt>Country</dt>
                <dd>{activeInvestor.country || UNKNOWN_VALUE}</dd>
              </div>
              <div>
                <dt>Firm name</dt>
                <dd>{activeInvestor.firm || UNKNOWN_VALUE}</dd>
              </div>
              <div>
                <dt>Fund name</dt>
                <dd>{activeInvestor.fund || UNKNOWN_VALUE}</dd>
              </div>
            </dl>
          </section>

          <section aria-label="Investment information">
            <h2>Investment Information</h2>
            <dl>
              <div>
                <dt>Industries</dt>
                <dd>{formatListOrUnknown(activeInvestor.industries)}</dd>
              </div>
              <div>
                <dt>Investment stages</dt>
                <dd>{formatListOrUnknown(activeInvestor.investmentStages)}</dd>
              </div>
              <div>
                <dt>Minimum check size</dt>
                <dd>
                  <span>{minCheckSizeDisplay}</span>
                  {minCheckSizeSourceUrl && (
                    <>
                      {' '}
                      <a
                        href={minCheckSizeSourceUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Source <ExternalLink size={14} aria-hidden="true" />
                      </a>
                    </>
                  )}
                </dd>
              </div>
              <div>
                <dt>Maximum check size</dt>
                <dd>
                  <span>{maxCheckSizeDisplay}</span>
                  {maxCheckSizeSourceUrl && (
                    <>
                      {' '}
                      <a
                        href={maxCheckSizeSourceUrl}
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
          </section>

          <section aria-label="Portfolio startups">
            <h2>Portfolio Startups</h2>
            {portfolioStartups.length === 0 ? (
              <div className="platform-empty">
                <p>No portfolio startups are recorded for this investor.</p>
              </div>
            ) : (
              <div className="platform-grid">
                {portfolioStartups.map((startup, index) => (
                  <article className="platform-card" key={`${startup}-${index}`}>
                    <h3>{startup || UNKNOWN_VALUE}</h3>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section aria-label="Co-investors">
            <h2>Co-Investors</h2>
            {coInvestors.length === 0 ? (
              <div className="platform-empty">
                <p>No co-investors are recorded for this investor.</p>
              </div>
            ) : (
              <div className="platform-grid">
                {coInvestors.map((coInvestor, index) => {
                  const label = coInvestor || UNKNOWN_VALUE;
                  const linkedInvestor =
                    showDemo && isApiUnsupported
                      ? demoInvestors.find(
                          (item) => item.name.toLowerCase() === label.toLowerCase()
                        )
                      : null;
                  return (
                    <article className="platform-card" key={`${label}-${index}`}>
                      <h3>
                        {linkedInvestor ? (
                          <Link
                            to={`/investors/${encodeURIComponent(linkedInvestor.id)}`}
                            state={{ demoMode: true }}
                          >
                            {label}
                          </Link>
                        ) : (
                          label
                        )}
                      </h3>
                    </article>
                  );
                })}
              </div>
            )}
          </section>

          <section aria-label="Sources">
            <h2>Sources</h2>
            {validSources.length === 0 ? (
              <div className="platform-empty">
                <p>No source links are available for this investor.</p>
              </div>
            ) : (
              <>
                <p className="platform-muted">
                  General investor reference sources. Individual figures may not be
                  independently verified by each link.
                </p>
                <div className="platform-grid">
                  {validSources.map((source) => (
                    <article className="platform-card" key={source.url}>
                      <a
                        className="platform-action"
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {source.label} <ExternalLink size={16} aria-hidden="true" />
                      </a>
                    </article>
                  ))}
                </div>
              </>
            )}
          </section>
        </>
      )}
    </section>
  );
}
