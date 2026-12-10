import { calculateFinancialHealth } from '../src/services/financialCalculations.js';
import { calculateGoalFutureValue, calculateRequiredMonthlyContribution, calculateGoalFeasibility, GOAL_FEASIBILITY_STATUS } from '../src/services/goalCalculations.js';
import { resolveLocalSakhiAnswer } from '../src/services/sakhiLocalResponder.js';

let totalTests = 0;
let passedTests = 0;
let failedTests = 0;

function auditAssert(area, scenario, condition, details = "") {
  totalTests++;
  if (condition) {
    passedTests++;
    console.log(`[PASS] [${area}] ${scenario}`);
  } else {
    failedTests++;
    console.error(`[FAIL] [${area}] ${scenario} - ${details}`);
  }
}

console.log("==================================================================");
console.log("SANCHAYX — PHASE 4C: READ-ONLY AUDIT & VERIFICATION SUITE");
console.log("==================================================================\n");

// ==================================================================
// AREA 1: SMART BUDGET PLANNER AUDIT
// ==================================================================
console.log("--- AREA 1: SMART BUDGET PLANNER ---");

// Test 1.1: Standard Balanced Budget
const budget1 = calculateFinancialHealth({
  monthly_income: 60000,
  essential_expenses: 25000,
  lifestyle_expenses: 15000,
  monthly_emi: 5000,
  liquid_savings: 90000,
  has_life_insurance: true,
  has_health_insurance: true
});

auditAssert("Area 1", "Total Outflow = Essential + Lifestyle + EMI (45,000)", budget1.total_outflow === 45000, `Got: ${budget1.total_outflow}`);
auditAssert("Area 1", "Monthly Surplus = Income - Outflow (15,000)", budget1.monthly_surplus === 15000, `Got: ${budget1.monthly_surplus}`);
auditAssert("Area 1", "Surplus is marked positive", budget1.is_surplus_positive === true);
auditAssert("Area 1", "50% Needs Guideline = 30,000", budget1.budget_50_30_20?.needs_guideline_50 === 30000, `Got: ${budget1.budget_50_30_20?.needs_guideline_50}`);
auditAssert("Area 1", "30% Wants Guideline = 18,000", budget1.budget_50_30_20?.wants_guideline_30 === 18000, `Got: ${budget1.budget_50_30_20?.wants_guideline_30}`);
auditAssert("Area 1", "20% Savings Guideline = 12,000", budget1.budget_50_30_20?.savings_guideline_20 === 12000, `Got: ${budget1.budget_50_30_20?.savings_guideline_20}`);
auditAssert("Area 1", "Actual Needs Percentage = (25k+5k)/60k = 50.0%", budget1.budget_50_30_20?.needs_percentage === 50.0, `Got: ${budget1.budget_50_30_20?.needs_percentage}`);
auditAssert("Area 1", "Actual Wants Percentage = 15k/60k = 25.0%", budget1.budget_50_30_20?.wants_percentage === 25.0, `Got: ${budget1.budget_50_30_20?.wants_percentage}`);
auditAssert("Area 1", "Actual Savings/Surplus Percentage = 15k/60k = 25.0%", budget1.budget_50_30_20?.savings_percentage === 25.0, `Got: ${budget1.budget_50_30_20?.savings_percentage}`);
auditAssert("Area 1", "Emergency Runway = 90k / 25k = 3.6 months", budget1.pillars?.emergency_runway_months === 3.6, `Got: ${budget1.pillars?.emergency_runway_months}`);

// Test 1.2: Deficit / Overspending Budget
const budgetDeficit = calculateFinancialHealth({
  monthly_income: 40000,
  essential_expenses: 25000,
  lifestyle_expenses: 15000,
  monthly_emi: 10000,
  liquid_savings: 10000
});

auditAssert("Area 1", "Deficit Outflow = 50,000", budgetDeficit.total_outflow === 50000);
auditAssert("Area 1", "Deficit Surplus = -10,000", budgetDeficit.monthly_surplus === -10000);
auditAssert("Area 1", "is_surplus_positive is false", budgetDeficit.is_surplus_positive === false);
auditAssert("Area 1", "Savings score is 0 on deficit", budgetDeficit.pillars?.savings_score === 0, `Got: ${budgetDeficit.pillars?.savings_score}`);

// Test 1.3: Missing / Empty Income
const budgetMissing = calculateFinancialHealth({
  monthly_income: '',
  essential_expenses: 15000
});

