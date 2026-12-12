import test from 'node:test';
import assert from 'node:assert/strict';

import {
  getGoalPreferenceConfig,
  getDynamicPreferenceRanges,
  resolveBeneficiaryAge,
  loadGoalPreferences,
  saveGoalPreferences,
  buildGoalPreferenceKey,
  buildRecommendationRequestKey,
  shouldReuseCachedRecommendation,
} from './goalPreferences.js';

const MINOR_PROFILE = {
  saving_for: 'minor',
  persona: 'school_child',
  age: 25,
  child_age: 6,
  has_guardian: true,
  gender: 'female',
  occupation: 'salaried',
};

test('each child goal displays distinct goal-appropriate preference questions and notices', () => {
  const edu = getGoalPreferenceConfig('education', MINOR_PROFILE);
  const marriage = getGoalPreferenceConfig('marriage', MINOR_PROFILE);
  const health = getGoalPreferenceConfig('health', MINOR_PROFILE);
  const emergency = getGoalPreferenceConfig('emergency', MINOR_PROFILE);
  const wealth = getGoalPreferenceConfig('wealth', MINOR_PROFILE);

  assert.deepEqual(edu.extraFields.map((f) => f.key), ['educationStage', 'institutionType', 'expectedHigherStudy', 'scholarshipFocus']);
  assert.deepEqual(marriage.extraFields.map((f) => f.key), ['maturityTiming', 'targetCorpus']);
  assert.deepEqual(health.extraFields.map((f) => f.key), ['existingHealthCover', 'healthPriority']);
  assert.deepEqual(emergency.extraFields.map((f) => f.key), ['existingEmergencyMonths', 'desiredEmergencyAmount', 'existingFamilyCover']);
  assert.deepEqual(wealth.extraFields.map((f) => f.key), ['riskPreference', 'targetCorpus']);

  assert.equal(edu.showTaxPriority, false);
  assert.equal(marriage.showTaxPriority, false);
  assert.equal(health.showTaxPriority, false);
  assert.match(marriage.legalNotice, /never facilitates child marriage/i);
});

test('changing goals isolates preferences and returning to an earlier goal restores saved values cleanly', () => {
  let prefMap = {};

  // User customizes Education goal
  const savedEdu = saveGoalPreferences(
    'education',
    MINOR_PROFILE,
    {
      monthlyBudget: 3500,
      horizonYears: 12,
      liquidityNeed: 'medium',
      taxPriority: false,
      goalDetails: { educationStage: 'primary_middle', expectedHigherStudy: 'stem_technical', scholarshipFocus: 'scholarships_grants' },
    },
    prefMap
  );
  prefMap = savedEdu.updatedMap;

  // Switching to Marriage starts with Marriage defaults and zero leaked Education fields
  const loadedMarriage = loadGoalPreferences('marriage', MINOR_PROFILE, prefMap);
  assert.equal(loadedMarriage.monthlyBudget, 2000);
  assert.equal(loadedMarriage.goalDetails.maturityTiming, '21_years_plus');
  assert.equal(loadedMarriage.goalDetails.educationStage, undefined);

  const savedMarriage = saveGoalPreferences(
    'marriage',
    MINOR_PROFILE,
    {
      monthlyBudget: 250,
      horizonYears: 15,
      liquidityNeed: 'low',
      taxPriority: false,
      goalDetails: { maturityTiming: '21_years_plus', targetCorpus: '1500000' },
    },
    prefMap
  );
  prefMap = savedMarriage.updatedMap;

  // Returning to Education restores Education answers intact without Marriage leakage
  const restoredEdu = loadGoalPreferences('education', MINOR_PROFILE, prefMap);
  assert.equal(restoredEdu.monthlyBudget, 3500);
  assert.equal(restoredEdu.goalDetails.expectedHigherStudy, 'stem_technical');
  assert.equal(restoredEdu.goalDetails.maturityTiming, undefined);
  assert.equal(buildGoalPreferenceKey('education', { saving_for: 'self', persona: 'students' }), 'self:students:education');
  assert.equal(buildGoalPreferenceKey('education', MINOR_PROFILE), 'minor:school_child:education');
});

