import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { Bookmark, BrainCircuit, BriefcaseBusiness, CalendarCheck, ChartNoAxesCombined, Clock, Compass, ExternalLink, GraduationCap, HandCoins, Menu, Moon, PanelLeftClose, PanelLeftOpen, RefreshCw, Search, Settings2, Shield, Sun, X } from 'lucide-react';
import { useAuth } from './context/AuthContext';
import { api, safeEventUrl } from './services/apiClient';
import { matchCareerRecommendations, normalizeBackendRecommendations } from './utils/recommendations';
import Login from './pages/auth/Login';
import Register from './pages/auth/Register';
import ForgotPassword from './pages/auth/ForgotPassword';
import JobsPortal from './pages/JobsPortal';
import { CompanyLogo } from './demo/CompanyLogo';
import { userInitials } from './utils/userInitials';
import './index.css';
import './App.css';
import './platform.css';
import ProviderCredit from './components/ProviderCredit';
import AdminWorkspace from './AdminWorkspace';
import ReportIssueModal from './components/ReportIssueModal';
import InvestorsDirectory from './pages/InvestorsDirectory';
import InvestorDetails from './pages/InvestorDetails';

function useResource(load) {
  const [state, setState] = useState({ key: null });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setState({ key: load, revision, loading: false, data, error: null });
    }).catch(error => {
      if (!controller.signal.aborted) setState({ key: load, revision, loading: false, data: null, error });
    });
    return () => controller.abort();
  }, [load, revision]);
  const current = state.key === load && state.revision === revision ? state : { loading: true, data: null, error: null };
  return { ...current, retry: () => setRevision(value => value + 1) };
}

function Feedback({ resource }) {
  if (resource.loading) return <p role="status">Loading…</p>;
  if (resource.error) return <div role="alert" className="platform-error"><p>{resource.error.message}</p>
    {resource.error.requestId && <small>Request reference: {resource.error.requestId}</small>}
    <button onClick={resource.retry}>Try again</button></div>;
  return null;
}

function date(value, dayOnly = false) {
  if (!value) return 'Not provided';
  const parsed = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
  if (Number.isNaN(parsed.getTime())) return 'Not provided';
  return dayOnly ? `${parsed.toLocaleDateString(undefined, { timeZone: 'UTC' })} (time not published)`
    : parsed.toLocaleString(undefined, { timeZoneName: 'short' });
}

export function EventCard({ event, saved, toggle, organization }) {
   const [reportOpen, setReportOpen] = useState(false);
  const closeReport = useCallback(() => setReportOpen(false), []);
  const eventTitle = typeof event.title === 'string' && event.title.trim() ? event.title : 'Unknown';
  return <article className="platform-card">
    <div className="platform-card-top"><span className="platform-org"><CompanyLogo name={organization || ''} size={24} /><FieldValue value={organization} /></span>
      <button aria-label={`${saved ? 'Remove' : 'Add'} saved event for ${eventTitle}`} aria-pressed={saved} onClick={() => toggle(event.id)}><Bookmark size={18} fill={saved ? 'currentColor' : 'none'} /></button></div>
    <h2><Link to={`/event/${event.id}`}><FieldValue value={event.title} /></Link></h2>
    <p><FieldValue value={event.description} /></p>
    <dl><div><dt>Mode</dt><dd><FieldValue value={event.mode} /></dd></div><div><dt>Location</dt><dd><FieldValue value={event.location} /></dd></div>
      <div><dt>Registration deadline</dt><dd><FieldValue value={date(event.registration_deadline)} /></dd></div>
      <div><dt>Starts</dt><dd><FieldValue value={date(event.start_date, event.description?.includes('Date precision: day'))} /></dd></div><div><dt>Prize</dt><dd><FieldValue value={event.prize} /></dd></div></dl>
    <small>Last source update: {date(event.scraped_at)}</small>
    <ProviderCredit acquisition={event.acquisition} />
    <div className="platform-card-actions">
    <Link className="platform-action" to={`/event/${event.id}`}>View details →</Link>
        <button type="button" onClick={() => setReportOpen(true)}>Report an issue</button>
    </div>
    <ReportIssueModal open={reportOpen} onClose={closeReport} listingType="hackathon" listingId={event.id} listingName={event.title} />
  </article>;
}

function AnalyticsSummaryCards({ data, compact = false }) {
  const jobsAvailable = data.active_jobs_14d?.status === 'available' && typeof data.active_jobs_14d.value === 'number';
  const freshnessAvailable = data.freshness?.status === 'available';
  const HeadingTag = compact ? 'h3' : 'h2';
  const cards = [
    {
      key: 'hackathons',
      label: 'Verified hackathons',
      value: data.hackathons_total.toLocaleString(),
      detail: `${data.hackathons_live.toLocaleString()} live · ${data.hackathons_upcoming.toLocaleString()} upcoming`,
      Icon: CalendarCheck,
    },
    {
      key: 'jobs',
      label: 'Active 14-day jobs',
      value: jobsAvailable ? data.active_jobs_14d.value.toLocaleString() : 'Unknown',
      detail: jobsAvailable ? 'Published within 14-day window' : (data.active_jobs_14d?.reason || 'Jobs metric unavailable'),
      Icon: BriefcaseBusiness,
    },
    {
      key: 'colleges',
      label: 'Indexed AISHE colleges',
      value: data.indexed_colleges.toLocaleString(),
      detail: compact ? <Link to="/universities">Browse directory →</Link> : 'Institutions in directory',
      Icon: GraduationCap,
    },
    {
      key: 'freshness',
      label: 'Collection freshness',
      value: freshnessAvailable ? `${data.freshness.hackathons_collected_last_24h.toLocaleString()} in 24h` : 'No collection data',
      detail: freshnessAvailable
        ? `${data.freshness.hackathons_collected_last_7d.toLocaleString()} in 7d · Latest: ${date(data.freshness.latest_hackathon_collected_at)}`
        : 'No collection runs recorded yet',
      Icon: Clock,
    },
  ];

  return (
    <div className="analytics-grid">
      {cards.map(({ key, label, value, detail, Icon }) => (
        <article className="analytics-card" key={key}>
          <div className="analytics-card-header">
            <HeadingTag className="analytics-card-label">{label}</HeadingTag>
            <Icon size={18} aria-hidden="true" />
          </div>
          <p className="analytics-card-value">{value}</p>
          <p className="analytics-card-meta">{detail}</p>
        </article>
      ))}
    </div>
  );
}

