import {
  calculateRequiredMonthlyContribution,
  calculateGoalFutureValue,
  calculateGoalFeasibility,
  simulateGoalScenarios,
  GOAL_FEASIBILITY_STATUS,
  ILLUSTRATIVE_RATES
} from 'file:///C:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/services/goalCalculations.js';

let passedTests = 0;
let totalTests = 0;

function assert(condition, message) {
  totalTests++;
  if (!condition) {
    console.error(`❌ FAILED: ${message}`);
    process.exit(1);
  } else {
    console.log(`✅ PASSED: ${message}`);
    passedTests++;
  }
}

function assertClose(actual, expected, tolerance = 0.5, message) {
  totalTests++;
  const diff = Math.abs(actual - expected);
  if (diff > tolerance) {
    console.error(`❌ FAILED: ${message} (Actual: ${actual}, Expected: ${expected}, Diff: ${diff})`);
    process.exit(1);
  } else {
    console.log(`✅ PASSED: ${message} (Value: ${actual})`);
    passedTests++;
  }
}

console.log('================================================================');
console.log('SANCHAYX — GOAL CALCULATION & FEASIBILITY ENGINE REFINEMENT SUITE');
console.log('================================================================\n');

// -----------------------------------------------------------------------------
// Test 1: Future Value Calculation vs Existing Simulator Convention
// -----------------------------------------------------------------------------
console.log('--- Test 1: Future Value Calculation vs Simulator Convention ---');
const fv1 = calculateGoalFutureValue(50000, 5000, 10, 7);
assertClose(fv1, 965907.11, 0.5, 'Projected FV matches IllustrativeSimulator ordinary annuity formula at 7%');

const fv2 = calculateGoalFutureValue(50000, 5000, 10, 10);
assertClose(fv2, 1159576.97, 0.5, 'Projected FV matches IllustrativeSimulator ordinary annuity formula at 10%');

// -----------------------------------------------------------------------------
// Test 2: Zero-Interest Calculations
// -----------------------------------------------------------------------------
console.log('\n--- Test 2: Zero-Interest Calculations ---');
const reqZeroRate = calculateRequiredMonthlyContribution(120000, 1, 0, 0);
assert(reqZeroRate === 10000, `Zero-rate required monthly contribution should be 10,000 (got ${reqZeroRate})`);

const reqZeroRateWithP = calculateRequiredMonthlyContribution(120000, 1, 0, 24000);
assert(reqZeroRateWithP === 8000, `Zero-rate with initial principal should be 8,000 (got ${reqZeroRateWithP})`);

const fvZero = calculateGoalFutureValue(20000, 5000, 2, 0);
assert(fvZero === 140000, `Zero-rate FV should equal pure deposit sum (140,000, got ${fvZero})`);

// -----------------------------------------------------------------------------
// Test 3: Positive-Interest Reverse Calculation
// -----------------------------------------------------------------------------
console.log('\n--- Test 3: Positive-Interest Reverse Calculation ---');
const reqPositiveRate = calculateRequiredMonthlyContribution(1000000, 10, 10, 50000);
assertClose(reqPositiveRate, 4220.99, 0.5, 'Required monthly contribution for 10L target in 10y at 10%');

const roundTripFV = calculateGoalFutureValue(50000, reqPositiveRate, 10, 10);
assertClose(roundTripFV, 1000000, 5.0, 'Round-trip FV calculated from required contribution equals original 10L target');

// -----------------------------------------------------------------------------
// Test 4: Already-Funded Goals
// -----------------------------------------------------------------------------
console.log('\n--- Test 4: Already-Funded Goals ---');
const reqFunded = calculateRequiredMonthlyContribution(500000, 5, 8, 600000);
assert(reqFunded === 0, `Already-funded goal requires 0 monthly contribution (got ${reqFunded})`);