test('preferences adapt across Beneficiary + Life Stage + Primary Goal + Other Goals without leaking across stages', () => {
  const studentEdu = getGoalPreferenceConfig('education', { saving_for: 'self', persona: 'students', occupation: 'student', age: 20, state: 'Maharashtra' });
  assert.equal(studentEdu.badgeLabel, 'Student + Education Preferences');
  assert.deepEqual(studentEdu.extraFields.map((f) => f.key), ['educationStage', 'institutionType', 'expectedHigherStudy', 'scholarshipFocus']);

  const studentSkill = getGoalPreferenceConfig('employment', { saving_for: 'self', persona: 'students', occupation: 'student', age: 20 });
  assert.equal(studentSkill.badgeLabel, 'Student + Skill Development Preferences');
  assert.deepEqual(studentSkill.extraFields.map((f) => f.key), ['educationQualification', 'skillInterestTrack', 'trainingGoal']);

  const youngAdultWealth = getGoalPreferenceConfig('wealth', { saving_for: 'self', persona: 'young_adults', occupation: 'salaried', age: 23 });
  assert.equal(youngAdultWealth.badgeLabel, 'Young Adult + Wealth Creation Preferences');
  assert.ok(youngAdultWealth.extraFields.some((f) => f.key === 'wealthObjective'));
  assert.ok(youngAdultWealth.extraFields.some((f) => f.key === 'existingInvestments'));

  const workerTax = getGoalPreferenceConfig('tax', { saving_for: 'self', persona: 'workers', occupation: 'salaried', age: 30 });
  assert.equal(workerTax.badgeLabel, 'Working Professional + Tax Planning');
  assert.match(workerTax.legalNotice, /NOT guaranteed/i);
  assert.ok(workerTax.extraFields.some((f) => f.key === 'existingDeductions'));

  const childEdu = getGoalPreferenceConfig('education', MINOR_PROFILE);
  assert.equal(childEdu.badgeLabel, 'Child + Education Preferences');
  assert.ok(childEdu.profileContextSummary.some((item) => item.label === 'Child Age' && item.value === '6 yrs'));

  // Other Goals append non-duplicating preference questions cleanly
  const workerWealthPlusTaxHealth = getGoalPreferenceConfig(
    'wealth',
    { saving_for: 'self', persona: 'workers', occupation: 'salaried' },
    ['tax', 'health']
  );
  assert.ok(workerWealthPlusTaxHealth.extraFields.some((f) => f.key === 'taxRegime' && f.forGoal === 'tax'));
  assert.ok(workerWealthPlusTaxHealth.extraFields.some((f) => f.key === 'existingHealthCover' && f.forGoal === 'health'));

  // Switching life stage isolates saved preference state rather than carrying Student answers into Working Professional
  let map = {};
  const savedStudent = saveGoalPreferences(
    'education',
    { saving_for: 'self', persona: 'students' },
    { monthlyBudget: 500, horizonYears: 3, liquidityNeed: 'high', taxPriority: false, goalDetails: { scholarshipFocus: 'scholarships_grants' } },
    map
  );
  map = savedStudent.updatedMap;
  const loadedYoungAdult = loadGoalPreferences('education', { saving_for: 'self', persona: 'young_adults' }, map);
  assert.equal(loadedYoungAdult.monthlyBudget, 3000);
  const restoredStudent = loadGoalPreferences('education', { saving_for: 'self', persona: 'students' }, map);
  assert.equal(restoredStudent.monthlyBudget, 500);
  assert.equal(restoredStudent.goalDetails.scholarshipFocus, 'scholarships_grants');
});

