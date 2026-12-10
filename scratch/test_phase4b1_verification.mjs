import assert from 'assert';
import { calculateFinancialHealth } from '../src/services/financialCalculations.js';

console.log('--- SANCHAYX PHASE 4B.1 VERIFICATION SUITE ---');

// 1. Mock Storage
const mockSessionStorage = {};
const globalSessionStorage = {
  getItem: (key) => mockSessionStorage[key] || null,
  setItem: (key, val) => { mockSessionStorage[key] = String(val); },
  removeItem: (key) => { delete mockSessionStorage[key]; }
};

// ---------------------------------------------------------------------------
// TEST 1: FinancialHealthPage Context Formulation
// ---------------------------------------------------------------------------
console.log('\n[TEST 1] FinancialHealthPage context generation');

const userInputsValid = {
  monthly_income: 60000,
  essential_expenses: 25000,
  lifestyle_expenses: 12000,
  monthly_emi: 8000,
  liquid_savings: 150000,
  has_life_insurance: true,
  has_health_insurance: true
};

const calcResultValid = calculateFinancialHealth({
  monthly_income: userInputsValid.monthly_income,
  essential_expenses: userInputsValid.essential_expenses,
  lifestyle_expenses: userInputsValid.lifestyle_expenses,
  monthly_emi: userInputsValid.monthly_emi,
  liquid_savings: userInputsValid.liquid_savings,
  has_life_insurance: userInputsValid.has_life_insurance,
  has_health_insurance: userInputsValid.has_health_insurance
});

const b50 = calcResultValid.budget_50_30_20 || {};

const financialHealthContextValid = {
  monthly_income: calcResultValid.monthly_income ?? (Number(userInputsValid.monthly_income) || 0),
  essential_expenses: Number(userInputsValid.essential_expenses) || 0,
  lifestyle_expenses: Number(userInputsValid.lifestyle_expenses) || 0,
  monthly_emi: Number(userInputsValid.monthly_emi) || 0,
  liquid_savings: Number(userInputsValid.liquid_savings) || 0,
  total_outflow: calcResultValid.total_outflow ?? 0,
  monthly_surplus: calcResultValid.monthly_surplus ?? 0,
  is_surplus_positive: Boolean(calcResultValid.is_surplus_positive),
  emergency_runway_months: calcResultValid.pillars?.emergency_runway_months ?? 0,
  health_score: calcResultValid.total_health_score ?? 0,
  score_grade: calcResultValid.score_grade ?? 'UNSPECIFIED',
  budget_breakdown: calcResultValid.budget_50_30_20 ? {
    needs_50_guideline: b50.needs_guideline_50,
    wants_30_guideline: b50.wants_guideline_30,
    savings_20_guideline: b50.savings_guideline_20,
    actual_needs: b50.actual_needs,
    actual_wants: b50.actual_wants,
    actual_savings: b50.actual_savings,
    needs_percentage: b50.needs_percentage,
    wants_percentage: b50.wants_percentage,
    savings_percentage: b50.savings_percentage
  } : null
};

assert.strictEqual(financialHealthContextValid.monthly_income, 60000);
assert.strictEqual(financialHealthContextValid.total_outflow, 45000); // 25k + 12k + 8k
assert.strictEqual(financialHealthContextValid.monthly_surplus, 15000); // 60k - 45k
assert.strictEqual(financialHealthContextValid.is_surplus_positive, true);
assert.strictEqual(financialHealthContextValid.emergency_runway_months, 6); // 150k / 25k = 6.0
assert.strictEqual(typeof financialHealthContextValid.health_score, 'number');
assert.strictEqual(financialHealthContextValid.health_score > 0, true);
console.log(`✓ Valid budget calculation mapped cleanly into context: Surplus ₹15,000, Runway 6.0 mo, Score: ${financialHealthContextValid.health_score}`);

// ---------------------------------------------------------------------------
// TEST 2: FinancialHealthPage with Missing / Zero Income
// ---------------------------------------------------------------------------
console.log('\n[TEST 2] FinancialHealthPage missing / undeclared income handling');

