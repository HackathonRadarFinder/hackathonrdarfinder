
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Bookmark, BriefcaseBusiness, ExternalLink, MapPin, RefreshCw } from 'lucide-react';
import { api, safeEventUrl } from '../services/apiClient';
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

function getListingKey(item) {
  return String(item.id ?? item.url ?? item.apply_url ?? `${item.title}-${item.employer}`);
}

function getPostedDate(item) {
  const value = item.posted_at ?? item.published_at ?? item.created_at;
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function isFresh(item) {
  const date = getPostedDate(item);
  if (!date) return false;
  const age = Date.now() - date.getTime();
  return age >= 0 && age <= 14 * 24 * 60 * 60 * 1000;
}

function formatDate(value) {
  if (!value) return 'Not provided';

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? 'Not provided'
    : date.toLocaleDateString();
}

function formatDateTime(value) {
  if (!value) return 'Not provided';

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? 'Not provided'
    : date.toLocaleString();
}
export default function JobsPortal({ type = 'jobs' }) {
  const isInternship = type === 'internships';
  const heading = isInternship ? 'Internships' : 'Jobs';
  const [listings, setListings] = useState([]);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [bookmarks, setBookmarks] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('jobs-portal-bookmarks') || '[]');
    } catch {
      return [];
    }
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [reloadKey, setReloadKey] = useState(0);
  const loadListings = useCallback(async (signal) => {
    setLoading(true);
    setError('');

    try {
      const method = isInternship ? api.internships : api.jobs;

      const result = await method({
        page,
        pageSize: 12,
        role: filters.role,
        location: filters.location,
        remoteMode: filters.remoteMode,
        skills: filters.skills
          .split(',')
          .map(value => value.trim())
          .filter(Boolean),
        experience: filters.experience,
        postedWithinDays: filters.postedWithinDays,
        employer: filters.employer,
      }, signal);

      if (!signal.aborted) {
        setListings(result.data);
        setTotal(result.total);
      }
    } catch (err) {
      if (!signal.aborted) {
        setListings([]);
        setTotal(0);
        setError(err.message || 'Unable to load listings.');
      }
    } finally {
      if (!signal.aborted) {
        setLoading(false);
      }
    }
  }, [isInternship, page, filters]);

  useEffect(() => {
    const controller = new AbortController();

    // Start after the effect completes to avoid a synchronous state update.
    Promise.resolve().then(() => {
      if (!controller.signal.aborted) {
        loadListings(controller.signal);
      }
    });

    return () => controller.abort();
  }, [loadListings, reloadKey]);
  useEffect(() => {
    localStorage.setItem('jobs-portal-bookmarks', JSON.stringify(bookmarks));
  }, [bookmarks]);

  const savedCount = useMemo(
    () => listings.filter(item => bookmarks.includes(getListingKey(item))).length,
    [listings, bookmarks],
  );

  function updateFilter(name, value) {
    setPage(1);
    setFilters(current => ({ ...current, [name]: value }));
  }

  function toggleBookmark(item) {
    const key = getListingKey(item);
    setBookmarks(current =>
      current.includes(key)
        ? current.filter(value => value !== key)
        : [...current, key],
    );
  }

  function clearFilters() {
    setFilters(EMPTY_FILTERS);
    setPage(1);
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
          <strong>{loading ? '—' : total}</strong>
          <span>{heading} found</span>
        </div>
        <div>
          <strong>{savedCount}</strong>
          <span>Saved on this page</span>
        </div>
        <div>
          <strong>14 days</strong>
          <span>Freshness window</span>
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
            <button
              type="button"
              className="jobs-refresh"
              onClick={() => setReloadKey(value => value + 1)}
              disabled={loading}
            >
              <RefreshCw size={16} /> Refresh
            </button>
          </div>

          {loading && <p className="jobs-message">Loading {heading.toLowerCase()}...</p>}

          {!loading && error && (
            <div className="jobs-message jobs-error" role="alert">
              <h3>Listings are currently unavailable</h3>
              <p>{error}</p>
              <p>The jobs and internships API must be available before live listings can appear.</p>
              <button type="button" onClick={() => {
                const controller = new AbortController();
                loadListings(controller.signal);
              }}>Try again</button>
            </div>
          )}

          {!loading && !error && listings.length === 0 && (
            <div className="jobs-message">
              <BriefcaseBusiness size={32} />
              <h3>No {heading.toLowerCase()} found</h3>
              <p>Try changing your filters or check again later.</p>
            </div>
          )}

          {!loading && !error && listings.map(item => {
            const key = getListingKey(item);
            const applyUrl = safeEventUrl(item.apply_url ?? item.url);
            const postedAt = item.posted_at ?? item.published_at ?? item.created_at;
            const updatedAt = item.last_updated ?? item.updated_at ?? item.source_refreshed_at;
            const employer = item.employer ?? item.company ?? item.organization ?? 'Employer not disclosed';
            const skills = Array.isArray(item.skills) ? item.skills : [];

            return (
              <article className="jobs-card" key={key}>
                <div className="jobs-card-top">
                  <div>
                    <h3>{item.title ?? item.role ?? 'Role not specified'}</h3>
                    <p className="jobs-employer">{employer}</p>
                  </div>
                  <button
                    type="button"
                    className={`jobs-bookmark ${bookmarks.includes(key) ? 'active' : ''}`}
                    aria-label={bookmarks.includes(key) ? 'Remove bookmark' : 'Bookmark listing'}
                    aria-pressed={bookmarks.includes(key)}
                    onClick={() => toggleBookmark(item)}
                  >
                    <Bookmark size={19} />
                  </button>
                </div>

                <div className="jobs-meta">
                  <span><MapPin size={15} /> {item.location || 'Location not disclosed'}</span>
                  <span>{item.remote_mode ?? item.mode ?? 'Work mode not disclosed'}</span>
                  <span>{item.employment_type ?? (isInternship ? 'Internship' : 'Job')}</span>
                </div>

                <p className="jobs-compensation">
                  Compensation: <strong>{item.compensation ?? item.salary ?? 'Unknown'}</strong>
                </p>

                {item.description && <p className="jobs-description">{item.description}</p>}

                {skills.length > 0 && (
                  <div className="jobs-skills">
                    {skills.map(skill => <span key={skill}>{skill}</span>)}
                  </div>
                )}

                <div className="jobs-provenance">
                  <span>Source: {item.source ?? 'Unknown'}</span>
                  <span>Posted: {formatDate(postedAt)}</span>
                  <span>Last updated: {formatDateTime(updatedAt)}</span>
                  {postedAt && (
                    <strong className="jobs-fresh">
                       {isFresh(item) ? 'New · Within 14 days' : 'Older than 14 days'}
                    </strong>
                  )}

                  {!postedAt && (
                    <span>Posting date unavailable</span>
                  )}
                </div>

                <div className="jobs-card-footer">
                  <span>
                    You will be redirected to the employer's website to complete your
                    application. Applications are not submitted through this portal.
                  </span>
                  {applyUrl ? (
                    <a href={applyUrl} target="_blank" rel="noopener noreferrer">
                      Apply externally <ExternalLink size={15} />
                    </a>
                  ) : (
                    <span className="jobs-no-link">Application link unavailable</span>
                  )}
                </div>
              </article>
            );
          })}

          {!loading && !error && total > 12 && (
            <div className="jobs-pagination">
              <button type="button" disabled={page <= 1} onClick={() => setPage(value => value - 1)}>
                Previous
              </button>
              <span>Page {page} of {Math.ceil(total / 12)}</span>
              <button
                type="button"
                disabled={page >= Math.ceil(total / 12)}
                onClick={() => setPage(value => value + 1)}
              >
                Next
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
