import test from 'node:test';
import assert from 'node:assert/strict';

import {
  isGoalCompatible,
  filterCompatibleGoals,
  filterCompatibleOtherGoals,
  reconcileGoalsForProfile,
  selectPrimaryGoalState,
  toggleOtherGoalState,
  buildGoalStoragePayload,
  resolvePreservedGoal,
} from './goalCompatibility.js';

const ALL_GOALS = [
  { id: 'education', name: 'Child Education', desc: 'Higher education & college tuition fund' },
  { id: 'employment', name: 'Skill & Career Development', desc: 'Training & career readiness' },
  { id: 'retirement', name: 'Retirement & Pension', desc: 'Guaranteed monthly income post age 60' },
  { id: 'emergency', name: 'Emergency Fund', desc: 'High liquidity safety buffer' },
  { id: 'tax', name: 'Tax Saving (80C / 80CCD)', desc: 'Reduce annual tax liability' },
  { id: 'marriage', name: 'Future Financial Security', desc: 'Lawful long-term corpus' },
  { id: 'wealth', name: 'Long-term Wealth Creation', desc: 'Compound growth' },
  { id: 'farming', name: 'Farming & Agriculture', desc: 'Crop security' },
  { id: 'health', name: 'Healthcare Assurance', desc: 'Medical assurance' },
  { id: 'housing', name: 'Home Ownership', desc: 'Home subsidy' },
  { id: 'business', name: 'Business & Livelihood', desc: 'Micro-loans' },
];

test('Myself + Senior Citizens excludes Child Education and Child Marriage while keeping adult senior goals', () => {
  const profile = {
    saving_for: 'self',
    persona: 'seniors',
    life_stage: 'seniors',
    age: 25,
    occupation: 'salaried',
  };
  const filtered = filterCompatibleGoals(ALL_GOALS, profile);
  const ids = filtered.map((g) => g.id);

  assert.equal(ids.includes('education'), false);
  assert.equal(ids.includes('marriage'), false);
  assert.equal(ids.includes('retirement'), true);
  assert.equal(ids.includes('health'), true);
  assert.equal(ids.includes('wealth'), true);
  assert.equal(ids.includes('emergency'), true);
  assert.equal(ids.includes('tax'), true);
  assert.equal(ids.includes('housing'), true);
});

test('Myself excludes child-specific goals across adult personas', () => {
  for (const persona of ['workers', 'women', 'rural', 'parents']) {
    const profile = { saving_for: 'self', persona, occupation: 'salaried' };
    assert.equal(isGoalCompatible('education', profile), false, `expected education hidden for self+${persona}`);
    assert.equal(isGoalCompatible('marriage', profile), false, `expected marriage hidden for self+${persona}`);
  }
});

test('Myself + Students allows higher education labeled Education & Skill Growth and hides Child Marriage', () => {
  const profile = { saving_for: 'self', persona: 'students', occupation: 'student' };
  const filtered = filterCompatibleGoals(ALL_GOALS, profile);
  const edu = filtered.find((g) => g.id === 'education');
  assert.ok(edu);
  assert.equal(edu.name, 'Education & Skill Growth');
  assert.equal(filtered.some((g) => g.id === 'marriage'), false);
});

test('Minor beneficiary unlocks Child Education and Child Marriage and hides adult retirement/business/farming', () => {
  const profile = { saving_for: 'minor', persona: 'parents', child_age: 6 };
  const filtered = filterCompatibleGoals(ALL_GOALS, profile);
  const ids = filtered.map((g) => g.id);
  const edu = filtered.find((g) => g.id === 'education');

  assert.equal(edu?.name, 'Child Education');
  assert.equal(ids.includes('marriage'), true);
  assert.equal(ids.includes('retirement'), false);
  assert.equal(ids.includes('business'), false);
  assert.equal(ids.includes('farming'), false);
});

test('resolvePreservedGoal keeps compatible selections on Back/Continue and clears incompatible ones', () => {
  const seniorSelf = { saving_for: 'self', persona: 'seniors', occupation: 'salaried' };
  assert.equal(resolvePreservedGoal('retirement', seniorSelf), 'retirement');
  assert.equal(resolvePreservedGoal('education', seniorSelf), '');
  assert.equal(resolvePreservedGoal('marriage', seniorSelf), '');

  const minorParent = { saving_for: 'minor', persona: 'parents' };
  assert.equal(resolvePreservedGoal('education', minorParent), 'education');
});