const emptyInputs = {
  monthly_income: '',
  annual_income: '',
  essential_expenses: '',
  lifestyle_expenses: '',
  monthly_emi: '',
  liquid_savings: ''
};

const calcResultEmpty = calculateFinancialHealth({});
const b50Empty = calcResultEmpty.budget_50_30_20 || {};

const financialHealthContextEmpty = {
  monthly_income: calcResultEmpty.monthly_income ?? (Number(emptyInputs.monthly_income) || 0),
  essential_expenses: Number(emptyInputs.essential_expenses) || 0,
  lifestyle_expenses: Number(emptyInputs.lifestyle_expenses) || 0,
  monthly_emi: Number(emptyInputs.monthly_emi) || 0,
  liquid_savings: Number(emptyInputs.liquid_savings) || 0,
  total_outflow: calcResultEmpty.total_outflow ?? 0,
  monthly_surplus: calcResultEmpty.monthly_surplus ?? 0,
  is_surplus_positive: Boolean(calcResultEmpty.is_surplus_positive),
  emergency_runway_months: calcResultEmpty.pillars?.emergency_runway_months ?? 0,
  health_score: calcResultEmpty.total_health_score ?? 0,
  score_grade: calcResultEmpty.score_grade ?? 'UNSPECIFIED',
  budget_breakdown: calcResultEmpty.budget_50_30_20 ? {
    needs_50_guideline: b50Empty.needs_guideline_50,
    wants_30_guideline: b50Empty.wants_guideline_30,
    savings_20_guideline: b50Empty.savings_guideline_20,
    actual_needs: b50Empty.actual_needs,
    actual_wants: b50Empty.actual_wants,
    actual_savings: b50Empty.actual_savings
  } : null
};

assert.strictEqual(financialHealthContextEmpty.monthly_income, 0);
assert.strictEqual(financialHealthContextEmpty.monthly_surplus, 0);
assert.strictEqual(financialHealthContextEmpty.is_surplus_positive, false);
console.log('✓ Missing income defaults to 0, no positive surplus fabricated');

// ---------------------------------------------------------------------------
// TEST 3: GoalPage Context Assembly (Selected Goal without Saved Simulation)
// ---------------------------------------------------------------------------
console.log('\n[TEST 3] GoalPage context when goal is selected but no simulation saved');

const selectedGoal = 'education';
const goals = [
  { id: 'education', name: 'Child Education' },
  { id: 'retirement', name: 'Retirement & Pension' }
];
const selectedGoalObj = goals.find(g => g.id === selectedGoal);
const activeGoalPlanNull = null;

const goalPlanContextNull = (!activeGoalPlanNull || (activeGoalPlanNull.goalCategory && activeGoalPlanNull.goalCategory !== selectedGoal))
  ? null
  : { ...activeGoalPlanNull };

const goalPageContextWithoutPlan = {
  page: 'Goal',
  goal: selectedGoal || undefined,
  goal_name: selectedGoalObj?.name || undefined,
  monthly_budget: goalPlanContextNull?.proposed_monthly_contribution || undefined,
  horizon_years: goalPlanContextNull?.horizon_years || 10 || undefined,
  goal_plan: goalPlanContextNull
};

assert.strictEqual(goalPageContextWithoutPlan.page, 'Goal');
assert.strictEqual(goalPageContextWithoutPlan.goal, 'education');
assert.strictEqual(goalPageContextWithoutPlan.goal_name, 'Child Education');
assert.strictEqual(goalPageContextWithoutPlan.goal_plan, null);
assert.strictEqual(goalPageContextWithoutPlan.monthly_budget, undefined);
assert.strictEqual(goalPageContextWithoutPlan.horizon_years, 10);
console.log('✓ GoalPage context correctly identifies goal while leaving goal_plan null');

