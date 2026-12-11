import test from 'node:test';
import assert from 'node:assert/strict';
import { matchesSchemeSearch } from './schemeSearchMatcher.js';

const SAMPLE_PM_KISAN = {
  scheme_id: 'pm_kisan_001',
  name: 'PM-KISAN Samman Nidhi',
  short_name: 'PM-KISAN',
  short_description: 'Direct income support of ₹6,000 per year to landholding farmer families.',
  category: 'agriculture',
  authority: 'Ministry of Agriculture & Farmers Welfare',
  state: 'All India',
  keywords: ['farmer', 'income support', 'pmkisan'],
  goals: ['farming'],
  target_groups: ['farmers'],
};

const SAMPLE_PMJAY = {
  scheme_id: 'hlth_pmjay_001',
  name: 'Ayushman Bharat Pradhan Mantri Jan Arogya Yojana',
  short_name: 'AB-PMJAY',
  short_description: 'Health cover up to ₹5 lakh per family per year.',
  category: 'health',
  authority: 'National Health Authority',
  state: 'All India',
  keywords: ['pmjay', 'ayushman bharat', 'health cover'],
  goals: ['health'],
  target_groups: ['families'],
};

const SAMPLE_SSY = {
  scheme_id: 'girl_ssy_001',
  name: 'Sukanya Samriddhi Yojana',
  short_name: 'SSY',
  short_description: 'Small deposit savings scheme for girl child with 80C tax exemption.',
  category: 'women',
  authority: 'Ministry of Finance',
  state: 'All India',
  keywords: ['girl child', '80c', 'savings'],
  benefits: { tax_benefit: 'EEE exempt under Section 80C' },
};

const SAMPLE_MAHA_FARMER = {
  scheme_id: 'mh_shethkari_001',
  name: 'Namo Shetkari Mahasanman Nidhi',
  short_name: 'NSMNY',
  short_description: 'Additional financial assistance for farmers in Maharashtra.',
  category: 'agriculture',
  state: 'Maharashtra',
  keywords: ['agriculture'],
  target_groups: ['farmers'],
};

test('matches hyphenated and space-separated scheme names and acronyms', () => {
  assert.equal(matchesSchemeSearch(SAMPLE_PM_KISAN, 'pm kisan'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_PM_KISAN, 'pm-kisan'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_PM_KISAN, 'pm_kisan_001'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_PMJAY, 'pmjay'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_PMJAY, 'pm jay'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_SSY, 'ssy'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_SSY, '80c'), true);
});

test('matches multi-word queries across state, authority, category, and target groups', () => {
  assert.equal(matchesSchemeSearch(SAMPLE_MAHA_FARMER, 'maharashtra farmer'), true);
  assert.equal(matchesSchemeSearch(SAMPLE_PMJAY, 'health authority'), true);
});

test('supports localized object descriptions without false matches and rejects unmatched queries', () => {
  const objScheme = {
    scheme_id: 'pension_apy_001',
    name: { en: 'Atal Pension Yojana', hi: 'अटल पेंशन योजना' },
    short_description: { en: 'Guaranteed monthly pension for unorganized workers.' },
    short_name: 'APY',
  };
  assert.equal(matchesSchemeSearch(objScheme, 'apy'), true);
  assert.equal(matchesSchemeSearch(objScheme, 'guaranteed pension'), true);
  assert.equal(matchesSchemeSearch(objScheme, 'xyznotfound'), false);
  assert.equal(matchesSchemeSearch(SAMPLE_PM_KISAN, 'xyznotfound'), false);
});