const feasFunded = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  initialAmount: 600000,
  monthlyContribution: 0,
  monthlySurplus: 15000
});
assert(feasFunded.feasibilityStatus === GOAL_FEASIBILITY_STATUS.TARGET_ALREADY_FUNDED, 'Feasibility status is TARGET_ALREADY_FUNDED');
assert(feasFunded.isAchievableWithContribution === true, 'Already-funded isAchievableWithContribution is true');
assert(feasFunded.monthlyShortfall === 0, 'Already-funded monthlyShortfall is 0');

const reqCompoundFunded = calculateRequiredMonthlyContribution(100000, 10, 10, 40000);
assert(reqCompoundFunded === 0, `Compounding alone meets target, required contribution is 0 (got ${reqCompoundFunded})`);

// -----------------------------------------------------------------------------
// Test 5: Affordable and Achievable Goals
// -----------------------------------------------------------------------------
console.log('\n--- Test 5: Affordable and Achievable Goals ---');
const feasAchievable = calculateGoalFeasibility({
  targetAmount: 1000000,
  years: 10,
  annualRate: 10,
  initialAmount: 0,
  monthlyContribution: 5000,
  monthlySurplus: 15000
});
assert(feasAchievable.isAchievableWithContribution === true, 'Goal is achievable with 5,000/mo contribution');
assert(feasAchievable.isWithinAvailableSurplus === true, 'Contribution 5,000 is within 15,000 available surplus');
assert(feasAchievable.feasibilityStatus === GOAL_FEASIBILITY_STATUS.ACHIEVABLE, 'Status is ACHIEVABLE');
assert(feasAchievable.monthlyShortfall === 0, 'Monthly shortfall is 0');
assert(feasAchievable.surplusRemainingAfterContribution === 10000, 'Surplus remaining is 10,000');

// -----------------------------------------------------------------------------
// Test 6: Affordable but Insufficient Contributions
// -----------------------------------------------------------------------------
console.log('\n--- Test 6: Affordable but Insufficient Contributions ---');
const feasInsufficient = calculateGoalFeasibility({
  targetAmount: 1000000,
  years: 10,
  annualRate: 10,
  initialAmount: 0,
  monthlyContribution: 2000,
  monthlySurplus: 15000
});
assert(feasInsufficient.isWithinAvailableSurplus === true, 'Proposed contribution 2,000 is within 15,000 available surplus');
assert(feasInsufficient.isAchievableWithContribution === false, 'isAchievableWithContribution is FALSE (does not reach 10L)');
assert(feasInsufficient.feasibilityStatus === GOAL_FEASIBILITY_STATUS.SURPLUS_SHORTFALL, 'feasibilityStatus is SURPLUS_SHORTFALL');
assert(feasInsufficient.subStatus === 'CONTRIBUTION_INSUFFICIENT', 'subStatus explicitly identifies CONTRIBUTION_INSUFFICIENT');
assert(feasInsufficient.monthlyShortfall > 0, `monthlyShortfall is positive (~₹${feasInsufficient.monthlyShortfall}/mo)`);
assert(feasInsufficient.projectedFutureValue < 1000000, 'Projected FV is below target amount');

// -----------------------------------------------------------------------------
// Test 7: Surplus Shortfall
// -----------------------------------------------------------------------------
console.log('\n--- Test 7: Surplus Shortfall ---');
const feasSurplusShortfall = calculateGoalFeasibility({
  targetAmount: 5000000,
  years: 5,
  annualRate: 7,
  initialAmount: 0,
  monthlyContribution: 15000,
  monthlySurplus: 15000
});
assert(feasSurplusShortfall.feasibilityStatus === GOAL_FEASIBILITY_STATUS.SURPLUS_SHORTFALL, 'Status is SURPLUS_SHORTFALL');
assert(feasSurplusShortfall.isAchievableWithContribution === false, 'Cannot achieve 50L in 5y with 15k/mo');
assert(feasSurplusShortfall.requiredMonthlyContribution > feasSurplusShortfall.monthlySurplus, 'Required contribution exceeds total surplus');

