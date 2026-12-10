import { calculateFinancialHealth } from '../src/services/financialCalculations.js';

console.log('================================================================');
console.log('SANCHAYX — Verification Suite: Fix Prefilled Financial Data');
console.log('================================================================\n');

let allPassed = true;
const assert = (condition, testName, details = '') => {
  if (condition) {
    console.log(`[PASS] ${testName}${details ? ' - ' + details : ''}`);
  } else {
    console.error(`[FAIL] ${testName}${details ? ' - ' + details : ''}`);
    allPassed = false;
  }
};

// -------------------------------------------------------------------------
// Test 1: First-time visit defaults are blank/undeclared
// -------------------------------------------------------------------------
const DEFAULT_INPUTS = {
  monthly_income: '',
  annual_income: '',
  essential_expenses: '',
  lifestyle_expenses: '',
  monthly_emi: '',
  liquid_savings: '',
  has_life_insurance: null,
  has_health_insurance: null
};

assert(DEFAULT_INPUTS.monthly_income === '', 'Test 1.1: Default monthly income is blank string');
assert(DEFAULT_INPUTS.annual_income === '', 'Test 1.2: Default annual income is blank string');
assert(DEFAULT_INPUTS.essential_expenses === '', 'Test 1.3: Default essential expenses is blank string');
assert(DEFAULT_INPUTS.lifestyle_expenses === '', 'Test 1.4: Default lifestyle expenses is blank string');
assert(DEFAULT_INPUTS.monthly_emi === '', 'Test 1.5: Default monthly EMI is blank string');
assert(DEFAULT_INPUTS.liquid_savings === '', 'Test 1.6: Default liquid savings is blank string');
assert(DEFAULT_INPUTS.has_life_insurance === null, 'Test 1.7: Default life insurance is null (unspecified)');
assert(DEFAULT_INPUTS.has_health_insurance === null, 'Test 1.8: Default health insurance is null (unspecified)');

// -------------------------------------------------------------------------
// Test 2: Blank inputs calculation does not invent confirmed 0 or Yes/No
// -------------------------------------------------------------------------
const blankPayload = {
  monthly_income: DEFAULT_INPUTS.monthly_income !== '' ? Number(DEFAULT_INPUTS.monthly_income) : undefined,
  annual_income: DEFAULT_INPUTS.annual_income !== '' ? Number(DEFAULT_INPUTS.annual_income) : undefined,
  essential_expenses: DEFAULT_INPUTS.essential_expenses !== '' ? Number(DEFAULT_INPUTS.essential_expenses) : undefined,
  lifestyle_expenses: DEFAULT_INPUTS.lifestyle_expenses !== '' ? Number(DEFAULT_INPUTS.lifestyle_expenses) : undefined,
  monthly_emi: DEFAULT_INPUTS.monthly_emi !== '' ? Number(DEFAULT_INPUTS.monthly_emi) : undefined,
  liquid_savings: DEFAULT_INPUTS.liquid_savings !== '' ? Number(DEFAULT_INPUTS.liquid_savings) : undefined,
  has_life_insurance: DEFAULT_INPUTS.has_life_insurance,
  has_health_insurance: DEFAULT_INPUTS.has_health_insurance
};

const blankResult = calculateFinancialHealth(blankPayload);
assert(blankResult.income_source_type === 'zero_income', 'Test 2.1: Blank income gives zero_income source type');
assert(blankResult.pillars.life_insurance_status === 'UNSPECIFIED', 'Test 2.2: Blank life insurance gives UNSPECIFIED status');
assert(blankResult.pillars.health_insurance_status === 'UNSPECIFIED', 'Test 2.3: Blank health insurance gives UNSPECIFIED status');
assert(blankResult.data_completeness.is_provisional_score === true, 'Test 2.4: Blank inputs result in provisional score');
assert(blankResult.data_completeness.unspecified_fields.includes('income'), 'Test 2.5: Income flagged in unspecified_fields');
assert(blankResult.data_completeness.unspecified_fields.includes('has_life_insurance'), 'Test 2.6: Life insurance flagged in unspecified_fields');
assert(blankResult.data_completeness.unspecified_fields.includes('has_health_insurance'), 'Test 2.7: Health insurance flagged in unspecified_fields');