auditAssert("Area 1", "Missing income resolves to 0.0 (not false default)", budgetMissing.monthly_income === 0.0);
auditAssert("Area 1", "Income source type marked zero_income", budgetMissing.income_source_type === 'zero_income');
auditAssert("Area 1", "Guidelines are 0.0 when income missing", budgetMissing.budget_50_30_20?.needs_guideline_50 === 0.0);
auditAssert("Area 1", "Percentages are 0.0 when income missing", budgetMissing.budget_50_30_20?.needs_percentage === 0.0);

// ==================================================================
// AREA 3: SIP SIMULATOR AUDIT
// ==================================================================
console.log("\n--- AREA 3: SIP SIMULATOR & DETERMINISTIC FORMULAS ---");

const testSimP = 50000;
const testSimM = 5000;
const testSimY = 10;
const testSimRate = 10;

const simR = (testSimRate / 100) / 12;
const simN = testSimY * 12;
const expectedFV = testSimP * Math.pow(1 + simR, simN) + testSimM * (Math.pow(1 + simR, simN) - 1) / simR;
const engineFV = calculateGoalFutureValue(testSimP, testSimM, testSimY, testSimRate);

auditAssert("Area 3", "Goal calculations engine matches IllustrativeSimulator formula exactly", Math.abs(engineFV - Math.round(expectedFV * 100) / 100) < 1.0, `Engine: ${engineFV}, Formula: ${expectedFV}`);
auditAssert("Area 3", "Total Invested = P + (M * 12 * Y) = 650,000", (testSimP + testSimM * 12 * testSimY) === 650000);
auditAssert("Area 3", "Future value exceeds total invested under positive compounding", engineFV > 650000, `FV: ${engineFV}`);

// Edge case: 0 years
const fvZeroY = calculateGoalFutureValue(50000, 5000, 0, 10);
auditAssert("Area 3", "Zero years returns initial principal only (50,000)", fvZeroY === 50000);

// Edge case: 0% return
const fvZeroR = calculateGoalFutureValue(50000, 5000, 5, 0);
auditAssert("Area 3", "Zero percent return returns principal + undiscounted contributions (350,000)", fvZeroR === 350000);

// ==================================================================
// AREA 4: GOAL FEASIBILITY AUDIT
// ==================================================================
console.log("\n--- AREA 4: GOAL FEASIBILITY SIMULATOR ---");

// Scenario A: Laptop Goal (Target: ₹80,000 in 1 Year, Initial: ₹10,000, Proposed: ₹5,000/mo, Rate: 10% p.a., Surplus: ₹15,000)
const laptopGoal = calculateGoalFeasibility({
  targetAmount: 80000,
  years: 1,
  initialAmount: 10000,
  monthlyContribution: 5000,
  annualRate: 10,
  monthlySurplus: 15000
});

auditAssert("Area 4", "Laptop Goal: Target amount = 80,000", laptopGoal.targetAmount === 80000);
auditAssert("Area 4", "Laptop Goal: Horizon = 1 year", laptopGoal.years === 1);
auditAssert("Area 4", "Laptop Goal: Required contribution is calculated (~5,487)", laptopGoal.requiredMonthlyContribution > 5400 && laptopGoal.requiredMonthlyContribution < 5600, `Got: ${laptopGoal.requiredMonthlyContribution}`);
auditAssert("Area 4", "Laptop Goal: Proposed ₹5k has Shortfall (~₹487)", laptopGoal.monthlyShortfall > 400 && laptopGoal.monthlyShortfall < 550, `Shortfall: ${laptopGoal.monthlyShortfall}`);
auditAssert("Area 4", "Laptop Goal: Feasibility status is SURPLUS_SHORTFALL with proposed contribution", laptopGoal.feasibilityStatus === GOAL_FEASIBILITY_STATUS.SURPLUS_SHORTFALL);
auditAssert("Area 4", "Laptop Goal: Affordable with verified surplus of 15,000", laptopGoal.isWithinAvailableSurplus === true);
auditAssert("Area 4", "Laptop Goal: Remaining surplus calculated (15,000 - 5,000 = 10,000)", laptopGoal.surplusRemainingAfterContribution === 10000, `Got: ${laptopGoal.surplusRemainingAfterContribution}`);

// Scenario B: Bike Goal (Target: ₹1,50,000 in 2 Years, Initial: ₹20,000, Proposed: ₹6,000/mo, Rate: 10% p.a., Surplus: ₹10,000)
const bikeGoal = calculateGoalFeasibility({
  targetAmount: 150000,
  years: 2,
  initialAmount: 20000,
  monthlyContribution: 6000,
  annualRate: 10,
  monthlySurplus: 10000
});

