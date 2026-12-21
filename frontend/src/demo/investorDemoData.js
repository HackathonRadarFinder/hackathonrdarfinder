/**
 * @file investorDemoData.js
 * @description Clearly labelled demonstration-only investor records for UI
 * development and testing while backend investor endpoints are unavailable.
 *
 * IMPORTANT:
 * - Do NOT mix these demonstration records with real API responses.
 * - No real-world investment figures, co-investor relationships, or source
 *   URLs are fabricated here; undisclosed fields intentionally remain `null`
 *   or empty so `Unknown` fallback rendering can be verified.
 */

import { normalizeInvestorList } from '../utils/investorData.js';

export const DEMO_INVESTORS_NOTICE =
  'Demonstration placeholder records only. Not sourced from the backend API.';

const RAW_DEMO_INVESTORS = [
  {
    id: 'demo-firm-1',
    name: 'Example Venture Partners (Demo)',
    description: 'Fictional demonstration firm record for UI layout and filter testing.',
    investorType: 'firm',
    firm: 'Example Venture Partners (Demo)',
    fund: null,
    country: 'India',
    industries: ['AI & ML', 'Developer Tools'],
    investmentStages: ['Pre-Seed', 'Seed'],
    minCheckSize: null,
    maxCheckSize: null,
    portfolioStartups: [],
    coInvestors: [],
    sourceUrls: [],
  },
  {
    id: 'demo-fund-2',
    name: 'Sample Innovation Fund I (Demo)',
    description: 'Fictional demonstration fund record with undisclosed check size and co-investors.',
    investorType: 'fund',
    firm: 'Sample Capital Group (Demo)',
    fund: 'Sample Innovation Fund I (Demo)',
    country: 'United States',
    industries: ['Climate Tech'],
    investmentStages: ['Seed', 'Series A'],
    minCheckSize: null,
    maxCheckSize: null,
    portfolioStartups: [],
    coInvestors: [],
    sourceUrls: [],
  },
  {
    id: 'demo-individual-3',
    name: 'Demo Angel Profile (Undisclosed)',
    description: null,
    investorType: 'individual',
    firm: null,
    fund: null,
    country: null,
    industries: [],
    investmentStages: [],
    minCheckSize: null,
    maxCheckSize: null,
    portfolioStartups: [],
    coInvestors: [],
    sourceUrls: [],
  },
];

export const demoInvestors = normalizeInvestorList(RAW_DEMO_INVESTORS);