function PlatformAnalytics() {
  const resource = useResource(api.analytics);
  const data = resource.data;
  const ingestAreas = data?.freshness?.ingest_runs_status === 'available' && data?.freshness?.last_successful_ingest_by_area
    ? Object.entries(data.freshness.last_successful_ingest_by_area)
    : [];
  const categoryEntries = data?.hackathons_by_category_status === 'available' && data?.hackathons_by_category
    ? Object.entries(data.hackathons_by_category)
    : [];

  return (
    <section aria-label="Public platform analytics">
      <div className="analytics-page-header">
        <div>
          <span className="platform-eyebrow">PLATFORM TRANSPARENCY</span>
          <h1>Public platform analytics</h1>
          <p className="platform-muted">Public aggregate counts across verified hackathons, active 14-day jobs, indexed AISHE colleges, and collection freshness. Missing or unmigrated metrics are shown as unknown.</p>
        </div>
        <button type="button" className="analytics-refresh-btn" onClick={resource.retry} disabled={resource.loading}>
          <RefreshCw size={16} aria-hidden="true" /> Refresh
        </button>
      </div>
      <Feedback resource={resource} />
      {data && (
        <>
          <AnalyticsSummaryCards data={data} />
          <div className="analytics-details-grid">
            <article className="platform-card">
              <h2>Freshness statistics</h2>
              <dl>
                <div>
                  <dt>Latest hackathon collected</dt>
                  <dd>{data.freshness.latest_hackathon_collected_at ? date(data.freshness.latest_hackathon_collected_at) : 'No collection data'}</dd>
                </div>
                <div>
                  <dt>Collected (last 24h)</dt>
                  <dd>{data.freshness.hackathons_collected_last_24h.toLocaleString()}</dd>
                </div>
                <div>
                  <dt>Collected (last 7d)</dt>
                  <dd>{data.freshness.hackathons_collected_last_7d.toLocaleString()}</dd>
                </div>
                <div>
                  <dt>Freshness status</dt>
                  <dd>{data.freshness.status === 'available' ? 'Available' : 'No collection data'}</dd>
                </div>
              </dl>
              <h3>Last successful ingest by area</h3>
              {ingestAreas.length > 0 ? (
                <ul className="analytics-list">
                  {ingestAreas.map(([area, when]) => (
                    <li key={area}>
                      <span>{area}</span>
                      <span>{date(when)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="platform-muted">
                  {data.freshness.ingest_runs_status === 'no_successful_runs'
                    ? 'No successful ingest runs recorded yet.'
                    : 'Ingest run history unavailable until ingest_runs migration is applied.'}
                </p>
              )}
            </article>

            <article className="platform-card">
              <h2>Live hackathons by category</h2>
              {data.hackathons_by_category_status === 'available' ? (
                categoryEntries.length > 0 ? (
                  <ul className="analytics-list">
                    {categoryEntries.map(([category, count]) => (
                      <li key={category}>
                        <span className="analytics-category-name">{category}</span>
                        <strong>{count.toLocaleString()}</strong>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="platform-muted">No live hackathons recorded yet.</p>
                )
              ) : (
                <p className="platform-muted">Category breakdown unavailable until category migration is applied.</p>
              )}
            </article>
          </div>
          <p className="platform-muted">Summary generated at: {date(data.generated_at)}</p>
        </>
      )}
    </section>
  );
}

function Explore({ saved, toggle }) {
  const navigate = useNavigate();
  const location = useLocation();
  const searchParams = new URLSearchParams(window.location.search);
  const [filters, setFilters] = useState({ q: searchParams.get('search') || '', location: '', mode: '', organizationId: '', state: '', institutionId: searchParams.get('institutionId') || '', startFrom: '', startTo: '', deadlineFrom: '', deadlineTo: '', period: '', sort: 'latest', pageSize: 12 });
  const [draft, setDraft] = useState(filters);
  const [collegeSearch, setCollegeSearch] = useState('');
  const [page, setPage] = useState(1);
  const analytics = useResource(api.analytics);
  const organizations = useResource(api.organizations);
  const resource = useResource(useCallback(signal => api.events({ ...filters, page }, signal), [filters, page]));
  const institutions = useResource(useCallback(signal => api.institutions(draft.state, collegeSearch, signal), [draft.state, collegeSearch]));
  const names = new Map((organizations.data || []).map(org => [org.id, org.name]));
  const result = resource.data;
  return <><section className="platform-hero"><span className="platform-eyebrow">HACKATHON RADAR</span><h1>Find your next<br /><em>building opportunity.</em></h1><p>Explore events from the backend catalog. Clear filters, real dates, and a place to keep your next idea.</p></section>
    <section className="analytics-strip" aria-label="Platform analytics summary">
      <div className="analytics-strip-header">
        <div>
          <h2>Platform pulse</h2>
          <p className="platform-muted">Public catalog totals and collection freshness. Missing metrics remain unknown.</p>
        </div>
        <Link className="platform-action" to="/analytics">View full analytics →</Link>
      </div>
      {analytics.loading && <p role="status">Loading platform analytics…</p>}
      {analytics.error && (
        <div role="alert" className="analytics-inline-error">
          <span>Platform analytics are currently unavailable: {analytics.error.message}</span>
          <button type="button" onClick={analytics.retry}>Retry</button>
        </div>
      )}
      {analytics.data && <AnalyticsSummaryCards data={analytics.data} compact />}
    </section>
    <div className="platform-explore"><aside className="platform-filter"><h2>Explore events</h2>
      <form onSubmit={event => { event.preventDefault(); setPage(1); setFilters({ ...draft }); }}>
        <label>Search<input value={draft.q} maxLength={255} placeholder="Title or description" onChange={event => setDraft({ ...draft, q: event.target.value })} /></label>
        <label>Location<input value={draft.location} maxLength={255} placeholder="City or region" onChange={event => setDraft({ ...draft, location: event.target.value })} /></label>
        <label>Event period<select value={draft.period} onChange={event => setDraft({ ...draft, period: event.target.value })}><option value="">All dates</option><option value="upcoming">Upcoming or ongoing</option><option value="past">Past</option></select></label>
        <label>Sort events<select value={draft.sort} onChange={event => setDraft({ ...draft, sort: event.target.value })}><option value="latest">Latest</option><option value="id">Catalog order</option><option value="title">Title</option><option value="start_date">Start date</option><option value="deadline">Registration deadline</option></select></label>
        <button className="platform-primary" type="submit">Apply filters</button><button type="button" onClick={() => { const cleared = { q: '', location: '', mode: '', organizationId: '', state: '', institutionId: '', startFrom: '', startTo: '', deadlineFrom: '', deadlineTo: '', period: '', sort: 'latest', pageSize: 12 }; const params = new URLSearchParams(location.search);
          params.delete('institutionId');
          params.delete('search');
          navigate({ pathname: location.pathname, search: params.toString(), hash: location.hash }, { replace: true });
          setCollegeSearch(''); setDraft(cleared); setFilters(cleared); setPage(1); }}>Reset</button>
      </form>
    </aside><section aria-label="Event results" aria-busy={resource.loading}><Feedback resource={resource} />
      {filters.period === 'upcoming' && <p>Events without confirmed dates are excluded. <button type="button" onClick={() => {
        setFilters({ ...filters, period: '' });
        setDraft({ ...draft, period: '' });
        setPage(1);
      }}>Show all dates</button></p>}
      {result && <><p role="status">{result.total} {result.total === 1 ? 'event' : 'events'} · page {result.page}</p>{!result.data.length && <div className="platform-empty"><h2>No events found</h2><p>Try another location or reset your filters.</p></div>}
        <div className="platform-grid">{result.data.map(event => <EventCard key={event.id} event={event} saved={saved.includes(event.id)} toggle={toggle} organization={names.get(event.organization_id)} />)}</div>
        <nav className="platform-pagination" aria-label="Event pages"><button disabled={page <= 1 || resource.loading} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page} of {Math.max(1, Math.ceil(result.total / result.page_size))}</span><button disabled={page * result.page_size >= result.total || resource.loading} onClick={() => setPage(value => value + 1)}>Next</button></nav></>}
    </section></div></>;
}

function InstitutionDirectory() {
  const empty = { state: '', district: '', university: '', type: '', q: '' };
  const [filters, setFilters] = useState(empty);
  const [draft, setDraft] = useState(empty);
  const [page, setPage] = useState(1);
  const [reporting, setReporting] = useState(null);
  const closeReport = useCallback(() => setReporting(null), []);
  const facets = useResource(useCallback(signal => api.institutionFilters(draft.state, signal), [draft.state]));
  const resource = useResource(useCallback(signal => api.institutions(
    filters.state,
    filters.q,
    signal,
    page,
    25,
    filters.district,
    filters.university,
    filters.type
  ), [filters, page]));
  const result = resource.data;
  const typeOptions = facets.data?.types?.length ? facets.data.types : ['College', 'University', 'Standalone Institution'];
  const universityOptions = facets.data?.universities || [];

  return <section aria-label="University directory"><style>{`.dir-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem;align-items:end;margin:1rem 0}.dir-form label{display:flex;flex-direction:column;gap:.35rem;font-weight:600}.dir-form select,.dir-form input{width:100%;box-sizing:border-box;padding:.5rem}.dir-actions{grid-column:1/-1;display:flex;gap:.75rem;flex-wrap:wrap}.dir-actions button{padding:.5rem 1rem}`}</style><h1>University directory</h1><p>Browse the stored institution directory. Directory entries do not imply permission to collect from their websites.</p>
    <form className="dir-form" onSubmit={event => { event.preventDefault(); setFilters({ ...draft }); setPage(1); }}>
      <label>University name search<input maxLength={255} value={draft.q} placeholder="Search college or university" onChange={event => setDraft({ ...draft, q: event.target.value })} /></label>
      <label>Directory state<select value={draft.state} onChange={event => setDraft({ ...draft, state: event.target.value, district: '', university: '' })}><option value="">All states and union territories</option>{(facets.data?.states || []).map(state => <option key={state} value={state}>{state}</option>)}</select></label>
      <label>Directory district<select value={draft.district} disabled={!draft.state || facets.loading || !!facets.error} onChange={event => setDraft({ ...draft, district: event.target.value })}><option value="">All districts</option>{(facets.data?.districts || []).map(district => <option key={district} value={district}>{district}</option>)}</select></label>
      <label>Affiliating university{universityOptions.length > 0
        ? <select value={draft.university} onChange={event => setDraft({ ...draft, university: event.target.value })}><option value="">All universities</option>{universityOptions.map(name => <option key={name} value={name}>{name}</option>)}</select>
        : <input maxLength={255} value={draft.university} placeholder="University name" onChange={event => setDraft({ ...draft, university: event.target.value })} />}</label>
      <label>Institution type<select value={draft.type} onChange={event => setDraft({ ...draft, type: event.target.value })}><option value="">All types</option>{typeOptions.map(name => <option key={name} value={name}>{name}</option>)}</select></label>
      {facets.error && <p role="alert">State and district options could not load. <button type="button" onClick={facets.retry}>Retry filters</button></p>}
      <div className="dir-actions"><button type="submit">Search universities</button><button type="button" onClick={() => { setDraft(empty); setFilters(empty); setPage(1); }}>Reset directory</button></div>
    </form>
        <Feedback resource={resource} />{result && <><p role="status">{result.total} {result.total === 1 ? 'institution' : 'institutions'} | page {page}</p>{!result.data.length && <p>No institutions match these filters.</p>}<div className="platform-grid">{result.data.map(row => <article className="platform-card" key={row.id}><h2><FieldValue value={row.name} /></h2><p>{[row.state, row.district, row.city].filter(Boolean).join(' | ')}</p><p>{row.category} | {row.identifier}</p>{safeEventUrl(row.website) && <a href={safeEventUrl(row.website)} target="_blank" rel="noopener noreferrer">Institution website</a>}{safeEventUrl(row.source_url) && <p><a href={safeEventUrl(row.source_url)} target="_blank" rel="noopener noreferrer">Directory source</a></p>}<div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap', margin: '0.5rem 0' }}><Link to={`/?institutionId=${row.id}`}>View college hackathons</Link><button type="button" onClick={() => setReporting(row)}>Report an issue</button></div><small>Directory verified: <FieldValue value={date(row.last_verified_at, true)} /></small></article>)}</div><nav aria-label="Directory pages" className="platform-pagination"><button disabled={page <= 1 || resource.loading} onClick={() => setPage(value => value - 1)}>Previous institutions</button><span>Page {page} of {Math.max(1, Math.ceil(result.total / 25))}</span><button disabled={page * 25 >= result.total || resource.loading} onClick={() => setPage(value => value + 1)}>Next institutions</button></nav></>}
    <ReportIssueModal open={!!reporting} onClose={closeReport} listingType="institution" listingId={reporting?.id} listingName={reporting?.name} />
  </section>;
}

function EventDetails({ saved, toggle }) {
  const { id } = useParams();
  const resource = useResource(useCallback(signal => api.event(id, signal), [id]));
  const discovery = useResource(useCallback(signal => api.eventDiscovery(id, signal), [id]));
  const [reportOpen, setReportOpen] = useState(false);
  const closeReport = useCallback(() => setReportOpen(false), []);
  const event = resource.data;
  const link = safeEventUrl(event?.url);
  const registrationLink = safeEventUrl(event?.registration_url);
  return <section className="platform-detail"><Link to="/explore">← Back to events</Link><Feedback resource={resource} />{event && <>
    <span className="platform-eyebrow">EVENT DETAILS</span><h1><FieldValue value={event.title} /></h1><p className="platform-description"><FieldValue value={event.description} /></p>
    <dl><div><dt>Starts</dt><dd><FieldValue value={date(event.start_date, event.description?.includes('Date precision: day'))} /></dd></div><div><dt>Ends</dt><dd><FieldValue value={date(event.end_date, event.description?.includes('Date precision: day'))} /></dd></div><div><dt>Registration deadline</dt><dd><FieldValue value={date(event.registration_deadline)} /></dd></div><div><dt>Location / mode</dt><dd><FieldValue value={event.location} /> / <FieldValue value={event.mode} /></dd></div><div><dt>Prize</dt><dd><FieldValue value={event.prize} /></dd></div><div><dt>Source</dt><dd><FieldValue value={event.source} /></dd></div><div><dt>State</dt><dd><FieldValue value={event.state} /></dd></div><div><dt>Eligibility</dt><dd><FieldValue value={event.eligibility} /></dd></div></dl>
    <small>Last source update: {date(event.scraped_at)}</small>
    <ProviderCredit acquisition={event.acquisition} />
    <button onClick={() => toggle(event.id)} aria-pressed={saved.includes(event.id)}>{saved.includes(event.id) ? 'Remove saved event' : 'Save to account'}</button>
    {link ? <a className="platform-action" href={link} target="_blank" rel="noopener noreferrer">Visit organizer website <ExternalLink size={16} /></a> : <p>No valid organizer link is available.</p>}
    {registrationLink && <a className="platform-action" href={registrationLink} target="_blank" rel="noopener noreferrer">Registration information <ExternalLink size={16} /></a>}
    <p className="platform-muted">Source observed: <FieldValue value={date(event.scraped_at)} />. This is a stored snapshot; check the organizer for changes.</p>
    <section aria-label="Discovery history"><h2>Discovery and update history</h2><Feedback resource={discovery} />
      {discovery.data && <>{discovery.data.evidence.length === 0 && <p>No automated discovery evidence is recorded for this event.</p>}
        {discovery.data.evidence.slice(0, 3).map((item, index) => <p key={index}>Collected by {item.source} at {date(item.observed_at)} using {item.adapter_version}.</p>)}
        {discovery.data.versions.map(item => <details key={item.version}><summary>Version {item.version} · {date(item.observed_at)}</summary>
          <p>Recorded fields: {item.changed_fields.join(', ') || 'Initial adopted snapshot'}</p>
          <p>{item.snapshot.title}</p><p>Starts: {date(item.snapshot.start_date, item.snapshot.description?.includes('Date precision: day'))}</p></details>)}</>}
    </section>
    <button type="button" onClick={() => setReportOpen(true)}>Report inaccurate or outdated listing</button>
    <ReportIssueModal open={reportOpen} onClose={closeReport} listingType="hackathon" listingId={event.id} listingName={event.title} />
    <p className="platform-muted">Registration takes place on the organizer’s website. This portal does not register you.</p>
  </>}</section>;
}

function Bookmarks({ saved, toggle }) {
  const { user } = useAuth();
  const resource = useResource(useCallback(signal => user ? api.saved(signal).then(rows => rows.filter(row => saved.includes(row.id))) : Promise.resolve([]), [user, saved]));
  return <section><h1>Saved events</h1><p>Saved to your account. Enable email reminders in Preferences.</p>
    {!user && <Link to="/login">Sign in to view saved events</Link>}<Feedback resource={resource} />
    {user && resource.data?.length === 0 && <p>No saved events yet.</p>}
    <div className="platform-grid">{resource.data?.map(event => <EventCard key={event.id} event={event} saved toggle={toggle} />)}</div></section>;
}

function DiscoveryCoverage() {
  const resource = useResource(api.discoveryCoverage);
  const runs = useResource(api.discoveryRuns);
  const labels = { institutions_indexed: 'Institutions indexed', institutions_with_verified_websites: 'Verified institution websites', approved_sources: 'Approved sources', institutions_with_approved_sources: 'Institutions with approved sources', sources_successfully_checked: 'Sources successfully checked', events_discovered: 'Announcement revisions discovered', validated_events: 'Validated event revisions', pending_review: 'Awaiting review', duplicate_records: 'Duplicate observations', failed_collections: 'Failed collections', sources_awaiting_permission: 'Sources awaiting permission' };
  return <section aria-label="Discovery coverage"><h2>Discovery coverage and failures</h2><p>Source coverage does not measure hackathon coverage. Only reviewed announcements enter the public catalog.</p><Feedback resource={resource} />
    {resource.data && <><dl>{Object.entries(labels).map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{resource.data[key]}</dd></div>)}</dl><p>Last successful collection: {date(resource.data.last_successful_collection)}</p></>}
    <h3>Recent collection runs</h3><Feedback resource={runs} />{runs.data?.length === 0 && <p>No collection runs recorded.</p>}
    <ul>{runs.data?.slice(0, 20).map(run => <li key={run.id}>{run.source_key || run.source_id}: {run.status} ? {date(run.started_at)}{run.error_code ? ` ? ${run.error_code}` : ''}</li>)}</ul>
  </section>;
}

function Admin() {
  const { user } = useAuth();
  const resource = useResource(useCallback(signal => user ? api.admin(signal) : Promise.reject(new Error('Sign in to request admin access.')), [user]));
  return <section><h1>Administration</h1>{['administrator', 'source_manager'].includes(user?.role) && <DiscoveryCoverage />}<p>The backend checks current permissions on every request.</p><Feedback resource={resource} />
    {!user && <Link to="/login">Sign in</Link>}{resource.data && <><div className="platform-grid">{Object.entries(resource.data.stats).map(([key, value]) => <article className="platform-card" key={key}><h2>{value}</h2><p>{key.replaceAll('_', ' ')}</p></article>)}</div>
      <h2>Users</h2><div className="platform-table" tabIndex={0} role="region" aria-label="User accounts table"><table><thead><tr><th>Name</th><th>Email</th><th>Status</th><th>Roles</th></tr></thead><tbody>{resource.data.users.map(user => <tr key={user.id}><td>{user.name}</td><td>{user.email}</td><td>{user.status}</td><td>{user.roles.join(', ')}</td></tr>)}</tbody></table></div>
      <h2>Organizations</h2><ul>{resource.data.organizations.map(org => <li key={org.id}>{org.name}</li>)}</ul>
      <p className="platform-muted">Use the administration tools below to manage records, review announcements, and inspect audit history.</p></>}
    {user?.role === 'administrator' && <AdminWorkspace />}
  </section>;
}

function Predictions() {
  const resource = useResource(api.predictions);
  const readiness = useResource(api.predictionReadiness);
  return <section className="predictions-page">
    <div className="predictions-header">
      <span className="platform-eyebrow">Forecasting &amp; readiness</span>
      <h1>Predictions</h1>
      <p className="platform-muted">Prediction - not officially announced. Only forecasts from an approved, calibrated model meeting the public confidence policy appear here. Organizer dates may change.</p>
    </div>
    <Feedback resource={resource} /><Feedback resource={readiness} />
    {readiness.data && (
      <div className="predictions-metrics" aria-label="Prediction data readiness">
        <div className="predictions-metric-card">
          <span className="predictions-metric-label">Reviewed event editions</span>
          <span className="predictions-metric-value">{readiness.data.reviewed_editions}</span>
        </div>
        <div className="predictions-metric-card">
          <span className="predictions-metric-label">Recurring series</span>
          <span className="predictions-metric-value">{readiness.data.recurring_series}</span>
        </div>
        <div className="predictions-metric-card">
          <span className="predictions-metric-label">Model status</span>
          <span className="predictions-metric-badge">{resource.data?.length ? 'Published' : 'Uncalibrated'}</span>
        </div>
      </div>
    )}
    <div className="platform-grid">{resource.data?.map(row => <article className="platform-card" key={row.organization_id}>
      <h2>{row.organization}</h2><p>Prediction - not officially announced</p>
      <p>{row.window ? `${row.window.start} to ${row.window.end}` : 'No supported date window'}</p>
      <p>Confidence: {row.confidence_band || 'unavailable'}</p><p>{row.reasoning}</p>
      <small>Model: {row.model_version || 'unavailable'}; generated: {date(row.generated_at)}. {row.historical_events} distinct historical event dates.</small>
      {row.evidence?.length > 0 && <details><summary>Historical source evidence (latest 10 records)</summary><ul>{row.evidence.map((item, index) =>
        <li key={`${item.date}-${index}`}>{item.date}: {safeEventUrl(item.url) ? <a href={safeEventUrl(item.url)} target="_blank" rel="noopener noreferrer">{item.title}</a> : item.title}</li>)}</ul></details>}
    </article>)}</div>
    {resource.data?.length === 0 && (
      <div className="predictions-empty-card">
        <h2>No eligible public predictions yet</h2>
        {readiness.data?.reason && <p className="platform-muted">{readiness.data.reason}</p>}
        <p className="platform-muted">The current baseline is uncalibrated; insufficient or sub-threshold forecasts remain internal for evaluation.</p>
        <Link className="predictions-cta" to="/explore">Browse verified events in Explore</Link>
      </div>
    )}
  </section>;
}

function ProfileEditor() {
  const { user } = useAuth();
  const [name, setName] = useState(user?.name || '');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function submit(event) {
    event.preventDefault(); setBusy(true); setMessage('');
    try { await api.updateProfile(name); setMessage('Display name updated.'); }
    catch (error) { setMessage(error.message); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit} aria-label="Account profile"><label>Display name<input value={name} required minLength={1} maxLength={100} onChange={event => setName(event.target.value)} /></label><button disabled={busy || !name.trim()}>{busy ? 'Saving name...' : 'Update display name'}</button>{message && <p role="status">{message}</p>}</form>;
}

function CareerRecommendationCard({ item }) {
  const isInternship = item.entityType === 'internship';
  return (
    <article className="platform-card">
      <div className="rec-card-badges">
        <span className={`rec-entity-badge rec-entity-${item.entityType}`}>
          {isInternship ? 'Internship' : 'Job'}
        </span>
        {item.isFresh && <span className="rec-fresh-badge">Within 14 days</span>}
      </div>
      <h3>{item.title}</h3>
      <p className="rec-employer">{item.employer}</p>
      <dl>
        <div><dt>Location</dt><dd>{item.location}</dd></div>
        <div><dt>Work mode</dt><dd>{item.mode}</dd></div>
        <div><dt>Compensation</dt><dd>{item.compensation}</dd></div>
        <div><dt>Source</dt><dd>{item.source}</dd></div>
      </dl>
      {item.reasons.length > 0 && <p>{item.reasons.join(' · ')}</p>}
      <small>Posted: {date(item.postedAt, true)}</small>
      <div className="rec-card-actions">
        {item.applyUrl
          ? <a className="platform-action" href={item.applyUrl} target="_blank" rel="noopener noreferrer">Apply externally <ExternalLink size={15} /></a>
          : <span className="platform-muted">External link unavailable</span>}
        <Link className="platform-action" to={isInternship ? '/internships' : '/jobs'}>
          Browse {isInternship ? 'internships' : 'jobs'} →
        </Link>
      </div>
    </article>
  );
}

function Personalization() {
  const { user } = useAuth();
  const resource = useResource(useCallback(signal => api.request('/account/discovery-preferences', { signal }), []));
  const recommendations = useResource(useCallback(signal => api.request('/account/recommendations', { signal }), []));
  const careerCatalog = useResource(useCallback(async signal => {
    const [jobsResult, internshipsResult] = await Promise.allSettled([
      api.jobs({ page: 1, pageSize: 24 }, signal),
      api.internships({ page: 1, pageSize: 24 }, signal),
    ]);
    return {
      jobs: jobsResult.status === 'fulfilled' ? jobsResult.value.data : null,
      jobsError: jobsResult.status === 'rejected' ? (jobsResult.reason?.message || 'Jobs catalog unavailable.') : null,
      internships: internshipsResult.status === 'fulfilled' ? internshipsResult.value.data : null,
      internshipsError: internshipsResult.status === 'rejected' ? (internshipsResult.reason?.message || 'Internships catalog unavailable.') : null,
    };
  }, []));
  const [draft, setDraft] = useState(null);
  const [savedPreferences, setSavedPreferences] = useState(null);
  const [recFilter, setRecFilter] = useState('all');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const values = draft || resource.data;
  const activePreferences = savedPreferences || resource.data || values || {};

  async function submit(event) {
    event.preventDefault(); setBusy(true); setMessage('');
    try {
      const updated = await api.request('/account/discovery-preferences', { method: 'PUT', body: values });
      setSavedPreferences(updated);
      setDraft(updated);
      setMessage('Discovery preferences saved.');
      recommendations.retry();
      careerCatalog.retry();
    }
    catch (error) { setMessage(error.message); }
    finally { setBusy(false); }
  }

  const backendRecs = normalizeBackendRecommendations(recommendations.data);
  const clientJobs = matchCareerRecommendations(careerCatalog.data?.jobs || [], activePreferences, 'job');
  const clientInternships = matchCareerRecommendations(careerCatalog.data?.internships || [], activePreferences, 'internship');
  const recommendedJobs = [...backendRecs.jobs, ...clientJobs.filter(item => !backendRecs.jobs.some(existing => existing.id === item.id))];
  const recommendedInternships = [...backendRecs.internships, ...clientInternships.filter(item => !backendRecs.internships.some(existing => existing.id === item.id))];
  const recommendedHackathons = backendRecs.hackathons;

  const showHackathons = recFilter === 'all' || recFilter === 'hackathons';
  const showJobs = recFilter === 'all' || recFilter === 'jobs';
  const showInternships = recFilter === 'all' || recFilter === 'internships';
  const visibleCount = (showHackathons ? recommendedHackathons.length : 0)
    + (showJobs ? recommendedJobs.length : 0)
    + (showInternships ? recommendedInternships.length : 0);
  const totalCount = recommendedHackathons.length + recommendedJobs.length + recommendedInternships.length;

  return <section aria-label="Personalization"><h2>Your account and interests</h2><ProfileEditor /><p>{user?.name} · {user?.email}</p><Feedback resource={resource} />
    {values && <form onSubmit={submit}>{Object.entries({preferred_location:'Preferred city or location',preferred_mode:'Preferred mode',interests:'Interests (comma separated)'}).map(([key,label]) => <label key={key}>{label}<input value={values[key]} maxLength={key === 'interests' ? 255 : key === 'preferred_mode' ? 50 : 100} onChange={event => setDraft({...values,[key]:event.target.value})} /></label>)}<label><input type="checkbox" checked={values.in_app_reminders} onChange={event => setDraft({...values,in_app_reminders:event.target.checked})} />In-app saved-event reminders</label><button disabled={busy}>Save discovery preferences</button></form>}
    {message && <p role="status">{message}</p>}
    <h2>Recommended for you</h2>
    <p>Matches use stated preferences and saved events across hackathons, jobs, and internships. Relevance scores are rules, not prediction probabilities.</p>
    <div className="rec-filter-bar" role="group" aria-label="Filter recommendations by category">
      {[
        { key: 'all', label: 'All', count: totalCount },
        { key: 'hackathons', label: 'Hackathons', count: recommendedHackathons.length },
        { key: 'jobs', label: 'Jobs', count: recommendedJobs.length },
        { key: 'internships', label: 'Internships', count: recommendedInternships.length },
      ].map(tab => (
        <button
          key={tab.key}
          type="button"
          className={`rec-filter-btn ${recFilter === tab.key ? 'active' : ''}`}
          aria-pressed={recFilter === tab.key}
          onClick={() => setRecFilter(tab.key)}
        >
          {tab.label} <span className="platform-tab-badge">{tab.count}</span>
        </button>
      ))}
    </div>
    <Feedback resource={recommendations} />
    {careerCatalog.loading && <p role="status">Checking matching jobs and internships…</p>}
    {(careerCatalog.data?.jobsError || careerCatalog.data?.internshipsError) && !backendRecs.jobs.length && !backendRecs.internships.length && (
      <p className="platform-muted">Recommended jobs and internships are currently unavailable until the career listings API responds.</p>
    )}
    {!recommendations.loading && !careerCatalog.loading && visibleCount === 0 && (
      <p>No matching recommendations yet. Add interests, preferred location, preferred mode, or save events to improve matching.</p>
    )}
    <div className="platform-grid">
      {showHackathons && recommendedHackathons.map(({ event, reasons }) => (
        <article className="platform-card" key={`hackathon-${event.id}`}>
          <div className="rec-card-badges">
            <span className="rec-entity-badge rec-entity-hackathon">Hackathon</span>
            {event.mode && <span className="rec-meta-badge">{event.mode}</span>}
          </div>
          <h3><Link to={`/event/${event.id}`}>{event.title}</Link></h3>
          <p className="platform-muted">{event.location || 'Location not provided'} · Starts: {date(event.start_date, event.description?.includes('Date precision: day'))}</p>
          <p>{reasons.join(' · ')}</p>
        </article>
      ))}
      {showJobs && recommendedJobs.map(item => <CareerRecommendationCard key={`job-${item.id}`} item={item} />)}
      {showInternships && recommendedInternships.map(item => <CareerRecommendationCard key={`internship-${item.id}`} item={item} />)}
    </div>
  </section>;
}

function Preferences() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState('hackathons');
  const [message, setMessage] = useState(null);
  const notifications = useResource(useCallback(signal => user ? api.notifications(signal) : Promise.resolve([]), [user]));
  async function markRead(id) {
    try { await api.readNotification(id); notifications.retry(); }
    catch (error) { setMessage(error.message); }
  }
  return <section className="preferences-page"><div className="preferences-header"><h1>Preferences and notifications</h1><p className="platform-muted">Manage your interests and in-app notifications.</p></div>
    {!user && <Link to="/login">Sign in to manage preferences</Link>}
    {user && <>
      <div className="platform-tabs preferences-tabs" role="tablist" aria-label="Preference categories">
        <button role="tab" id="pref-tab-hackathons" className="platform-tab" aria-selected={activeTab === 'hackathons'} aria-controls="pref-panel-hackathons" onClick={() => setActiveTab('hackathons')}>
          Hackathons
        </button>
        <button role="tab" id="pref-tab-jobs" className="platform-tab" aria-selected={activeTab === 'jobs'} aria-controls="pref-panel-jobs" onClick={() => setActiveTab('jobs')}>
          Jobs/Internships
        </button>
        <button role="tab" id="pref-tab-investors" className="platform-tab" aria-selected={activeTab === 'investors'} aria-controls="pref-panel-investors" onClick={() => setActiveTab('investors')}>
          Investors
        </button>
      </div>
      <div role="tabpanel" id="pref-panel-hackathons" aria-labelledby="pref-tab-hackathons" hidden={activeTab !== 'hackathons'}>
        <Personalization key={user.id} />
        {message && <p role="status">{message}</p>}
        <div className="notifications-section">
          <h2>Account notifications</h2>
          <Feedback resource={notifications} />
          {notifications.data?.length === 0 && <p className="platform-muted">No account notifications yet.</p>}
          <div className="notifications-list">
            {notifications.data?.map(row => (
              <article className="platform-card notification-card" key={row.id}>
                <div className="notification-card-body">
                  <h3>{row.title}</h3>
                  <p className="platform-muted">{row.message}</p>
                </div>
                <div className="notification-card-action">
                  {row.is_read
                    ? <span className="notification-read-badge">Read</span>
                    : <button type="button" onClick={() => markRead(row.id)}>Mark as read</button>}
                </div>
              </article>
            ))}
          </div>
        </div>
      </div>
      <div role="tabpanel" id="pref-panel-jobs" aria-labelledby="pref-tab-jobs" hidden={activeTab !== 'jobs'}>
        <section className="preferences-card" aria-label="Job preferences">
          <h2>Career & Internship Preferences</h2>
          <p className="platform-muted">Configure role types, preferred locations, and hiring alerts for engineering jobs and internships.</p>
          <form onSubmit={e => { e.preventDefault(); setMessage('Job preferences saved.'); }} className="preferences-form">
            <label>Target roles (e.g. Frontend, Fullstack, AI/ML)<input placeholder="Frontend Developer, ML Engineer" /></label>
            <label>Work arrangement
              <select defaultValue="all">
                <option value="all">Any (Remote, Hybrid, In-Person)</option>
                <option value="remote">Remote only</option>
                <option value="hybrid">Hybrid</option>
                <option value="in_person">In-person</option>
              </select>
            </label>
            <label><input type="checkbox" defaultChecked />In-app new internship alerts</label>
            <label><input type="checkbox" />Weekly summary email</label>
            <button type="submit">Save job preferences</button>
          </form>
        </section>
      </div>
      <div role="tabpanel" id="pref-panel-investors" aria-labelledby="pref-tab-investors" hidden={activeTab !== 'investors'}>
        <section className="preferences-card" aria-label="Investor preferences">
          <h2>Investor & Fundraising Preferences</h2>
          <p className="platform-muted">Specify startup stage and funding interests to receive curated investor matchmaking opportunities.</p>
          <form onSubmit={e => { e.preventDefault(); setMessage('Investor preferences saved.'); }} className="preferences-form">
            <label>Stage focus
              <select defaultValue="seed">
                <option value="pre_seed">Pre-Seed / Idea</option>
                <option value="seed">Seed</option>
                <option value="series_a">Series A</option>
                <option value="growth">Growth</option>
              </select>
            </label>
            <label>Sector focus (comma separated)<input placeholder="AI/ML, Developer Tools, FinTech" /></label>
            <label><input type="checkbox" defaultChecked />Notify when verified investors view demo submissions</label>
            <label><input type="checkbox" />Pitch event reminders</label>
            <button type="submit">Save investor preferences</button>
          </form>
        </section>
      </div>
    </>}
  </section>;
}


function UnknownBadge() {
  return <span className="platform-unknown-badge">Unknown</span>;
}

function FieldValue({ value }) {
  const missing = value == null
    || (typeof value === 'string' && ['', 'unknown', 'not provided', 'not available', 'n/a', 'none', 'null', 'undefined'].includes(value.trim().toLocaleLowerCase()))
    || (typeof value === 'number' && !Number.isFinite(value))
    || (typeof value !== 'string' && typeof value !== 'number');
  return missing ? <UnknownBadge /> : value;
}

function LiveInvestorDirectory() {
  const { search: locationSearch } = useLocation();
  const [filters, setFilters] = useState({ industry: '', country: '', stage: '', portfolio: '' });
  const [draft, setDraft] = useState(filters);
  const resource = useResource(useCallback(signal => api.investors(filters, signal), [filters]));
  const [query, setQuery] = useState(() => new URLSearchParams(locationSearch).get('q') || '');
  const investors = Array.isArray(resource.data) ? resource.data : [];
  const search = query.trim().toLocaleLowerCase();
  const matchingInvestors = investors.filter(investor => {
    const funds = Array.isArray(investor?.funds) ? investor.funds : [];
    return [investor?.name, ...funds.map(fund => fund?.name)]
      .some(value => typeof value === 'string' && value.toLocaleLowerCase().includes(search));
  });

  return <section className="platform-directory">
    <span className="platform-eyebrow">Directory</span>
    <h1>Investors</h1>
    <p>Search the investor directory and view published portfolio information.</p>
    <form className="investor-filters" onSubmit={event => { event.preventDefault(); setFilters({ ...draft }); }}>
      <label>Industry<input value={draft.industry} maxLength={255} onChange={event => setDraft({ ...draft, industry: event.target.value })} /></label>
      <label>Country<input value={draft.country} maxLength={255} onChange={event => setDraft({ ...draft, country: event.target.value })} /></label>
      <label>Stage<input value={draft.stage} maxLength={255} onChange={event => setDraft({ ...draft, stage: event.target.value })} /></label>
      <label>Portfolio<input value={draft.portfolio} maxLength={255} onChange={event => setDraft({ ...draft, portfolio: event.target.value })} /></label>
      <button type="submit">Apply investor filters</button>
      <button type="button" onClick={() => { const empty = { industry: '', country: '', stage: '', portfolio: '' }; setDraft(empty); setFilters(empty); }}>Reset filters</button>
    </form>
    <label className="platform-directory-search">Search investors or funds
      <input type="search" value={query} maxLength={255} onChange={event => setQuery(event.target.value)} />
    </label>
    <Feedback resource={resource} />
    {!resource.loading && !resource.error && matchingInvestors.length === 0
      && <div className="platform-empty"><h2>No investors found</h2><p>Try another investor or fund name.</p></div>}
    <div className="platform-grid">
      {matchingInvestors.map((investor, index) => {
        const funds = Array.isArray(investor?.funds) ? investor.funds : [];
        const fundText = funds.map(fund => fund?.name).filter(Boolean).join(', ');
        const location = [investor?.city, investor?.country].filter(Boolean).join(', ');
        const stages = Array.isArray(investor?.stages) ? investor.stages : [];
        const industries = Array.isArray(investor?.industries) ? investor.industries : [];
        return <article className="platform-card investor-live-card" key={investor?.id ?? investor?.name ?? index}>
          <div className="investor-card-head">
            <div>
              {fundText && <span className="investor-fund-label">{fundText}</span>}
              <h2>{investor?.id != null
                ? <Link to={`/investors/${investor.id}`}><FieldValue value={investor?.name} /></Link>
                : <FieldValue value={investor?.name} />}</h2>
            </div>
            {location && <span className="investor-location-pill">{location}</span>}
          </div>
          {stages.length > 0 && (
            <div className="investor-chips">
              {stages.map((stage, i) => <span key={i} className="investor-stage-chip">{stage}</span>)}
            </div>
          )}
          {industries.length > 0 && (
            <div className="investor-chips">
              {industries.map((ind, i) => <span key={i} className="investor-industry-chip">{ind}</span>)}
            </div>
          )}
          <div className="investor-card-footer">
            {investor?.id != null
              ? <Link className="investor-profile-btn" to={`/investors/${investor.id}`}>View profile →</Link>
              : <span />}
            {investor?.website && (
              <a className="investor-website-btn" href={investor.website} target="_blank" rel="noreferrer">
                Website ↗
              </a>
            )}
          </div>
        </article>;
      })}
    </div>
  </section>;
}

function LiveInvestorDetails() {
  const { id } = useParams();
  const [filters, setFilters] = useState({ industry: '', country: '', stage: '', portfolio: '' });
  const [draft, setDraft] = useState(filters);
  const resource = useResource(useCallback(signal => api.investor(id, filters, signal), [id, filters]));
  const investor = resource.data;
  const funds = Array.isArray(investor?.funds) ? investor.funds : [];
  const portfolio = Array.isArray(investor?.portfolio) ? investor.portfolio : [];

  return <section className="platform-directory platform-detail">
    <p><Link to="/investors">Back to investors</Link></p>
    <form className="investor-filters" onSubmit={event => { event.preventDefault(); setFilters({ ...draft }); }}>
      <label>Industry<input value={draft.industry} maxLength={255} onChange={event => setDraft({ ...draft, industry: event.target.value })} /></label>
      <label>Country<input value={draft.country} maxLength={255} onChange={event => setDraft({ ...draft, country: event.target.value })} /></label>
      <label>Stage<input value={draft.stage} maxLength={255} onChange={event => setDraft({ ...draft, stage: event.target.value })} /></label>
      <label>Portfolio<input value={draft.portfolio} maxLength={255} onChange={event => setDraft({ ...draft, portfolio: event.target.value })} /></label>
      <button type="submit">Apply portfolio filters</button>
      <button type="button" onClick={() => { const empty = { industry: '', country: '', stage: '', portfolio: '' }; setDraft(empty); setFilters(empty); }}>Reset filters</button>
    </form>
    <Feedback resource={resource} />
    {investor && <>
      <span className="platform-eyebrow">Investor</span>
      <h1><FieldValue value={investor.name} /></h1>
      <h2>Funds</h2>
      {funds.length
        ? <ul>{funds.map((fund, index) => <li key={fund?.id ?? index}><FieldValue value={fund?.name} /></li>)}</ul>
        : <p><UnknownBadge /></p>}
      <h2>Portfolio</h2>
      {portfolio.length
        ? <div className="platform-grid">{portfolio.map((investment, index) => {
          const startup = investment?.startup || {};
          return <article className="platform-card" key={investment?.id ?? index}>
            <h3><FieldValue value={startup.name} /></h3>
            <dl>
              <div><dt>Industry</dt><dd><FieldValue value={startup.industry} /></dd></div>
              <div><dt>Country</dt><dd><FieldValue value={startup.country} /></dd></div>
              <div><dt>Stage</dt><dd><FieldValue value={investment?.stage} /></dd></div>
              <div><dt>Check size</dt><dd><FieldValue value={investment?.check_size} /></dd></div>
              <div><dt>Round amount</dt><dd><FieldValue value={investment?.round_amount} /></dd></div>
            </dl>
          </article>;
        })}</div>
        : <p>No portfolio details are available. <UnknownBadge /></p>}
    </>}
  </section>;
}

function GlobalSearch() {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [searchState, setSearchState] = useState({ query: '', results: null, error: '' });
  const search = query.trim();
  const resolved = searchState.query === search;
  const results = resolved && searchState.results
    ? searchState.results
    : { events: [], institutions: [], jobs: [], internships: [], investors: [], investorsUnavailable: false };
  const loading = search.length >= 2 && !resolved;
  const error = resolved ? searchState.error : '';

  useEffect(() => {
    if (search.length < 2) {
      return;
    }

    const controller = new AbortController();

    const timer = setTimeout(async () => {
      const [eventsResult, institutionsResult, investorsResult, jobsResult, internshipsResult] = await Promise.allSettled([
        api.events({ q: search, page: 1, pageSize: 5 }, controller.signal),
        api.institutions('', search, controller.signal, 1, 5),
        api.investors(undefined, controller.signal),
        api.jobs({ role: search, pageSize: 5 }, controller.signal),
        api.internships({ role: search, pageSize: 5 }, controller.signal),
      ]);

      if (controller.signal.aborted) return;

      const investors = investorsResult.status === 'fulfilled' && Array.isArray(investorsResult.value)
        ? investorsResult.value.filter(investor => {
          const funds = Array.isArray(investor?.funds) ? investor.funds : [];
          return [investor?.name, ...funds.map(fund => fund?.name)]
            .some(value => typeof value === 'string' && value.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
        }).slice(0, 5)
        : [];

      const newResults = {
        events: eventsResult.status === 'fulfilled'
          ? eventsResult.value.data || []
          : [],
        institutions: institutionsResult.status === 'fulfilled'
          ? institutionsResult.value.data || []
          : [],
        investors,
        jobs: jobsResult.status === 'fulfilled' ? jobsResult.value.data : [],
        internships: internshipsResult.status === 'fulfilled' ? internshipsResult.value.data : [],
        jobsUnavailable: jobsResult.status === 'rejected',
        internshipsUnavailable: internshipsResult.status === 'rejected',
        investorsUnavailable: investorsResult.status === 'rejected',
      };

      const searchError = (
        eventsResult.status === 'rejected' &&
        institutionsResult.status === 'rejected' &&
        jobsResult.status === 'rejected' && internshipsResult.status === 'rejected' &&
        investorsResult.status === 'rejected'
      ) ? 'Search is currently unavailable. Please try again.' : '';
      setSearchState({ query: search, results: newResults, error: searchError });
    }, 350);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [search]);

  const hasResults =
    results.jobs.length > 0 || results.internships.length > 0 || results.events.length > 0 || results.institutions.length > 0 || results.investors.length > 0;

  function handleSearchSubmit(event) {
    event.preventDefault();
    const rawSearch = query.trim();
    const search = rawSearch.toLocaleLowerCase();
    if (!rawSearch) return;

    const categoryRoute = /\binternships?\b/.test(search) ? '/internships'
      : /\bjobs?\b/.test(search) ? '/jobs'
        : /\binvestors?\b/.test(search) ? '/investors'
          : null;
    const eventResult = results.events[0];
    const institutionResult = results.institutions[0];
    const investorResult = results.investors[0];
    const destination = categoryRoute
      ? `${categoryRoute}?q=${encodeURIComponent(rawSearch)}`
      : (eventResult ? `/event/${eventResult.id}` : null)
      || (institutionResult ? `/?institutionId=${institutionResult.id}` : null)
      || (investorResult?.id != null ? `/investors/${investorResult.id}` : null)
      || (results.jobs.length ? `/jobs?q=${encodeURIComponent(rawSearch)}` : null)
      || (results.internships.length ? `/internships?q=${encodeURIComponent(rawSearch)}` : null)
      || `/explore?search=${encodeURIComponent(rawSearch)}`;

    if (destination) {
      navigate(destination);
      setQuery('');
    }
  }

  return (
    <form className="global-search" role="search" onSubmit={handleSearchSubmit}>
      <div className="global-search-input">
        <button type="submit" aria-label="Submit search"><Search size={19} /></button>

        <input
          type="search"
          value={query}
          maxLength={255}
          placeholder="Search..."
          aria-label="Search events, universities, jobs, internships, and investors"
          onChange={(event) => setQuery(event.target.value)}
        />

        {query && (
          <button type="button" aria-label="Clear search" onClick={() => setQuery('')}>
            <X size={17} />
          </button>
        )}
      </div>

      {query.trim().length >= 2 && (
        <div
          id="global-search-results"
          className="global-search-dropdown"
          role="region"
          aria-label="Search results"
          aria-live="polite"
        >
          {loading && <p role="status">Searching...</p>}

          {error && <p role="alert">{error}</p>}

          {!loading && !error && (
            <>
              {results.events.length > 0 && (
                <div className="search-category">
                  <h3>Hackathons & Events</h3>

                  {results.events.map((event) => (
                    <Link
                      key={event.id}
                      to={`/event/${event.id}`}
                      onClick={() => setQuery('')}
                    >
                      <FieldValue value={event.title} />
                    </Link>
                  ))}
                </div>
              )}

              {results.institutions.length > 0 && (
                <div className="search-category">
                  <h3>Universities</h3>

                  {results.institutions.map((institution) => (
                    <Link
                      key={institution.id}
                      to={`/?institutionId=${institution.id}`}
                      onClick={() => setQuery('')}
                    >
                      <FieldValue value={institution.name} />
                    </Link>
                  ))}
                </div>
              )}

              <div className="search-category">
                <h3>Jobs</h3>
                <Link to={`/jobs?q=${encodeURIComponent(query.trim())}`} onClick={() => setQuery('')}>
                  Search jobs for “{query.trim()}”
                </Link>
                {results.jobsUnavailable && <p role="status">Unable to search jobs.</p>}
                {results.jobs.map(row => (
                  <Link key={row.id} to={`/jobs?q=${encodeURIComponent(row.title)}`} onClick={() => setQuery('')}>
                    {row.title} · {row.employer}
                  </Link>
                ))}
              </div>

              <div className="search-category">
                <h3>Internships</h3>
                <Link to={`/internships?q=${encodeURIComponent(query.trim())}`} onClick={() => setQuery('')}>
                  Search internships for “{query.trim()}”
                </Link>
                {results.internshipsUnavailable && <p role="status">Unable to search internships.</p>}
                {results.internships.map(row => (
                  <Link key={row.id} to={`/internships?q=${encodeURIComponent(row.title)}`} onClick={() => setQuery('')}>
                    {row.title} · {row.employer}
                  </Link>
                ))}
              </div>

              <div className="search-category">
                <h3>Investors</h3>
                {results.investors.map((investor, index) => (
                  investor?.id != null
                    ? <Link key={investor.id} to={`/investors/${investor.id}`} onClick={() => setQuery('')}>
                      <FieldValue value={investor?.name} />
                    </Link>
                    : <span key={investor?.name || index}><FieldValue value={investor?.name} /></span>
                ))}
                {results.investorsUnavailable
                  ? <p role="status">Investor results unavailable <UnknownBadge /></p>
                  : results.investors.length === 0 && <p>No matching investors found.</p>}
              </div>

              {!hasResults && !results.jobsUnavailable && !results.internshipsUnavailable && !results.investorsUnavailable && (
                <p>No matching results found.</p>
              )}
            </>
          )}
        </div>
      )}
    </form>
  );
}



export default function LivePlatform() {
  const { user, logout, isLoading, authError } = useAuth();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => window.matchMedia('(min-width: 761px) and (max-width: 1100px)').matches);
  const [isMobileNavigation, setIsMobileNavigation] = useState(() => window.matchMedia('(max-width: 760px)').matches);
  const sidebarRef = useRef(null);
  const sidebarToggleRef = useRef(null);
  const canAccessAdmin = ['administrator', 'source_manager'].includes(user?.role);
  const closeNavigationMenus = useCallback(() => {
    setMobileOpen(false);
    if (isMobileNavigation) sidebarToggleRef.current?.focus();
  }, [isMobileNavigation]);
  const closeNavigationAndRestoreFocus = useCallback(() => {
    setMobileOpen(false);
    sidebarToggleRef.current?.focus();
  }, []);
  const [dark, setDark] = useState(false);
  const [savedState, setSavedState] = useState({ userId: null, ids: [] });
  const saved = savedState.userId === user?.id ? savedState.ids : [];
  const [bookmarkError, setBookmarkError] = useState(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const mediaQuery = window.matchMedia('(max-width: 760px)');
    const updateNavigationMode = () => {
      setIsMobileNavigation(mediaQuery.matches);
      if (!mediaQuery.matches) setMobileOpen(false);
    };
    mediaQuery.addEventListener('change', updateNavigationMode);
    return () => mediaQuery.removeEventListener('change', updateNavigationMode);
  }, []);
  useEffect(() => {
    if (!isMobileNavigation || !mobileOpen) return;
    const closeButton = sidebarRef.current?.querySelector('.platform-sidebar-close');
    closeButton?.focus();
    const handleKeyDown = event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setMobileOpen(false);
        sidebarToggleRef.current?.focus();
        return;
      }
      if (event.key !== 'Tab' || !sidebarRef.current) return;
      const focusable = [...sidebarRef.current.querySelectorAll('a[href], button:not([disabled])')];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isMobileNavigation, mobileOpen]);
  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    api.saved(controller.signal).then(rows => {
      if (!controller.signal.aborted) setSavedState({userId: user.id, ids: rows.map(row => row.id)});
    }).catch(error => { if (!controller.signal.aborted) setBookmarkError(error.message); });
    return () => controller.abort();
  }, [user]);
  useEffect(() => { if (user) setBookmarkError(''); }, [user]);
  async function toggle(id) {
    if (!user) { setBookmarkError('Sign in to save events to your account.'); return; }
    if (saving) return;
    setSaving(true);
    try {
      await api.save(id, saved.includes(id));
      const rows = await api.saved();
      setSavedState({userId: user.id, ids: rows.map(row => row.id)});
      setBookmarkError(null);
    } catch (error) { setBookmarkError(error.message); }
    finally { setSaving(false); }
  }
  useEffect(() => {
    window.scrollTo({ top: 0 });
    document.getElementById('platform-content')?.focus();
  }, [location.pathname]);
  return <div className={`platform ${dark ? 'platform-dark' : ''}`}>
    <a className="platform-skip" href="#platform-content">Skip to content</a>
    {isMobileNavigation && mobileOpen && <div aria-hidden="true" className="platform-sidebar-overlay" onClick={closeNavigationAndRestoreFocus} />}
    <div className={`platform-layout ${sidebarCollapsed ? 'platform-sidebar-collapsed' : ''} ${!isMobileNavigation && !sidebarCollapsed ? 'platform-sidebar-expanded' : ''} ${mobileOpen ? 'platform-mobile-navigation-open' : ''}`}>
      <aside
        ref={sidebarRef}
        id="platform-navigation"
        className={`platform-sidebar ${!isMobileNavigation && !sidebarCollapsed ? 'platform-sidebar-expanded' : ''}`}
        aria-label="Platform navigation"
        role={isMobileNavigation && mobileOpen ? 'dialog' : undefined}
        aria-modal={isMobileNavigation && mobileOpen ? 'true' : undefined}
      >
        <div className="platform-sidebar-heading">
          <Link className="platform-brand" to="/" aria-label="Hackathon Radar home" onClick={closeNavigationMenus}>
            <BrainCircuit size={26} aria-hidden="true" />
            <span className="platform-sidebar-label">Hackathon <strong>Radar</strong></span>
          </Link>
          <button className="platform-sidebar-close" type="button" aria-label="Close navigation" onClick={() => { if (isMobileNavigation) { closeNavigationAndRestoreFocus(); } else { setSidebarCollapsed(true); } }}>
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        <nav className="platform-sidebar-links" aria-label="Main navigation">
          <NavLink to="/explore" title="Explore" onClick={closeNavigationMenus} className={({ isActive }) => isActive || location.pathname === '/' ? 'active' : undefined} aria-current={location.pathname === '/' ? 'page' : undefined}>
            <Compass size={19} aria-hidden="true" /><span className="platform-sidebar-label">Explore</span>
          </NavLink>
          <NavLink to="/universities" title="Universities" onClick={closeNavigationMenus}>
            <GraduationCap size={19} aria-hidden="true" /><span className="platform-sidebar-label">Universities</span>
          </NavLink>
          <NavLink to="/jobs" title="Jobs" onClick={closeNavigationMenus}>
            <BriefcaseBusiness size={19} aria-hidden="true" /><span className="platform-sidebar-label">Jobs</span>
          </NavLink>
          <NavLink to="/internships" title="Internships" onClick={closeNavigationMenus}>
            <CalendarCheck size={19} aria-hidden="true" /><span className="platform-sidebar-label">Internships</span>
          </NavLink>
          <NavLink to="/investors" title="Investors" onClick={closeNavigationMenus}>
            <HandCoins size={19} aria-hidden="true" /><span className="platform-sidebar-label">Investors</span>
          </NavLink>
          <NavLink to="/saved" title="Saved Events" onClick={closeNavigationMenus}>
            <Bookmark size={19} aria-hidden="true" /><span className="platform-sidebar-label">Saved Events</span>
          </NavLink>
          <NavLink to="/predictions" title="Predictions" onClick={closeNavigationMenus}>
            <BrainCircuit size={19} aria-hidden="true" /><span className="platform-sidebar-label">Predictions</span>
          </NavLink>
          <NavLink to="/analytics" title="Analytics" onClick={closeNavigationMenus}>
            <ChartNoAxesCombined size={19} aria-hidden="true" /><span className="platform-sidebar-label">Analytics</span>
          </NavLink>
          <NavLink to="/notifications" title="Preferences" onClick={closeNavigationMenus}>
            <Settings2 size={19} aria-hidden="true" /><span className="platform-sidebar-label">Preferences</span>
          </NavLink>
          {canAccessAdmin && <NavLink to="/admin" title="Admin" onClick={closeNavigationMenus}>
            <Shield size={19} aria-hidden="true" /><span className="platform-sidebar-label">Admin</span>
          </NavLink>}
        </nav>
      </aside>
      <div className="platform-workspace">
        <header className="platform-header">
          <div className="platform-header-tools">
            <button
              ref={sidebarToggleRef}
              className="platform-sidebar-toggle"
              type="button"
              aria-label={isMobileNavigation ? (mobileOpen ? 'Close navigation' : 'Open navigation') : (sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar')}
              aria-expanded={isMobileNavigation ? mobileOpen : !sidebarCollapsed}
              aria-controls="platform-navigation"
              onClick={() => isMobileNavigation ? setMobileOpen(open => !open) : setSidebarCollapsed(collapsed => !collapsed)}
            >
              {isMobileNavigation
                ? (mobileOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />)
                : (sidebarCollapsed ? <PanelLeftOpen size={20} aria-hidden="true" /> : <PanelLeftClose size={20} aria-hidden="true" />)}
            </button>
            <GlobalSearch />
          </div>
          <div className="platform-session">
            <button className="platform-theme-toggle" aria-label={`Use ${dark ? 'light' : 'dark'} theme`} onClick={() => setDark(value => !value)}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
            {user ? <><div className="platform-user-avatar" role="img" aria-label={typeof user.name === 'string' && user.name.trim() ? user.name.trim() : 'User'}>{userInitials(user.name)}</div><button disabled={isLoading} onClick={logout}>Sign out</button></> : <Link to="/login">Sign in</Link>}
          </div>
        </header>
        <main id="platform-content" tabIndex={-1}><div className="platform-container">{authError && <p role="alert">{authError}</p>}{bookmarkError && <p role="alert">{bookmarkError}</p>}
      <Routes>
        <Route path="/" element={<Explore saved={saved} toggle={toggle} />} />
        <Route path="/home" element={<Navigate replace to="/" />} />
        <Route path="/demo/*" element={<Navigate replace to="/explore" />} />
        <Route path="/explore" element={<Explore saved={saved} toggle={toggle} />} />
        <Route path="/event/:id" element={<EventDetails saved={saved} toggle={toggle} />} />
        <Route path="/universities" element={<InstitutionDirectory />} />
        <Route path="/investors" element={<LiveInvestorDirectory key={location.search} />} />
        <Route path="/investors/:id" element={<LiveInvestorDetails />} />
        <Route path="/investors/live" element={<Navigate to="/investors" replace />} />
        <Route path="/investors/live/:id" element={<LiveInvestorDetails />} />
        <Route path="/jobs" element={<JobsPortal type="jobs" />} />
        <Route path="/internships" element={<JobsPortal type="internships" />} />
        <Route path="/analytics" element={<PlatformAnalytics />} />
        <Route path="/saved" element={<Bookmarks saved={saved} toggle={toggle} />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/admin/*" element={<Admin />} />
        <Route path="/notifications" element={<Preferences key={user?.id || "guest"} />} />
        <Route path="/predictions" element={<Predictions />} />
        <Route path="*" element={<section><h1>Page not found</h1><Link to="/">Return to events</Link></section>} />
      </Routes>
        </div></main>
        <footer className="platform-footer">Hackathon Radar · Backend catalog and saved events.</footer>
      </div>
    </div>
  </div>;
}