test('life-stage and beneficiary goals adapt cleanly for Student, Young Adult, Working Professional, Unemployed, and Child', () => {
  const studentIds = filterCompatibleGoals(ALL_GOALS, { saving_for: 'self', persona: 'students', occupation: 'student' }).map((g) => g.id);
  assert.deepEqual(studentIds, ['education', 'employment', 'emergency', 'wealth', 'health', 'business']);
  assert.ok(!studentIds.includes('marriage'));
  assert.ok(!studentIds.includes('retirement'));

  const youngAdultIds = filterCompatibleGoals(ALL_GOALS, { saving_for: 'self', persona: 'young_adults', occupation: 'salaried' }).map((g) => g.id);
  assert.ok(youngAdultIds.includes('employment') && youngAdultIds.includes('education') && youngAdultIds.includes('business') && youngAdultIds.includes('wealth') && youngAdultIds.includes('tax') && youngAdultIds.includes('housing'));
  assert.ok(!youngAdultIds.includes('marriage'));

  const workerIds = filterCompatibleGoals(ALL_GOALS, { saving_for: 'self', persona: 'workers', occupation: 'salaried' }).map((g) => g.id);
  assert.ok(workerIds.includes('tax') && workerIds.includes('wealth') && workerIds.includes('retirement') && workerIds.includes('health') && workerIds.includes('emergency') && workerIds.includes('housing'));
  assert.ok(!workerIds.includes('education') && !workerIds.includes('marriage'));

  const unemployedIds = filterCompatibleGoals(ALL_GOALS, { saving_for: 'self', persona: 'unemployed', occupation: 'unemployed' }).map((g) => g.id);
  assert.ok(unemployedIds.includes('employment') && unemployedIds.includes('education') && unemployedIds.includes('business'));
  assert.ok(!unemployedIds.includes('tax') && !unemployedIds.includes('retirement') && !unemployedIds.includes('marriage'));

  const childGoals = filterCompatibleGoals(ALL_GOALS, { saving_for: 'minor', persona: 'school_child', child_age: 6 });
  const childIds = childGoals.map((g) => g.id);
  assert.deepEqual(childIds, ['education', 'emergency', 'marriage', 'wealth', 'health']);
  assert.equal(childGoals.find((g) => g.id === 'marriage')?.name, 'Future Financial Security');
  assert.equal(childGoals.find((g) => g.id === 'health')?.name, 'Child Healthcare & Nutrition');
});

test('Primary Goal is never duplicated in Other Goals and beneficiary switches keep only compatible state', () => {
  const minorProfile = { saving_for: 'minor', persona: 'school_child', child_age: 6 };
  const otherForEdu = filterCompatibleOtherGoals(ALL_GOALS, 'education', minorProfile).map((g) => g.id);
  assert.ok(!otherForEdu.includes('education'));
  assert.ok(otherForEdu.includes('health'));
  assert.ok(otherForEdu.includes('marriage'));

  // Switching Minor -> Adult Working Professional drops incompatible 'marriage' while preserving compatible 'health'
  const workerProfile = { saving_for: 'self', persona: 'workers', occupation: 'salaried' };
  const reconciled = reconcileGoalsForProfile(
    { primaryGoal: 'marriage', otherGoals: ['health', 'education'] },
    workerProfile
  );
  assert.equal(reconciled.primaryGoal, '');
  assert.deepEqual(reconciled.otherGoals, ['health']);
  assert.deepEqual(reconciled.removedGoals, ['marriage', 'education']);
});