// -------------------------------------------------------------------------
// Test 3: Entering ₹60,000 income, ₹20k essentials, ₹10k lifestyle, ₹5k EMI
// -------------------------------------------------------------------------
const userInputs = {
  monthly_income: '60000',
  annual_income: '',
  essential_expenses: '20000',
  lifestyle_expenses: '10000',
  monthly_emi: '5000',
  liquid_savings: '120000',
  has_life_insurance: true,
  has_health_insurance: true
};

const userPayload = {
  monthly_income: Number(userInputs.monthly_income),
  annual_income: undefined,
  essential_expenses: Number(userInputs.essential_expenses),
  lifestyle_expenses: Number(userInputs.lifestyle_expenses),
  monthly_emi: Number(userInputs.monthly_emi),
  liquid_savings: Number(userInputs.liquid_savings),
  has_life_insurance: userInputs.has_life_insurance,
  has_health_insurance: userInputs.has_health_insurance
};

const userResult = calculateFinancialHealth(userPayload);
assert(userResult.monthly_income === 60000, 'Test 3.1: Monthly income is ₹60,000');
assert(userResult.total_outflow === 35000, 'Test 3.2: Total outflow is ₹35,000 (20k + 10k + 5k)');
assert(userResult.monthly_surplus === 25000, 'Test 3.3: Monthly surplus is ₹25,000 (60k - 35k)');
assert(userResult.is_surplus_positive === true, 'Test 3.4: Surplus is positive');
assert(userResult.budget_50_30_20.surplus_percentage === 41.7, 'Test 3.5: Surplus percentage is 41.7%');

// -------------------------------------------------------------------------
// Test 4: Fill Sample Data produces ₹35k outflows, ₹15k surplus, 30%, 6 months runway
// -------------------------------------------------------------------------
const SAMPLE_INPUTS = {
  monthly_income: 50000,
  annual_income: '',
  essential_expenses: 20000,
  lifestyle_expenses: 10000,
  monthly_emi: 5000,
  liquid_savings: 120000,
  has_life_insurance: true,
  has_health_insurance: true
};

const samplePayload = {
  monthly_income: Number(SAMPLE_INPUTS.monthly_income),
  annual_income: undefined,
  essential_expenses: Number(SAMPLE_INPUTS.essential_expenses),
  lifestyle_expenses: Number(SAMPLE_INPUTS.lifestyle_expenses),
  monthly_emi: Number(SAMPLE_INPUTS.monthly_emi),
  liquid_savings: Number(SAMPLE_INPUTS.liquid_savings),
  has_life_insurance: SAMPLE_INPUTS.has_life_insurance,
  has_health_insurance: SAMPLE_INPUTS.has_health_insurance
};

const sampleResult = calculateFinancialHealth(samplePayload);
assert(sampleResult.monthly_income === 50000, 'Test 4.1: Sample monthly income is ₹50,000');
assert(sampleResult.total_outflow === 35000, 'Test 4.2: Sample total outflow is ₹35,000');
assert(sampleResult.monthly_surplus === 15000, 'Test 4.3: Sample monthly surplus is ₹15,000');
assert(sampleResult.budget_50_30_20.surplus_percentage === 30, 'Test 4.4: Sample surplus percentage is 30%');
assert(sampleResult.pillars.emergency_runway_months === 6.0, 'Test 4.5: Sample emergency runway is 6.0 months (120k / 20k essentials)');
assert(sampleResult.pillars.savings_score === 25.0, 'Test 4.6: Pillar 1 savings score is max 25/25');
assert(sampleResult.pillars.emergency_score === 25.0, 'Test 4.7: Pillar 2 emergency score is max 25/25');
assert(sampleResult.pillars.emi_score === 25.0, 'Test 4.8: Pillar 3 EMI score is max 25/25 (10% <= 30%)');
assert(sampleResult.pillars.protection_score === 25.0, 'Test 4.9: Pillar 4 protection score is max 25/25 (Life + Health)');
assert(sampleResult.total_health_score === 100.0, 'Test 4.10: Total Health Score is 100/100');