test('numerical preference ranges, bands, and defaults adapt dynamically by Beneficiary, Age, Life Stage, and Goal', () => {
  // 1. Student age 19 + Education
  const student19 = getDynamicPreferenceRanges({
    goalId: 'education',
    profile: { saving_for: 'self', persona: 'students', occupation: 'student', age: 19 },
  });
  assert.equal(student19.ageContext.subjectAge, 19);
  assert.equal(student19.budgetConfig.min, 0);
  assert.equal(student19.budgetConfig.max, 10000);
  assert.equal(student19.horizonConfig.max, 8);
  assert.equal(student19.horizonConfig.defaultValue, 4);

  // 2. Young Adult age 25 + Wealth & Retirement
  const yaWealth25 = getDynamicPreferenceRanges({
    goalId: 'wealth',
    profile: { saving_for: 'self', persona: 'young_adults', occupation: 'salaried', age: 25 },
  });
  assert.equal(yaWealth25.budgetConfig.max, 40000);
  assert.equal(yaWealth25.horizonConfig.max, 30);
  const yaRet25 = getDynamicPreferenceRanges({
    goalId: 'retirement',
    profile: { saving_for: 'self', persona: 'young_adults', occupation: 'salaried', age: 25 },
  });
  assert.equal(yaRet25.horizonConfig.defaultValue, 35);

  // 3. Working Professional age 45 + Retirement & Business
  const workerRet45 = getDynamicPreferenceRanges({
    goalId: 'retirement',
    profile: { saving_for: 'self', persona: 'workers', occupation: 'salaried', age: 45 },
  });
  assert.equal(workerRet45.ageContext.subjectAge, 45);
  assert.equal(workerRet45.horizonConfig.defaultValue, 15);
  const workerBiz45 = getDynamicPreferenceRanges({
    goalId: 'business',
    profile: { saving_for: 'self', persona: 'workers', occupation: 'business', age: 45 },
  });
  assert.equal(workerBiz45.budgetConfig.label, 'Monthly Business Repayment Capacity');
  assert.equal(workerBiz45.budgetConfig.max, 100000);
  assert.equal(workerBiz45.horizonConfig.max, 12);

  // 4. Senior Citizen age 65 + Retirement & Business
  const seniorRet65 = getDynamicPreferenceRanges({
    goalId: 'retirement',
    profile: { saving_for: 'self', persona: 'seniors', occupation: 'retired', age: 65 },
  });
  assert.equal(seniorRet65.ageContext.subjectAge, 65);
  assert.equal(seniorRet65.horizonConfig.max, 15);
  assert.equal(seniorRet65.horizonConfig.defaultValue, 5);
  const seniorBiz65 = getDynamicPreferenceRanges({
    goalId: 'business',
    profile: { saving_for: 'self', persona: 'seniors', occupation: 'business', age: 65 },
  });
  assert.equal(seniorBiz65.budgetConfig.max, 50000);
  assert.equal(seniorBiz65.horizonConfig.max, 8);

  // 5. Child age 6 (guardian age 35) vs Child age 12 (guardian age 50) NEVER use guardian age
  const child6Edu = getDynamicPreferenceRanges({
    goalId: 'education',
    profile: { saving_for: 'minor', persona: 'school_child', child_age: 6, age: 35, has_guardian: true },
  });
  assert.equal(child6Edu.ageContext.isMinor, true);
  assert.equal(child6Edu.ageContext.subjectAge, 6);
  assert.equal(child6Edu.horizonConfig.defaultValue, 12);

  const child12Edu = getDynamicPreferenceRanges({
    goalId: 'education',
    profile: { saving_for: 'minor', persona: 'school_child', child_age: 12, age: 50, has_guardian: true },
  });
  assert.equal(child12Edu.ageContext.subjectAge, 12);
  assert.equal(child12Edu.horizonConfig.defaultValue, 6);

  const child12Security = getDynamicPreferenceRanges({
    goalId: 'marriage',
    profile: { saving_for: 'minor', persona: 'school_child', child_age: 12, age: 50, has_guardian: true },
  });
  assert.equal(child12Security.horizonConfig.defaultValue, 9);
  assert.equal(resolveBeneficiaryAge({ saving_for: 'minor', child_age: 12, age: 50 }).subjectAge, 12);
});