test('Myself (Young Adult) Primary Goal & Other Goals selection, toggling, and switching preserve valid state', () => {
  const youngAdult = { saving_for: 'self', persona: 'young_adults', occupation: 'salaried', age: 25 };
  let state = { primaryGoal: '', otherGoals: [] };

  // 1. Select Wealth as Primary Goal
  state = selectPrimaryGoalState(state, 'wealth', youngAdult);
  assert.equal(state.primaryGoal, 'wealth');
  assert.deepEqual(state.otherGoals, []);

  // 2. Select Emergency Fund as Other Goal
  state = toggleOtherGoalState(state, 'emergency', youngAdult);
  assert.deepEqual(state.otherGoals, ['emergency']);

  // 3. Select another compatible Other Goal (Tax)
  state = toggleOtherGoalState(state, 'tax', youngAdult);
  assert.deepEqual(state.otherGoals, ['emergency', 'tax']);

  // 4. Deselect Emergency Fund
  state = toggleOtherGoalState(state, 'emergency', youngAdult);
  assert.deepEqual(state.otherGoals, ['tax']);

  // Rapid repeated toggle + attempt to duplicate Primary Goal into Other Goals
  state = toggleOtherGoalState(state, 'wealth', youngAdult);
  assert.deepEqual(state.otherGoals, ['tax']);
  state = toggleOtherGoalState(state, 'housing', youngAdult);
  state = toggleOtherGoalState(state, 'housing', youngAdult);
  assert.deepEqual(state.otherGoals, ['tax']);

  // 5. Change Primary Goal to Housing -> keeps valid secondary 'tax', removes 'housing' from available other goals
  state = selectPrimaryGoalState(state, 'housing', youngAdult);
  assert.equal(state.primaryGoal, 'housing');
  assert.deepEqual(state.otherGoals, ['tax']);
  assert.deepEqual(buildGoalStoragePayload(state, youngAdult), {
    goal: 'housing',
    other_goals: ['tax'],
  });

  // Switching Primary Goal to an active Other Goal ('tax') removes duplicate from otherGoals
  state = selectPrimaryGoalState(state, 'tax', youngAdult);
  assert.equal(state.primaryGoal, 'tax');
  assert.deepEqual(state.otherGoals, []);
});

test('Child (School-Age Child) Primary Goal & Other Goals selection, toggling, and switching preserve valid state', () => {
  const schoolChild = { saving_for: 'minor', persona: 'school_child', child_age: 9, has_guardian: true };
  let state = { primaryGoal: '', otherGoals: [] };

  // 1. Select Child Education
  state = selectPrimaryGoalState(state, 'education', schoolChild);
  assert.equal(state.primaryGoal, 'education');
  assert.deepEqual(state.otherGoals, []);

  // 2. Select Future Financial Security ('marriage') as Other Goal
  state = toggleOtherGoalState(state, 'marriage', schoolChild);
  assert.deepEqual(state.otherGoals, ['marriage']);

  // 3. Select Child Healthcare & Nutrition ('health') as another Other Goal
  state = toggleOtherGoalState(state, 'health', schoolChild);
  assert.deepEqual(state, { primaryGoal: 'education', otherGoals: ['marriage', 'health'] });

  // 4. Deselect Future Financial Security
  state = toggleOtherGoalState(state, 'marriage', schoolChild);
  assert.deepEqual(state.otherGoals, ['health']);

  // Incompatible adult goal cannot be selected for Child (including 'son' / 'child' variants)
  const sonVariant = { saving_for: 'son', persona: 'school_child', child_age: 8 };
  const unchanged = selectPrimaryGoalState(state, 'retirement', sonVariant);
  assert.equal(unchanged.primaryGoal, 'education');
  assert.equal(isGoalCompatible('education', sonVariant), true);
  assert.equal(isGoalCompatible('retirement', sonVariant), false);

  // 5. Change Primary Goal to Long-Term Child Wealth -> preserves compatible secondary 'health'
  state = selectPrimaryGoalState(state, 'wealth', schoolChild);
  assert.equal(state.primaryGoal, 'wealth');
  assert.deepEqual(state.otherGoals, ['health']);
  assert.deepEqual(buildGoalStoragePayload(state, schoolChild), {
    goal: 'wealth',
    other_goals: ['health'],
  });

  // Switching Myself -> Child -> Myself keeps only compatible selections across transitions
  const reconciledBackToSelf = reconcileGoalsForProfile(state, {
    saving_for: 'self',
    persona: 'workers',
    occupation: 'salaried',
    age: 34,
  });
  assert.equal(reconciledBackToSelf.primaryGoal, 'wealth');
  assert.deepEqual(reconciledBackToSelf.otherGoals, ['health']);
});