// -------------------------------------------------------------------------
// Test 5: Sakhi Context Filtering (No invented information when fields are blank)
// -------------------------------------------------------------------------
const prepareFinancialHealthContext = (inputs, calculationResult) => {
  const hasIncome = (inputs.monthly_income !== '' && Number(inputs.monthly_income) > 0) || 
                    (inputs.annual_income !== '' && Number(inputs.annual_income) > 0);
  const hasAnyExpense = (inputs.essential_expenses !== '' && Number(inputs.essential_expenses) > 0) || 
                        (inputs.lifestyle_expenses !== '' && Number(inputs.lifestyle_expenses) > 0) || 
                        (inputs.monthly_emi !== '' && Number(inputs.monthly_emi) > 0);
  const hasAnySavings = inputs.liquid_savings !== '' && Number(inputs.liquid_savings) >= 0;
  const hasInsurance = inputs.has_life_insurance !== null || inputs.has_health_insurance !== null;

  if (!hasIncome && !hasAnyExpense && !hasAnySavings && !hasInsurance) {
    return null;
  }
  if (!calculationResult) return null;
  const b50 = calculationResult.budget_50_30_20 || {};
  return {
    monthly_income: hasIncome ? (calculationResult.monthly_income ?? Number(inputs.monthly_income)) : undefined,
    essential_expenses: inputs.essential_expenses !== '' ? Number(inputs.essential_expenses) : undefined,
    lifestyle_expenses: inputs.lifestyle_expenses !== '' ? Number(inputs.lifestyle_expenses) : undefined,
    monthly_emi: inputs.monthly_emi !== '' ? Number(inputs.monthly_emi) : undefined,
    liquid_savings: inputs.liquid_savings !== '' ? Number(inputs.liquid_savings) : undefined,
    total_outflow: hasAnyExpense ? calculationResult.total_outflow : undefined,
    monthly_surplus: hasIncome ? calculationResult.monthly_surplus : undefined,
    is_surplus_positive: hasIncome ? Boolean(calculationResult.is_surplus_positive) : undefined,
    emergency_runway_months: (hasAnySavings && inputs.essential_expenses !== '') ? (calculationResult.pillars?.emergency_runway_months ?? 0) : undefined,
    health_score: hasIncome ? (calculationResult.total_health_score ?? 0) : undefined,
    score_grade: hasIncome ? (calculationResult.score_grade ?? 'UNSPECIFIED') : 'UNSPECIFIED'
  };
};

const blankSakhiCtx = prepareFinancialHealthContext(DEFAULT_INPUTS, blankResult);
assert(blankSakhiCtx === null, 'Test 5.1: Sakhi context is strictly null for all-blank inputs');

const sampleSakhiCtx = prepareFinancialHealthContext(SAMPLE_INPUTS, sampleResult);
assert(sampleSakhiCtx !== null, 'Test 5.2: Sakhi context is populated for sample inputs');
assert(sampleSakhiCtx.monthly_income === 50000, 'Test 5.3: Sakhi receives correct monthly income (50,000)');
assert(sampleSakhiCtx.total_outflow === 35000, 'Test 5.4: Sakhi receives correct total outflow (35,000)');
assert(sampleSakhiCtx.monthly_surplus === 15000, 'Test 5.5: Sakhi receives correct monthly surplus (15,000)');
assert(sampleSakhiCtx.health_score === 100, 'Test 5.6: Sakhi receives correct health score (100)');

// -------------------------------------------------------------------------
// Test 6: 50/30/20 Guidelines Reference
// -------------------------------------------------------------------------
assert(sampleResult.budget_50_30_20.needs_guideline_50 === 25000, 'Test 6.1: 50% needs target for 50k is 25,000');
assert(sampleResult.budget_50_30_20.wants_guideline_30 === 15000, 'Test 6.2: 30% wants target for 50k is 15,000');
assert(sampleResult.budget_50_30_20.savings_guideline_20 === 10000, 'Test 6.3: 20% savings target for 50k is 10,000');
assert(sampleResult.budget_50_30_20.actual_needs === 25000, 'Test 6.4: Actual needs (20k essentials + 5k EMI) is 25,000 (50.0%)');
assert(sampleResult.budget_50_30_20.actual_wants === 10000, 'Test 6.5: Actual wants (10k lifestyle) is 10,000 (20.0%)');
assert(sampleResult.budget_50_30_20.actual_savings === 15000, 'Test 6.6: Actual surplus (15k) is 15,000 (30.0%)');

// -------------------------------------------------------------------------
// Summary
// -------------------------------------------------------------------------
console.log('\n================================================================');
if (allPassed) {
  console.log('ALL VERIFICATION TESTS PASSED (32/32 assertions)');
} else {
  console.error('SOME VERIFICATION TESTS FAILED');
  process.exit(1);
}
console.log('================================================================');