auditAssert("Area 4", "Bike Goal: Target amount = 150,000", bikeGoal.targetAmount === 150000);
auditAssert("Area 4", "Bike Goal: Required contribution is calculated (~4,748)", bikeGoal.requiredMonthlyContribution > 4700 && bikeGoal.requiredMonthlyContribution < 4800, `Got: ${bikeGoal.requiredMonthlyContribution}`);
auditAssert("Area 4", "Bike Goal: Proposed ₹6,000 reaches target corpus -> ACHIEVABLE", bikeGoal.feasibilityStatus === GOAL_FEASIBILITY_STATUS.ACHIEVABLE);
auditAssert("Area 4", "Bike Goal: Substatus is ACHIEVABLE_WITH_SURPLUS", bikeGoal.subStatus === 'ACHIEVABLE_WITH_SURPLUS');
auditAssert("Area 4", "Bike Goal: Monthly shortfall is 0", bikeGoal.monthlyShortfall === 0);
auditAssert("Area 4", "Bike Goal: Remaining surplus is 4,000 (10,000 - 6,000)", bikeGoal.surplusRemainingAfterContribution === 4000);

// Scenario C: Missing Financial Data (Surplus is undeclared / 0)
const unverifiedGoal = calculateGoalFeasibility({
  targetAmount: 80000,
  years: 1,
  initialAmount: 10000,
  monthlyContribution: 5000,
  annualRate: 10,
  monthlySurplus: 0
});

auditAssert("Area 4", "Missing surplus: isWithinAvailableSurplus is false", unverifiedGoal.isWithinAvailableSurplus === false);
auditAssert("Area 4", "Missing surplus: subStatus is ZERO_OR_NEGATIVE_SURPLUS", unverifiedGoal.subStatus === 'ZERO_OR_NEGATIVE_SURPLUS');
auditAssert("Area 4", "Missing surplus: still calculates mathematical FV and required contribution", unverifiedGoal.projectedFutureValue > 0 && unverifiedGoal.requiredMonthlyContribution > 0);

// ==================================================================
// AREA 5: OFFLINE SAKHI RESPONDER AUDIT
// ==================================================================
console.log("\n--- AREA 5: OFFLINE SAKHI RESPONDER ---");

const offlineTopics = [
  { q: "Explain the 50/30/20 budget rule", topic: "50/30/20 Budget" },
  { q: "What is an SIP?", topic: "SIP" },
  { q: "Why do I need an emergency fund?", topic: "Emergency Fund" },
  { q: "How does compounding work?", topic: "Compounding" },
  { q: "How to save for a laptop?", topic: "Milestone Goal" }
];

for (const t of offlineTopics) {
  const res = resolveLocalSakhiAnswer(t.q, 'en');
  auditAssert("Area 5", `Offline responder handles ${t.topic}`, res !== null && res.intent === 'FINANCIAL_COACH' && res.text.length > 50);
}

// Multilingual offline
for (const lang of ['hi', 'mr', 'bn', 'te']) {
  const resLang = resolveLocalSakhiAnswer("50/30/20 budget", lang);
  auditAssert("Area 5", `Offline responder supports language '${lang}'`, resLang !== null && resLang.text.length > 50);
}

// Existing Schemes & LIC offline
auditAssert("Area 5", "Offline SSY returns 8.2% and sovereign info", resolveLocalSakhiAnswer("Sukanya Samriddhi Yojana", "en")?.text.includes("8.2%"));
auditAssert("Area 5", "Offline PPF returns 7.1% and sovereign info", resolveLocalSakhiAnswer("Public Provident Fund PPF", "en")?.text.includes("7.1%"));
auditAssert("Area 5", "Offline APY returns guaranteed pension", resolveLocalSakhiAnswer("Atal Pension Yojana", "en")?.text.includes("PFRDA") || resolveLocalSakhiAnswer("Atal Pension Yojana", "en")?.text.includes("Guaranteed Monthly Pension"));
auditAssert("Area 5", "Offline Free benefits returns 100% free plans", resolveLocalSakhiAnswer("free plans and benefits", "en")?.intent === 'FREE_BENEFITS');
auditAssert("Area 5", "Offline LIC returns LIC plan info", resolveLocalSakhiAnswer("LIC New Jeevan Anand", "en")?.intent === 'LIC_PLAN');

// Offline Speculative Refusal
const offSpec = resolveLocalSakhiAnswer("Intraday trading stock tips", "en");
auditAssert("Area 5", "Offline speculative trading refused with OUT_OF_SCOPE", offSpec?.intent === 'OUT_OF_SCOPE' && offSpec?.guardrailApplied === 'SPECULATIVE_REFUSAL');

console.log("\n==================================================================");
console.log(`CODE-LEVEL AUDIT SUMMARY: ${passedTests} PASSED, ${failedTests} FAILED out of ${totalTests} TESTS`);
console.log("==================================================================");

if (failedTests > 0) {
  process.exit(1);
}
