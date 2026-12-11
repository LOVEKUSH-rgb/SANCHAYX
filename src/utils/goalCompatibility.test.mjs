import test from 'node:test';
import assert from 'node:assert/strict';

import {
  isGoalCompatible,
  filterCompatibleGoals,
  resolvePreservedGoal,
} from './goalCompatibility.js';

const ALL_GOALS = [
  { id: 'education', name: 'Child Education', desc: 'Higher education & college tuition fund' },
  { id: 'retirement', name: 'Retirement & Pension', desc: 'Guaranteed monthly income post age 60' },
  { id: 'emergency', name: 'Emergency Fund', desc: 'High liquidity safety buffer' },
  { id: 'tax', name: 'Tax Saving (80C / 80CCD)', desc: 'Reduce annual tax liability' },
  { id: 'marriage', name: 'Child Marriage', desc: 'Long-term corpus for wedding' },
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