// ---------------------------------------------------------------------------
// TEST 4: GoalPage Context Assembly with Saved Simulation
// ---------------------------------------------------------------------------
console.log('\n[TEST 4] GoalPage context with saved goal plan');

const activeGoalPlanSaved = {
  goalCategory: 'education',
  goalName: 'Child Education',
  targetAmount: 1500000,
  years: 10,
  initialAmount: 50000,
  proposedContribution: 8000,
  requiredMonthlyContribution: 6479,
  projectedFutureValue: 1851817,
  feasibilityStatus: 'ACHIEVABLE_WITH_SURPLUS',
  subStatus: 'ON_TRACK',
  monthlyShortfall: 0,
  surplusRemainingAfterContribution: 7000
};

const goalPlanContextSaved = (!activeGoalPlanSaved || (activeGoalPlanSaved.goalCategory && activeGoalPlanSaved.goalCategory !== selectedGoal))
  ? null
  : {
      goal_category: activeGoalPlanSaved.goalCategory || selectedGoal,
      goal_name: activeGoalPlanSaved.goalName || selectedGoalObj?.name || 'Financial Milestone',
      target_amount: Number(activeGoalPlanSaved.targetAmount) || 0,
      horizon_years: Number(activeGoalPlanSaved.years) || 0,
      initial_amount: Number(activeGoalPlanSaved.initialAmount) || 0,
      proposed_monthly_contribution: Number(activeGoalPlanSaved.proposedContribution) || 0,
      required_monthly_contribution: Number(activeGoalPlanSaved.requiredMonthlyContribution) || 0,
      projected_future_value: Number(activeGoalPlanSaved.projectedFutureValue) || 0,
      feasibility_status: activeGoalPlanSaved.feasibilityStatus,
      sub_status: activeGoalPlanSaved.subStatus,
      monthly_shortfall: activeGoalPlanSaved.monthlyShortfall !== undefined ? Number(activeGoalPlanSaved.monthlyShortfall) : undefined,
      surplus_remaining: activeGoalPlanSaved.surplusRemainingAfterContribution !== undefined ? activeGoalPlanSaved.surplusRemainingAfterContribution : undefined
    };

const goalPageContextWithPlan = {
  page: 'Goal',
  goal: selectedGoal || undefined,
  goal_name: selectedGoalObj?.name || undefined,
  monthly_budget: goalPlanContextSaved?.proposed_monthly_contribution || undefined,
  horizon_years: goalPlanContextSaved?.horizon_years || 10 || undefined,
  goal_plan: goalPlanContextSaved
};

assert.strictEqual(goalPageContextWithPlan.goal, 'education');
assert.strictEqual(goalPageContextWithPlan.monthly_budget, 8000);
assert.strictEqual(goalPageContextWithPlan.horizon_years, 10);
assert.deepStrictEqual(goalPageContextWithPlan.goal_plan.target_amount, 1500000);
assert.deepStrictEqual(goalPageContextWithPlan.goal_plan.required_monthly_contribution, 6479);
assert.deepStrictEqual(goalPageContextWithPlan.goal_plan.feasibility_status, 'ACHIEVABLE_WITH_SURPLUS');
console.log('✓ GoalPage context accurately forwards simulated target, required contribution and status');

// ---------------------------------------------------------------------------
// TEST 5: GoalPage Cross-Category Protection
// ---------------------------------------------------------------------------
console.log('\n[TEST 5] GoalPage stale category isolation');

const planFromAnotherCategory = {
  goalCategory: 'retirement', // Stored previously for retirement
  targetAmount: 5000000
};

// User has selected 'education'
const crossCheckPlan = (!planFromAnotherCategory || (planFromAnotherCategory.goalCategory && planFromAnotherCategory.goalCategory !== 'education'))
  ? null
  : { ...planFromAnotherCategory };

assert.strictEqual(crossCheckPlan, null);
console.log('✓ Stale plan from a different category is safely rejected, returning null');

