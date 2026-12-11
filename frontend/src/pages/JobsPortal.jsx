import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BriefcaseBusiness } from 'lucide-react';
import './jobs-portal.css';

const EMPTY_FILTERS = {
  role: '',
  location: '',
  remoteMode: '',
  skills: '',
  postedWithinDays: '',
  employer: '',
};

const UNAVAILABLE_MESSAGE = 'Listings are not available yet. The current backend does not provide Jobs or Internships APIs.';

export default function JobsPortal({ type = 'jobs' }) {
  const isInternship = type === 'internships';
  const heading = isInternship ? 'Internships' : 'Jobs';
  const [searchParams] = useSearchParams();
  const query = searchParams.get('q') || '';
  const [filterState, setFilterState] = useState(() => ({
    query,
    values: { ...EMPTY_FILTERS, role: query },
  }));
  const filters = filterState.query === query
    ? filterState.values
    : { ...filterState.values, role: query };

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
          <strong>Unavailable</strong>
          <span>{heading} listings</span>
        </div>
        <div>
          <strong>{filters.role || 'All roles'}</strong>
          <span>Current keyword</span>
        </div>
        <div>
          <strong>Unsupported</strong>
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
          <p className="jobs-message" role="status">{UNAVAILABLE_MESSAGE}</p>
        </div>
      </div>
    </section>
  );
}