const feasExceeds = calculateGoalFeasibility({
  targetAmount: 1000000,
  years: 10,
  annualRate: 10,
  initialAmount: 0,
  monthlyContribution: 20000,
  monthlySurplus: 15000
});
assert(feasExceeds.isWithinAvailableSurplus === false, 'isWithinAvailableSurplus is FALSE when contribution > surplus');
assert(feasExceeds.feasibilityStatus === GOAL_FEASIBILITY_STATUS.SURPLUS_SHORTFALL, 'Status is SURPLUS_SHORTFALL');

// -----------------------------------------------------------------------------
// Test 8: Zero and Negative Surplus
// -----------------------------------------------------------------------------
console.log('\n--- Test 8: Zero and Negative Surplus ---');
const feasZeroSurplus = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  annualRate: 7,
  monthlyContribution: 5000,
  monthlySurplus: 0
});
assert(feasZeroSurplus.isWithinAvailableSurplus === false, 'Zero surplus cannot support positive contribution');
assert(feasZeroSurplus.feasibilityStatus === GOAL_FEASIBILITY_STATUS.SURPLUS_SHORTFALL, 'Zero surplus returns SURPLUS_SHORTFALL');

const feasNegativeSurplus = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  annualRate: 7,
  monthlyContribution: 5000,
  monthlySurplus: -8000
});
assert(feasNegativeSurplus.isWithinAvailableSurplus === false, 'Negative surplus cannot support contribution');
assert(feasNegativeSurplus.feasibilityStatus === GOAL_FEASIBILITY_STATUS.SURPLUS_SHORTFALL, 'Negative surplus returns SURPLUS_SHORTFALL');
assert(feasNegativeSurplus.subStatus === 'ZERO_OR_NEGATIVE_SURPLUS', 'subStatus flags ZERO_OR_NEGATIVE_SURPLUS');

// -----------------------------------------------------------------------------
// Test 9: Zero-Year Goal Semantics (REFINED per Phase 3A.1)
// -----------------------------------------------------------------------------
console.log('\n--- Test 9: Zero-Year Goal Semantics ---');
// Case 9a: Zero-year goal with initial amount meeting target -> TARGET_ALREADY_FUNDED
const zeroYearFunded = calculateGoalFeasibility({
  targetAmount: 200000,
  years: 0,
  initialAmount: 250000,
  monthlyContribution: 0,
  monthlySurplus: 10000
});
assert(zeroYearFunded.feasibilityStatus === GOAL_FEASIBILITY_STATUS.TARGET_ALREADY_FUNDED, 'Zero-year funded goal returns TARGET_ALREADY_FUNDED');
assert(zeroYearFunded.isAchievableWithContribution === true, 'Zero-year funded goal is achievable');
assert(zeroYearFunded.immediateShortfall === 0, 'Zero-year funded goal has 0 immediateShortfall');
assert(zeroYearFunded.requiredMonthlyContribution === 0, 'Zero-year funded goal has 0 requiredMonthlyContribution');
assert(zeroYearFunded.monthlyShortfall === 0, 'Zero-year funded goal has 0 monthlyShortfall');

// Case 9b: Zero-year goal with initial amount below target -> IMMEDIATE_FUNDING_REQUIRED
const zeroYearUnderfunded = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 0,
  initialAmount: 150000,
  monthlyContribution: 5000,
  monthlySurplus: 15000
});
assert(zeroYearUnderfunded.feasibilityStatus === GOAL_FEASIBILITY_STATUS.IMMEDIATE_FUNDING_REQUIRED, 'Zero-year underfunded goal returns IMMEDIATE_FUNDING_REQUIRED');
assert(zeroYearUnderfunded.subStatus === 'IMMEDIATE_FUNDING_REQUIRED', 'subStatus is IMMEDIATE_FUNDING_REQUIRED');
assert(zeroYearUnderfunded.immediateShortfall === 350000, `immediateShortfall equals 350,000 (got ${zeroYearUnderfunded.immediateShortfall})`);
assert(zeroYearUnderfunded.lumpSumShortfall === 350000, `lumpSumShortfall equals 350,000 (got ${zeroYearUnderfunded.lumpSumShortfall})`);
assert(zeroYearUnderfunded.requiredMonthlyContribution === 0, 'requiredMonthlyContribution is 0 (not represented as monthly contribution)');
assert(zeroYearUnderfunded.monthlyShortfall === 0, 'monthlyShortfall is 0 (not represented as monthly shortfall)');
assert(zeroYearUnderfunded.isAchievableWithContribution === false, 'isAchievableWithContribution is FALSE (no monthly periods to fund gap)');
assert(zeroYearUnderfunded.projectedFutureValue === 150000, 'projectedFutureValue equals initial amount');

