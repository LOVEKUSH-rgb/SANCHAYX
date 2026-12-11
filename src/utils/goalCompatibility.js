/**
 * Goal compatibility and label resolution based on Profile beneficiary (`saving_for`),
 * life stage (`persona` / `life_stage`), and `occupation`.
 */

const MINOR_ALLOWED_GOALS = new Set([
  'education',
  'marriage',
  'wealth',
  'tax',
  'health',
  'emergency',
]);

const PERSONA_SELF_GOALS = {
  parents: ['wealth', 'retirement', 'emergency', 'tax', 'health', 'housing', 'business'],
  students: ['education', 'emergency', 'wealth', 'business', 'health', 'tax', 'housing', 'retirement'],
  workers: ['wealth', 'tax', 'retirement', 'business', 'emergency', 'health', 'housing'],
  women: ['wealth', 'business', 'emergency', 'health', 'retirement', 'tax', 'housing'],
  seniors: ['retirement', 'health', 'wealth', 'emergency', 'tax', 'housing'],
  rural: ['farming', 'business', 'retirement', 'health', 'housing', 'emergency', 'wealth', 'tax'],
};

const DEFAULT_SELF_GOALS = ['retirement', 'health', 'wealth', 'emergency', 'tax', 'housing', 'business'];

export function getSavingFor(profile) {
  if (!profile || typeof profile !== 'object') return 'self';
  return profile.saving_for || profile.savingFor || 'self';
}

export function getPersona(profile) {
  if (!profile || typeof profile !== 'object') return '';
  return String(profile.persona || profile.life_stage || '').trim().toLowerCase();
}

export function isGoalCompatible(goalId, profile) {
  if (!goalId) return false;
  const savingFor = getSavingFor(profile);
  const persona = getPersona(profile);
  const occupation = String(profile?.occupation || '').trim().toLowerCase();

  if (savingFor === 'minor') {
    return MINOR_ALLOWED_GOALS.has(goalId);
  }

  // Child-specific marriage goal is never applicable when saving for oneself
  if (goalId === 'marriage') {
    return false;
  }

  // Education / Skill Growth goal for self is applicable for students or unemployed youth
  if (goalId === 'education') {
    return persona === 'students' || occupation === 'student' || occupation === 'unemployed';
  }

  const allowed = new Set(PERSONA_SELF_GOALS[persona] || DEFAULT_SELF_GOALS);
  if (occupation === 'farmer') allowed.add('farming');
  if (occupation === 'business') allowed.add('business');
  if (occupation === 'student' || occupation === 'unemployed') allowed.add('education');

  return allowed.has(goalId);
}

export function filterCompatibleGoals(goals, profile) {
  if (!Array.isArray(goals)) return [];
  return goals
    .filter((g) => isGoalCompatible(g.id, profile))
    .map((g) => resolveGoalForProfile(g, profile));
}

export function resolveGoalForProfile(goalItem, profile) {
  if (!goalItem) return goalItem;
  const savingFor = getSavingFor(profile);
  if (goalItem.id === 'education' && savingFor !== 'minor') {
    return {
      ...goalItem,
      name: 'Education & Skill Growth',
      desc: 'Scholarships, higher education & skill certification funding',
    };
  }
  return goalItem;
}

export function resolvePreservedGoal(savedGoalId, profile) {
  if (!savedGoalId) return '';
  return isGoalCompatible(savedGoalId, profile) ? savedGoalId : '';
}
