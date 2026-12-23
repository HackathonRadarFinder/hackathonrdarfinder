import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BriefcaseBusiness } from 'lucide-react';
import { api, safeEventUrl } from '../services/apiClient';
import ReportIssueModal from '../components/ReportIssueModal';
import './jobs-portal.css';

const EMPTY_FILTERS = {
  role: '',
  location: '',
  remoteMode: '',
  skills: '',
  experience: '',
  postedWithinDays: '',
  employer: '',
};

export default function JobsPortal({ type = 'jobs' }) {
  const isInternship = type === 'internships';
  const heading = isInternship ? 'Internships' : 'Jobs';
  const [searchParams] = useSearchParams();
  const query = searchParams.get('q') || '';
  const [filterState, setFilterState] = useState(() => ({
    query,
    values: { ...EMPTY_FILTERS, role: query },
  }));
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  useEffect(() => {
    setPage(1);
  }, [type, query]);
  const pageSize = 20;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
    const [reporting, setReporting] = useState(null);
  const [selectedJob, setSelectedJob] = useState(null);
  const closeReport = useCallback(() => setReporting(null), []);

const filters = filterState.query === query
  ? filterState.values
  : { ...filterState.values, role: query };
  useEffect(() => {
    setPage(1);
  }, [
    filters.role,
    filters.location,
    filters.remoteMode,
    filters.skills,
    filters.experience,
    filters.postedWithinDays,
    filters.employer,
  ]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');

    const skillsList = filters.skills
      .split(',')
      .map(s => s.trim().toLowerCase())
      .filter(Boolean);

    const requestFilters = {
      role: filters.role,
      location: filters.location,
      remoteMode: filters.remoteMode,
      skills: skillsList,
      experience: filters.experience,
      postedWithinDays: filters.postedWithinDays,
      employer: filters.employer,
      page,
      pageSize,
    };

    const fetchListings = isInternship ? api.internships : api.jobs;
    fetchListings(requestFilters, controller.signal)
      .then(result => {
        setItems(result.data || []);
        setTotal(result.total ?? 0);
      })
      .catch(err => {
        if (err.name !== 'AbortError') {
          setItems([]);
          setTotal(0);
          setError(err.message || `Unable to load ${heading.toLowerCase()}.`);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [
    isInternship,
    heading,
    filters.role,
    filters.location,
    filters.remoteMode,
    filters.skills,
    filters.experience,
    filters.postedWithinDays,
    filters.employer,
  ]);

  function updateFilter(name, value) {
    setFilterState(current => {
      const values = current.query === query
        ? current.values
        : { ...current.values, role: query };
      return { query, values: { ...values, [name]: value } };
    });
  }

  function clearFilters() {
    setFilterState({
      query,
      values: { ...EMPTY_FILTERS, role: query },
    });
  }

  return (
    <section className="jobs-portal">
      <div className="jobs-hero">
        <div>
          <span className="jobs-eyebrow">HACKATHON RADAR CAREER HUB</span>
          <h1>Discover your next {isInternship ? 'internship' : 'opportunity'}</h1>
          <p>Explore opportunities, find relevant roles and keep track of listings.</p>
        </div>
        <div className="jobs-hero-icon">
          <BriefcaseBusiness size={42} />
        </div>
      </div>

      <div className="jobs-summary">
        <div>
          <strong>{loading ? '...' : total}</strong>
          <span>{heading} listings</span>
        </div>
        <div>
          <strong>{filters.role || 'All roles'}</strong>
          <span>Current keyword</span>
        </div>
        <div>
          <strong>{loading ? 'Loading' : error ? 'Offline' : 'Live'}</strong>
          <span>Backend listings API</span>
        </div>
      </div>

      <div className="jobs-layout">
        <aside className="jobs-filters">
          <div className="jobs-filter-heading">
            <h2>Filters</h2>
            <button type="button" onClick={clearFilters}>Clear all</button>
          </div>

          <label>
            Role or keyword
            <input
              value={filters.role}
              onChange={event => updateFilter('role', event.target.value)}
              placeholder="e.g. Frontend Developer"
            />
          </label>

          <label>
            Location
            <input
              value={filters.location}
              onChange={event => updateFilter('location', event.target.value)}
              placeholder="e.g. Bengaluru"
            />
          </label>

          <label>
            Work mode
            <select
              value={filters.remoteMode}
              onChange={event => updateFilter('remoteMode', event.target.value)}
            >
              <option value="">All work modes</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">On-site</option>
            </select>
          </label>

          <label>
            Required skills
            <input
              value={filters.skills}
              onChange={event => updateFilter('skills', event.target.value)}
              placeholder="Python, React, SQL"
            />
            <small>Separate skills with commas.</small>
          </label>

          <label>
            Experience
            <select
              value={filters.experience}
              onChange={event => updateFilter('experience', event.target.value)}
            >
              <option value="">All Experience Levels</option>
              <option value="fresher">Fresher</option>
              <option value="0-1">0–1 years</option>
              <option value="1-3">1–3 years</option>
              <option value="3-5">3–5 years</option>
              <option value="5+">5+ years</option>
            </select>
         </label>

          <label>
            Posted date
            <select
              value={filters.postedWithinDays}
              onChange={event => updateFilter('postedWithinDays', event.target.value)}
            >
              <option value="">Any time</option>
              <option value="1">Last 24 hours</option>
              <option value="7">Last 7 days</option>
              <option value="14">Last 14 days</option>
              <option value="30">Last 30 days</option>
            </select>
          </label>

          <label>
            Employer
            <input
              value={filters.employer}
              onChange={event => updateFilter('employer', event.target.value)}
              placeholder="Company name"
            />
          </label>
        </aside>

        <div className="jobs-results">
          <div className="jobs-results-heading">
            <div>
              <h2>{heading}</h2>
              <p>Browse opportunities matching your interests.</p>
            </div>
          </div>

          {loading ? (
            <p className="jobs-message" role="status">Loading {heading.toLowerCase()}...</p>
          ) : error ? (
            <p className="jobs-message" role="alert">{error}</p>
          ) : items.length === 0 ? (
            <p className="jobs-message" role="status">
              No active {heading.toLowerCase()} found right now. New roles are ingested automatically within a 14-day window.
            </p>
          ) : (
            <div className="jobs-list">
              {items.map(job => {
                const applyHref = safeEventUrl(job.apply_url);
                return (
                  <article key={job.id} className="job-card">
                    <div className="job-card-header">
                      <div>
                        <span className="job-employer">{job.employer}</span>
                        <h3>{job.title}</h3>
                      </div>
                      {job.remote_mode && <span className={`job-badge job-badge-${String(job.remote_mode).toLowerCase()}`}>{job.remote_mode}</span>}
                    </div>

                    <div className="job-meta">
                      <span>{job.location || 'Location unknown'}</span>
                      {job.compensation && <span> • {job.compensation}</span>}
                      {job.eligibility && <span> • {job.eligibility}</span>}
                    </div>

                    {(job.description || job.summary) && (
                      <p className="job-description">{job.description || job.summary}</p>
                    )}

                    {Array.isArray(job.skills) && job.skills.length > 0 && (
                      <div className="job-skills">
                        {job.skills.map(skill => (
                          <span key={skill} className="job-skill-tag">{skill}</span>
                        ))}
                      </div>
                    )}

                    <div className="job-card-actions">
                      <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
                        <button
                          type="button"
                          className="job-report-btn"
                          onClick={() => setSelectedJob(job)}
                        >
                          View details
                        </button>
                        {applyHref ? (
                          <a
                            className="job-apply-link"
                            href={applyHref}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Apply →
                          </a>
                        ) : null}
                      </div>
                      <button
                        type="button"
                        className="job-report-btn"
                        onClick={() => setReporting(job)}
                      >
                        Report an issue
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
          {!loading && total > pageSize && (
            <div className="jobs-pagination">
              <button
                type="button"
                className="jobs-page-btn"
                disabled={page <= 1}
                onClick={() => { setPage(p => Math.max(1, p - 1)); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
              >
                ← Previous
              </button>
              <span className="jobs-page-info">
                Page {page} of {Math.ceil(total / pageSize)} · {total} total
              </span>
              <button
                type="button"
                className="jobs-page-btn"
                disabled={page >= Math.ceil(total / pageSize)}
                onClick={() => { setPage(p => Math.min(Math.ceil(total / pageSize), p + 1)); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
              >
                Next →
              </button>
            </div>
          )}
        </div>
      
      {selectedJob && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="job-detail-title"
          onClick={() => setSelectedJob(null)}
          style={{
            position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.55)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            padding: '1rem', zIndex: 1000
          }}
        >
          <div
            onClick={e => e.stopPropagation()}
            style={{
              background: '#fff', color: '#0f172a', borderRadius: '12px',
              maxWidth: '640px', width: '100%', maxHeight: '85vh', overflowY: 'auto',
              padding: '1.5rem', boxShadow: '0 20px 50px rgba(0,0,0,0.25)'
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem' }}>
              <div>
                <span className="job-employer">{selectedJob.employer}</span>
                <h2 id="job-detail-title" style={{ margin: '0.25rem 0' }}>{selectedJob.title}</h2>
              </div>
              <button type="button" className="job-report-btn" onClick={() => setSelectedJob(null)}>
                Close ✕
              </button>
            </div>
            <div className="job-meta" style={{ margin: '0.75rem 0' }}>
              <span>{selectedJob.location || 'Location unknown'}</span>
              {selectedJob.remote_mode && <span> • {selectedJob.remote_mode}</span>}
              {selectedJob.compensation && <span> • {selectedJob.compensation}</span>}
              {selectedJob.eligibility && <span> • {selectedJob.eligibility}</span>}
            </div>
            {(selectedJob.description || selectedJob.summary) && (
              <p style={{ lineHeight: 1.6, whiteSpace: 'pre-line', margin: '1rem 0' }}>
                {selectedJob.description || selectedJob.summary}
              </p>
            )}
            {Array.isArray(selectedJob.skills) && selectedJob.skills.length > 0 && (
              <div className="job-skills" style={{ margin: '1rem 0' }}>
                {selectedJob.skills.map(skill => (
                  <span key={skill} className="job-skill-tag">{skill}</span>
                ))}
              </div>
            )}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '1.25rem' }}>
              {safeEventUrl(selectedJob.apply_url) ? (
                <a
                  className="job-apply-link"
                  href={safeEventUrl(selectedJob.apply_url)}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Apply on original site →
                </a>
              ) : <span />}
              <button
                type="button"
                className="job-report-btn"
                onClick={() => { setReporting(selectedJob); setSelectedJob(null); }}
              >
                Report an issue
              </button>
            </div>
          </div>
        </div>
      )}
</div>
    <ReportIssueModal open={!!reporting} onClose={closeReport} listingType="job" listingId={reporting?.id} listingName={reporting?.title} />
    </section>
  );
}
