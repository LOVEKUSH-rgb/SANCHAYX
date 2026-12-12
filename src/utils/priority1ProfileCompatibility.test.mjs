import test from 'node:test';
import assert from 'node:assert/strict';

import {
  isGoalCompatible,
  resolvePreservedGoal,
  resolveGoalForProfile,
  filterCompatibleGoals,
  getLifeStagesForBeneficiary,
  resolveInitialProfileSelections,
  transitionBeneficiarySelection,
  resolveLifeStageForBeneficiary,
  getLifeStageOption,
  getPersona,
} from './goalCompatibility.js';

const SAMPLE_GOALS = [
  { id: 'wealth', name: 'Long-term Wealth Creation', desc: 'Build capital' },
  { id: 'retirement', name: 'Retirement & Pension', desc: 'Post-retirement income' },
  { id: 'education', name: 'Child Education', desc: 'Higher education & college tuition fund' },
  { id: 'marriage', name: 'Child Marriage', desc: 'Milestone corpus' },
  { id: 'health', name: 'Health & Medical', desc: 'Health cover' },
];

test('Parents -> Myself adult salaried never shows Child Education or Marriage', () => {
  const profile = {
    persona: 'parents',
    life_stage: 'parents',
    saving_for: 'self',
    age: 32,
    occupation: 'salaried',
  };

  assert.equal(isGoalCompatible('education', profile), false);
  assert.equal(isGoalCompatible('marriage', profile), false);
  assert.equal(resolvePreservedGoal('education', profile), '');
  assert.equal(resolvePreservedGoal('retirement', profile), 'retirement');

  const filteredIds = filterCompatibleGoals(SAMPLE_GOALS, profile).map((g) => g.id);
  assert.ok(!filteredIds.includes('education'));
  assert.ok(!filteredIds.includes('marriage'));
  assert.ok(filteredIds.includes('wealth'));
  assert.ok(filteredIds.includes('retirement'));
});

test('Students persona with salaried occupation cannot masquerade as student self-education', () => {
  const staleSalaried = {
    persona: 'students',
    saving_for: 'self',
    age: 32,
    occupation: 'salaried',
  };
  assert.equal(isGoalCompatible('education', staleSalaried), false);

  const genuineStudent = {
    persona: 'students',
    saving_for: 'self',
    age: 20,
    occupation: 'student',
  };
  assert.equal(isGoalCompatible('education', genuineStudent), true);
  assert.equal(resolveGoalForProfile(SAMPLE_GOALS[2], genuineStudent).name, 'Education & Skill Growth');
});

test('Child / Dependent Minor preserves Child Education and Child Marriage', () => {
  const minorProfile = {
    persona: 'parents',
    saving_for: 'minor',
    age: 35,
    child_age: 6,
    has_guardian: true,
    occupation: 'salaried',
  };
  assert.equal(isGoalCompatible('education', minorProfile), true);
  assert.equal(isGoalCompatible('marriage', minorProfile), true);
  assert.equal(resolvePreservedGoal('education', minorProfile), 'education');
  assert.equal(resolveGoalForProfile(SAMPLE_GOALS[2], minorProfile).name, 'Child Education');
});

test('Unemployed adult retains adult Education & Skill Growth compatibility', () => {
  const unemployedAdult = {
    persona: 'workers',
    saving_for: 'self',
    age: 26,
    occupation: 'unemployed',
  };
  assert.equal(isGoalCompatible('education', unemployedAdult), true);
  assert.equal(isGoalCompatible('marriage', unemployedAdult), false);
});

test('Myself and Child / Dependent Minor expose distinct beneficiary-dependent life stages', () => {
  const selfIds = getLifeStagesForBeneficiary('self').map((s) => s.id);
  const minorIds = getLifeStagesForBeneficiary('minor').map((s) => s.id);

  assert.deepEqual(selfIds, ['students', 'young_adults', 'workers', 'unemployed', 'parents', 'women', 'seniors', 'rural']);
  assert.deepEqual(minorIds, ['early_childhood', 'school_child', 'teen_student']);
  assert.ok(!minorIds.includes('workers'));
  assert.ok(!minorIds.includes('seniors'));
  assert.ok(!minorIds.includes('rural'));
  assert.ok(!minorIds.includes('parents'));
});

test('Switching Myself -> Child -> Myself updates life stage without losing valid adult or minor state', () => {
  const step1 = transitionBeneficiarySelection({
    currentSavingFor: 'self',
    nextSavingFor: 'minor',
    selectedPersona: 'seniors',
    adultPersona: 'seniors',
    minorPersona: 'school_child',
    childAge: 6,
  });
  assert.equal(step1.savingFor, 'minor');
  assert.equal(step1.selectedPersona, 'school_child');
  assert.equal(step1.adultPersona, 'seniors');

  // Switching back Child -> Myself restores adult choice without retaining child stage
  const step2 = transitionBeneficiarySelection({
    currentSavingFor: step1.savingFor,
    nextSavingFor: 'self',
    selectedPersona: 'early_childhood',
    adultPersona: step1.adultPersona,
    minorPersona: 'early_childhood',
    childAge: 4,
  });
  assert.equal(step2.savingFor, 'self');
  assert.equal(step2.selectedPersona, 'seniors');
  assert.equal(step2.minorPersona, 'early_childhood');

  // Repeated same-beneficiary clicks remain idempotent
  const repeatSelf = transitionBeneficiarySelection({
    currentSavingFor: step2.savingFor,
    nextSavingFor: 'self',
    selectedPersona: step2.selectedPersona,
    adultPersona: step2.adultPersona,
    minorPersona: step2.minorPersona,
    childAge: 4,
  });
  assert.equal(repeatSelf.savingFor, 'self');
  assert.equal(repeatSelf.selectedPersona, 'seniors');
});

test('URL params and persisted session data normalize life stages safely for each beneficiary', () => {
  // Parents URL stays adult/family context by default
  const parentsUrl = resolveInitialProfileSelections({ urlPersona: 'parents', savedProfile: {} });
  assert.equal(parentsUrl.savingFor, 'self');
  assert.equal(parentsUrl.selectedPersona, 'parents');

  // Minor life-stage URL switches cleanly into minor beneficiary mode
  const minorUrl = resolveInitialProfileSelections({ urlPersona: 'early_childhood', savedProfile: {} });
  assert.equal(minorUrl.savingFor, 'minor');
  assert.equal(minorUrl.selectedPersona, 'early_childhood');

  // Persisted minor profile carrying an adult life stage (legacy/stale) normalizes to age-appropriate minor stage
  const staleMinor = resolveInitialProfileSelections({
    urlPersona: null,
    savedProfile: { saving_for: 'minor', persona: 'workers', child_age: 16, has_guardian: true },
  });
  assert.equal(staleMinor.savingFor, 'minor');
  assert.equal(staleMinor.selectedPersona, 'teen_student');
  assert.equal(staleMinor.adultPersona, 'workers');

  // Persisted minor profile with child_age 4 resolves GoalPage label cleanly without showing adult occupation/stage
  assert.equal(
    getPersona({ saving_for: 'minor', persona: 'seniors', child_age: 4 }),
    'early_childhood'
  );
  assert.equal(
    getLifeStageOption('early_childhood', 'minor')?.title,
    'Early Childhood (0–5 yrs)'
  );
  assert.equal(
    resolveLifeStageForBeneficiary('teen_student', 'self'),
    'workers'
  );
});