// calculateRequiredMonthlyContribution zero-year behavior
assert(calculateRequiredMonthlyContribution(100000, 0, 7, 0) === 0, '0 years requires 0 monthly contribution periods');
assert(calculateRequiredMonthlyContribution(100000, 0, 7, 100000) === 0, '0 years with funded target requires 0');

// -----------------------------------------------------------------------------
// Test 10: Explicitly Supplied Non-Finite Input Validation (REFINED per Phase 3A.1)
// -----------------------------------------------------------------------------
console.log('\n--- Test 10: Explicitly Supplied Non-Finite Input Validation ---');

// 10a: Omitted initialAmount defaults to zero and succeeds
const omittedInitial = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5
  // initialAmount omitted
});
assert(omittedInitial.feasibilityStatus !== GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Omitted initialAmount defaults to 0 and succeeds');
assert(omittedInitial.initialAmount === 0, 'initialAmount defaults to 0');

// 10b: Explicitly supplied NaN for initialAmount -> INVALID_INPUT
const nanInitial = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  initialAmount: NaN
});
assert(nanInitial.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied NaN initialAmount returns INVALID_INPUT');

// 10c: Explicitly supplied Infinity for initialAmount -> INVALID_INPUT
const infInitial = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  initialAmount: Infinity
});
assert(infInitial.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied Infinity initialAmount returns INVALID_INPUT');

// 10d: Explicitly supplied -Infinity for initialAmount -> INVALID_INPUT
const negInfInitial = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  initialAmount: -Infinity
});
assert(negInfInitial.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied -Infinity initialAmount returns INVALID_INPUT');

// 10e: Explicitly supplied NaN for targetAmount -> INVALID_INPUT
const nanTarget = calculateGoalFeasibility({
  targetAmount: NaN,
  years: 5
});
assert(nanTarget.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied NaN targetAmount returns INVALID_INPUT');

// 10f: Explicitly supplied Infinity for targetAmount -> INVALID_INPUT
const infTarget = calculateGoalFeasibility({
  targetAmount: Infinity,
  years: 5
});
assert(infTarget.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied Infinity targetAmount returns INVALID_INPUT');

// 10g: Explicitly supplied NaN for monthlyContribution -> INVALID_INPUT
const nanContrib = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  monthlyContribution: NaN
});
assert(nanContrib.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied NaN monthlyContribution returns INVALID_INPUT');

// 10h: Explicitly supplied Infinity for monthlySurplus -> INVALID_INPUT
const infSurplus = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  monthlySurplus: Infinity
});
assert(infSurplus.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied Infinity monthlySurplus returns INVALID_INPUT');

// 10i: Explicitly supplied NaN for annualRate -> INVALID_INPUT
const nanRate = calculateGoalFeasibility({
  targetAmount: 500000,
  years: 5,
  annualRate: NaN
});
assert(nanRate.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Explicitly supplied NaN annualRate returns INVALID_INPUT');

// 10j: Negative targetAmount -> INVALID_INPUT
const negTarget = calculateGoalFeasibility({ targetAmount: -50000, years: 5 });
assert(negTarget.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Negative target returns INVALID_INPUT');

// 10k: Negative years -> INVALID_INPUT
const negYears = calculateGoalFeasibility({ targetAmount: 500000, years: -2 });
assert(negYears.feasibilityStatus === GOAL_FEASIBILITY_STATUS.INVALID_INPUT, 'Negative years returns INVALID_INPUT');

// calculateGoalFutureValue non-finite checks
assert(calculateGoalFutureValue(NaN, 5000, 5, 7) === 0, 'calculateGoalFutureValue with NaN returns 0');
assert(calculateGoalFutureValue(50000, Infinity, 5, 7) === 0, 'calculateGoalFutureValue with Infinity returns 0');
assert(calculateGoalFutureValue(50000, 5000, 0, 7) === 50000, '0 years FV equals initial amount');

// calculateRequiredMonthlyContribution non-finite checks
assert(calculateRequiredMonthlyContribution(NaN, 5, 7) === 0, 'calculateRequiredMonthlyContribution with NaN target returns 0');
assert(calculateRequiredMonthlyContribution(100000, 5, 7, Infinity) === 0, 'calculateRequiredMonthlyContribution with Infinity initial returns 0');
assert(calculateRequiredMonthlyContribution(0, 5, 7) === 0, 'Zero target requires 0 contribution');

// -----------------------------------------------------------------------------
// Test 11: Scenario Naming Refinements (REFINED per Phase 3A.1)
// -----------------------------------------------------------------------------
console.log('\n--- Test 11: Scenario Naming Refinements ---');

// 11a: Default scenario run (no custom rate supplied) -> Scenario 3 must be labeled as illustrative 12% scenario, NOT "Custom"
const defaultScenarios = simulateGoalScenarios({
  targetAmount: 2000000,
  years: 10,
  initialAmount: 100000,
  monthlyContribution: 10000,
  monthlySurplus: 15000
});

assert(defaultScenarios.length === 3, 'Returns exactly 3 illustrative scenarios');
assert(defaultScenarios[0].name === 'Fixed Income Style Benchmark', 'Scenario 1 is Fixed Income Style Benchmark (7%)');
assert(defaultScenarios[0].rate === 7.0, 'Scenario 1 rate is 7%');
assert(defaultScenarios[1].name === 'Moderate Balanced Benchmark', 'Scenario 2 is Moderate Balanced Benchmark (10%)');
assert(defaultScenarios[1].rate === 10.0, 'Scenario 2 rate is 10%');
assert(defaultScenarios[2].name === 'Illustrative Aggressive Growth (12% p.a.)', `Scenario 3 without custom rate is "Illustrative Aggressive Growth (12% p.a.)" (got "${defaultScenarios[2].name}")`);
assert(!defaultScenarios[2].name.includes('Custom'), 'Scenario 3 without custom rate does NOT contain "Custom"');
assert(defaultScenarios[2].rate === 12.0, 'Scenario 3 default rate is 12%');

// 11b: Caller-supplied custom rate -> Scenario 3 is labeled accordingly as Custom
const customScenarios = simulateGoalScenarios({
  targetAmount: 2000000,
  years: 10,
  initialAmount: 100000,
  monthlyContribution: 10000,
  monthlySurplus: 15000
}, 14.5);

assert(customScenarios[2].name === 'Custom Assumption (14.5% p.a.)', `Scenario 3 with custom rate is "Custom Assumption (14.5% p.a.)" (got "${customScenarios[2].name}")`);
assert(customScenarios[2].rate === 14.5, 'Scenario 3 rate is 14.5%');

// Check that required contribution decreases as rate assumption increases
const req7 = defaultScenarios[0].result.requiredMonthlyContribution;
const req10 = defaultScenarios[1].result.requiredMonthlyContribution;
const req12 = defaultScenarios[2].result.requiredMonthlyContribution;
assert(req7 > req10 && req10 > req12, `Required contribution decreases as rate increases: 7% (₹${req7}) > 10% (₹${req10}) > 12% (₹${req12})`);

console.log('\n================================================================');
console.log(`🎉 ALL ${passedTests}/${totalTests} TESTS PASSED WITH 100% SUCCESS!`);
console.log('================================================================');