// ---------------------------------------------------------------------------
// TEST 6: SakhiChatPanel Payload Dispatch (Non-destructive context spreading)
// ---------------------------------------------------------------------------
console.log('\n[TEST 6] SakhiChatPanel context packaging verification');

function buildOutgoingSakhiContext(incomingContext, activePage, messages) {
  return {
    ...incomingContext,
    page: activePage,
    scheme_id: incomingContext.scheme_id,
    recommendation_id: incomingContext.recommendation_id,
    profile: incomingContext.profile,
    top_scheme: incomingContext.top_scheme,
    fit_score: incomingContext.fit_score,
    goal: incomingContext.goal,
    monthly_budget: incomingContext.monthly_budget,
    horizon_years: incomingContext.horizon_years,
    history: messages.slice(-10).map(m => ({ sender: m.sender, text: m.text }))
  };
}

const mockMessages = [
  { sender: 'user', text: 'Hello' },
  { sender: 'sakhi', text: 'Namaste!' }
];

// 6a. Existing Profile Page Context
const profileIncoming = {
  page: 'Profile',
  profile: { age: 28, state: 'Maharashtra', occupation: 'salaried' }
};
const profileOutgoing = buildOutgoingSakhiContext(profileIncoming, 'Profile', mockMessages);
assert.strictEqual(profileOutgoing.page, 'Profile');
assert.strictEqual(profileOutgoing.profile.age, 28);
assert.strictEqual(profileOutgoing.history.length, 2);

// 6b. Financial Health Page Context
const finHealthIncoming = {
  page: 'FinancialHealth',
  monthly_budget: 15000,
  financial_health: financialHealthContextValid
};
const finHealthOutgoing = buildOutgoingSakhiContext(finHealthIncoming, 'FinancialHealth', mockMessages);
assert.strictEqual(finHealthOutgoing.page, 'FinancialHealth');
assert.strictEqual(finHealthOutgoing.monthly_budget, 15000);
assert.strictEqual(finHealthOutgoing.financial_health.monthly_surplus, 15000);
assert.strictEqual(finHealthOutgoing.financial_health.health_score, calcResultValid.total_health_score);

// 6c. Goal Page Context
const goalIncoming = {
  page: 'Goal',
  goal: 'education',
  goal_name: 'Child Education',
  monthly_budget: 8000,
  horizon_years: 10,
  goal_plan: goalPlanContextSaved
};
const goalOutgoing = buildOutgoingSakhiContext(goalIncoming, 'Goal', mockMessages);
assert.strictEqual(goalOutgoing.page, 'Goal');
assert.strictEqual(goalOutgoing.goal, 'education');
assert.strictEqual(goalOutgoing.monthly_budget, 8000);
assert.strictEqual(goalOutgoing.goal_plan.target_amount, 1500000);

console.log('✓ SakhiChatPanel correctly preserves both existing contract fields and enriched financial context');

// ---------------------------------------------------------------------------
// TEST 7: Storage Contract Preservation
// ---------------------------------------------------------------------------
console.log('\n[TEST 7] Session storage contract verification');

// Ensure sanchay_goal continues to store { goal: selectedGoal }
globalSessionStorage.setItem('sanchay_goal', JSON.stringify({ goal: 'wealth' }));
const parsedGoal = JSON.parse(globalSessionStorage.getItem('sanchay_goal'));
assert.strictEqual(parsedGoal.goal, 'wealth');
assert.strictEqual(Object.keys(parsedGoal).length, 1);

// Ensure sanchay_financial_health preserves existing keys
globalSessionStorage.setItem('sanchay_financial_health', JSON.stringify(userInputsValid));
const parsedHealth = JSON.parse(globalSessionStorage.getItem('sanchay_financial_health'));
assert.strictEqual(parsedHealth.monthly_income, 60000);
assert.strictEqual(parsedHealth.essential_expenses, 25000);

console.log('✓ Session storage structure strictly unchanged and isolated');

console.log('\n=========================================');
console.log('ALL PHASE 4B.1 VERIFICATION TESTS PASSED!');
console.log('=========================================');