test('out-of-range saved preferences trigger explicit adjustment notice while preserving valid preferences and 0 budget', () => {
  const seniorProfile = { saving_for: 'self', persona: 'seniors', age: 65 };
  let map = {};
  const savedBeforeAgeChange = saveGoalPreferences(
    'retirement',
    { saving_for: 'self', persona: 'seniors', age: 55 },
    { monthlyBudget: 15000, horizonYears: 20, liquidityNeed: 'low', taxPriority: true, goalDetails: {} },
    map
  );
  map = savedBeforeAgeChange.updatedMap;

  // Loading under senior age 65 (typical horizon max 15) explains adjustment instead of silent override
  const loadedAt65 = loadGoalPreferences('retirement', seniorProfile, map);
  assert.equal(loadedAt65.horizonYears, 20);
  assert.equal(loadedAt65.monthlyBudget, 15000);
  assert.equal(loadedAt65.adjustmentNotices.length, 1);
  assert.equal(loadedAt65.adjustmentNotices[0].field, 'horizonYears');
  assert.equal(loadedAt65.adjustmentNotices[0].suggestedValue, 15);

  // Explicit 0/mo student budget is preserved intact rather than coerced to default
  const savedZero = saveGoalPreferences(
    'education',
    { saving_for: 'self', persona: 'students', age: 19 },
    { monthlyBudget: 0, horizonYears: 4, liquidityNeed: 'high', taxPriority: false, goalDetails: {} },
    map
  );
  assert.equal(savedZero.prefData.monthlyBudget, 0);
  assert.equal(savedZero.prefData.monthly_budget, 0);
});

test('cached recommendation key prevents reusing prior goal, child gender/age, or preferences results', () => {
  const profileRaw = JSON.stringify(MINOR_PROFILE);
  const eduGoalRaw = JSON.stringify({ goal: 'education' });
  const healthGoalRaw = JSON.stringify({ goal: 'health' });
  const marriageGoalRaw = JSON.stringify({ goal: 'marriage' });
  const prefRaw = JSON.stringify({ monthly_budget: 250, horizon_years: 15 });

  const eduKey = buildRecommendationRequestKey({ profileRaw, goalRaw: eduGoalRaw, prefRaw });
  const cachedEdu = {
    _requestKey: eduKey,
    recommendations: [{ scheme_id: 'edu_samagra_shiksha_001' }],
  };

  // Same exact inputs may reuse cache
  assert.equal(shouldReuseCachedRecommendation(cachedEdu, eduKey), true);

  // Switching goal to health or marriage invalidates cache immediately
  const healthKey = buildRecommendationRequestKey({ profileRaw, goalRaw: healthGoalRaw, prefRaw });
  const marriageKey = buildRecommendationRequestKey({ profileRaw, goalRaw: marriageGoalRaw, prefRaw });
  assert.equal(shouldReuseCachedRecommendation(cachedEdu, healthKey), false);
  assert.equal(shouldReuseCachedRecommendation(cachedEdu, marriageKey), false);

  // Changing child gender or age or preference budget also invalidates cache
  const maleMinorKey = buildRecommendationRequestKey({
    profileRaw: JSON.stringify({ ...MINOR_PROFILE, gender: 'male' }),
    goalRaw: eduGoalRaw,
    prefRaw,
  });
  const updatedPrefKey = buildRecommendationRequestKey({
    profileRaw,
    goalRaw: eduGoalRaw,
    prefRaw: JSON.stringify({ monthly_budget: 3500, horizon_years: 12 }),
  });
  assert.equal(shouldReuseCachedRecommendation(cachedEdu, maleMinorKey), false);
  assert.equal(shouldReuseCachedRecommendation(cachedEdu, updatedPrefKey), false);
});
