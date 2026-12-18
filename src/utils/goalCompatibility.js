/**
 * Goal compatibility and label resolution based on Profile beneficiary
 * (`saving_for`), life stage (`persona` / `life_stage`), and `occupation`.
 */

export const ADULT_LIFE_STAGES = [
  {
    id: 'students',
    title: 'Students',
    subtitle: 'School, college, higher studies & skill grants',
  },
  {
    id: 'young_adults',
    title: 'Young Adults',
    subtitle: 'Early career, business, wealth & financial independence',
  },
  {
    id: 'workers',
    title: 'Working Professionals & MSME',
    subtitle: 'Tax planning, wealth, retirement & family security',
  },
  {
    id: 'unemployed',
    title: 'Unemployed / Job Seekers',
    subtitle: 'Skill training, employment programmes & self-employment',
  },
  {
    id: 'parents',
    title: 'Parents / Guardians',
    subtitle: 'Family wealth, protection & household planning',
  },
  {
    id: 'women',
    title: 'Women & Homemakers',
    subtitle: 'Independent financial security, savings & SHGs',
  },
  {
    id: 'seniors',
    title: 'Senior Citizens',
    subtitle: 'Stable pension, health protection & senior safety',
  },
  {
    id: 'rural',
    title: 'Farmers & Rural Producers',
    subtitle: 'Agriculture support, crop security & rural livelihood',
  },
];

export const MINOR_LIFE_STAGES = [
  {
    id: 'early_childhood',
    title: 'Early Childhood (0–5 yrs)',
    subtitle: 'Girl child savings, nutrition & early foundation',
  },
  {
    id: 'school_child',
    title: 'School-Age Child (6–14 yrs)',
    subtitle: 'School entitlements, child health & long-term education corpus',
  },
  {
    id: 'teen_student',
    title: 'Adolescent / High School (15–17 yrs)',
    subtitle: 'Scholarships, skill readiness & higher-education planning',
  },
];

const ADULT_LIFE_STAGE_IDS = new Set(ADULT_LIFE_STAGES.map((s) => s.id));
const MINOR_LIFE_STAGE_IDS = new Set(MINOR_LIFE_STAGES.map((s) => s.id));

export function isMinorBeneficiary(savingFor) {
  const val = String(savingFor || 'self').trim().toLowerCase();
  return ['minor', 'children', 'daughter', 'son', 'child'].includes(val);
}

export function getDefaultLifeStageForBeneficiary(savingFor, childAge = 6) {
  if (!isMinorBeneficiary(savingFor)) return 'workers';

  const ageNum = Number(childAge);

  if (!Number.isNaN(ageNum) && childAge !== '' && childAge !== null && childAge !== undefined) {
    if (ageNum <= 5) return 'early_childhood';
    if (ageNum >= 15) return 'teen_student';
  }

  return 'school_child';
}

export function isValidLifeStageForBeneficiary(lifeStageId, savingFor) {
  const id = String(lifeStageId || '').trim().toLowerCase();

  return isMinorBeneficiary(savingFor)
    ? MINOR_LIFE_STAGE_IDS.has(id)
    : ADULT_LIFE_STAGE_IDS.has(id);
}

export function getLifeStagesForBeneficiary(savingFor) {
  return isMinorBeneficiary(savingFor) ? MINOR_LIFE_STAGES : ADULT_LIFE_STAGES;
}

export function resolveLifeStageForBeneficiary(lifeStageId, savingFor, childAge = 6) {
  const id = String(lifeStageId || '').trim().toLowerCase();

  if (isValidLifeStageForBeneficiary(id, savingFor)) {
    return id;
  }

  return getDefaultLifeStageForBeneficiary(savingFor, childAge);
}

export function getLifeStageOption(lifeStageId, savingFor = 'self') {
  const id = String(lifeStageId || '').trim().toLowerCase();
  const preferredList = getLifeStagesForBeneficiary(savingFor);

  return (
    preferredList.find((s) => s.id === id)
    || MINOR_LIFE_STAGES.find((s) => s.id === id)
    || ADULT_LIFE_STAGES.find((s) => s.id === id)
    || null
  );
}

export function resolveInitialProfileSelections({ urlPersona = null, savedProfile = {} } = {}) {
  const safeSaved = savedProfile && typeof savedProfile === 'object' ? savedProfile : {};
  const cleanUrl = urlPersona ? String(urlPersona).trim().toLowerCase() : null;
  const savedSavingForRaw = safeSaved.saving_for || safeSaved.savingFor;
  const savedPersonaRaw = String(safeSaved.persona || safeSaved.life_stage || '').trim().toLowerCase();

  let savingFor = 'self';

  if (cleanUrl) {
    if (MINOR_LIFE_STAGE_IDS.has(cleanUrl)) {
      savingFor = 'minor';
    } else if (ADULT_LIFE_STAGE_IDS.has(cleanUrl)) {
      savingFor = 'self';
    }
  } else if (savedSavingForRaw) {
    savingFor = isMinorBeneficiary(savedSavingForRaw) ? 'minor' : 'self';
  }

  const childAge = (
    safeSaved.child_age !== undefined && safeSaved.child_age !== null && safeSaved.child_age !== ''
      ? Number(safeSaved.child_age)
      : 6
  );

  const hasGuardian = safeSaved.has_guardian !== undefined
    ? Boolean(safeSaved.has_guardian)
    : true;

  const adultPersona = cleanUrl && ADULT_LIFE_STAGE_IDS.has(cleanUrl)
    ? cleanUrl
    : resolveLifeStageForBeneficiary(savedPersonaRaw, 'self', childAge);

  const minorPersona = cleanUrl && MINOR_LIFE_STAGE_IDS.has(cleanUrl)
    ? cleanUrl
    : resolveLifeStageForBeneficiary(savedPersonaRaw, 'minor', childAge);

  const selectedPersona = isMinorBeneficiary(savingFor) ? minorPersona : adultPersona;

  return {
    savingFor,
    selectedPersona,
    adultPersona,
    minorPersona,
    childAge,
    hasGuardian,
  };
}

export function transitionBeneficiarySelection({
  currentSavingFor,
  nextSavingFor,
  selectedPersona,
  adultPersona,
  minorPersona,
  childAge = 6,
}) {
  const normalizedCurrent = isMinorBeneficiary(currentSavingFor) ? 'minor' : 'self';
  const normalizedNext = isMinorBeneficiary(nextSavingFor) ? 'minor' : 'self';

  const safeAdult = isValidLifeStageForBeneficiary(adultPersona, 'self')
    ? adultPersona
    : resolveLifeStageForBeneficiary(
      normalizedCurrent === 'self' ? selectedPersona : '',
      'self',
      childAge
    );

  const safeMinor = isValidLifeStageForBeneficiary(minorPersona, 'minor')
    ? minorPersona
    : resolveLifeStageForBeneficiary(
      normalizedCurrent === 'minor' ? selectedPersona : '',
      'minor',
      childAge
    );

  if (normalizedCurrent === normalizedNext) {
    return {
      savingFor: normalizedNext,
      adultPersona: safeAdult,
      minorPersona: safeMinor,
      selectedPersona: resolveLifeStageForBeneficiary(selectedPersona, normalizedNext, childAge),
    };
  }

  const updatedAdult = normalizedCurrent === 'self' && isValidLifeStageForBeneficiary(selectedPersona, 'self')
    ? selectedPersona
    : safeAdult;

  const updatedMinor = normalizedCurrent === 'minor' && isValidLifeStageForBeneficiary(selectedPersona, 'minor')
    ? selectedPersona
    : safeMinor;

  return {
    savingFor: normalizedNext,
    adultPersona: updatedAdult,
    minorPersona: updatedMinor,
    selectedPersona: normalizedNext === 'minor' ? updatedMinor : updatedAdult,
  };
}

const MINOR_ALLOWED_GOALS = new Set([
  'education',
  'marriage',
  'wealth',
  'health',
  'emergency',
]);

const PERSONA_SELF_GOALS = {
  students: ['education', 'employment', 'wealth', 'health', 'emergency', 'business'],
  young_adults: ['wealth', 'employment', 'business', 'education', 'health', 'emergency', 'tax', 'housing'],

  // Education is also available to working professionals.
  workers: ['wealth', 'education', 'tax', 'retirement', 'health', 'emergency', 'housing', 'business'],

  unemployed: ['employment', 'education', 'business', 'health', 'emergency', 'wealth'],
  parents: ['wealth', 'retirement', 'emergency', 'tax', 'health', 'housing', 'business'],
  women: ['wealth', 'business', 'emergency', 'health', 'retirement', 'tax', 'housing'],
  seniors: ['retirement', 'health', 'wealth', 'emergency', 'tax', 'housing'],
  rural: ['farming', 'business', 'employment', 'retirement', 'health', 'housing', 'emergency', 'wealth'],
};

const DEFAULT_SELF_GOALS = [
  'retirement',
  'health',
  'wealth',
  'emergency',
  'tax',
  'housing',
  'business',
];

export function getSuggestedOccupationForLifeStage(lifeStageId, currentOccupation = 'salaried') {
  const stage = String(lifeStageId || '').trim().toLowerCase();

  if (stage === 'students') return 'student';
  if (stage === 'unemployed') return 'unemployed';
  if (stage === 'rural') return 'farmer';
  if (stage === 'seniors') return 'retired';

  if (stage === 'women') {
    return currentOccupation === 'business' ? 'business' : 'homemaker';
  }

  if (stage === 'young_adults') {
    return ['student', 'unemployed', 'business', 'salaried'].includes(
      String(currentOccupation || '').toLowerCase()
    )
      ? currentOccupation
      : 'salaried';
  }

  return 'salaried';
}

export function getSavingFor(profile) {
  if (!profile || typeof profile !== 'object') return 'self';
  return profile.saving_for || profile.savingFor || 'self';
}

export function getPersona(profile) {
  if (!profile || typeof profile !== 'object') return '';

  const savingFor = getSavingFor(profile);
  const raw = String(profile.persona || profile.life_stage || '').trim().toLowerCase();

  if (!raw) return '';

  if (isMinorBeneficiary(savingFor)) {
    return isValidLifeStageForBeneficiary(raw, 'minor')
      ? raw
      : getDefaultLifeStageForBeneficiary('minor', profile.child_age);
  }

  return isValidLifeStageForBeneficiary(raw, 'self') ? raw : 'workers';
}

export function isGoalCompatible(goalId, profile) {
  if (!goalId) return false;

  const savingFor = getSavingFor(profile);
  const persona = getPersona(profile);
  const occupation = String(profile?.occupation || '').trim().toLowerCase();

  if (isMinorBeneficiary(savingFor)) {
    return MINOR_ALLOWED_GOALS.has(goalId);
  }

  // Child-specific marriage goal is never applicable when saving for oneself.
  if (goalId === 'marriage') {
    return false;
  }

  // Education / Skill Growth:
  // - Students can pursue education and skill funding.
  // - Young adults can pursue higher studies and certifications.
  // - Working professionals can pursue further education and upskilling.
  // - Unemployed learners can pursue training and education.
  // - Senior citizens cannot see this as a general adult goal.
  //
  // A salaried occupation must not be treated as student-only education
  // merely because the selected persona is "students".
  if (goalId === 'education') {
    const isSalariedOcc = [
      'salaried',
      'private',
      'employee',
      'corporate',
      'formal',
    ].some((w) => occupation.includes(w));

    const isRetiredOcc = ['retired', 'senior'].some(
      (w) => occupation.includes(w)
    );

    return (
      occupation === 'student'
      || occupation === 'unemployed'
      || (persona === 'students' && !isSalariedOcc && !isRetiredOcc)
      || (persona === 'young_adults' && !isRetiredOcc)
      || (persona === 'workers' && !isRetiredOcc)
    );
  }

  const allowed = new Set(PERSONA_SELF_GOALS[persona] || DEFAULT_SELF_GOALS);

  if (occupation === 'farmer') allowed.add('farming');
  if (occupation === 'business') allowed.add('business');

  if (occupation === 'student' || occupation === 'unemployed') {
    allowed.add('education');
    allowed.add('employment');
  }

  return allowed.has(goalId);
}

export function filterCompatibleGoals(goals, profile) {
  if (!Array.isArray(goals)) return [];

  return goals
    .filter((g) => isGoalCompatible(g.id, profile))
    .map((g) => resolveGoalForProfile(g, profile));
}

export function filterCompatibleOtherGoals(goals, primaryGoalId, profile) {
  const safePrimary = String(primaryGoalId || '').trim().toLowerCase();

  return filterCompatibleGoals(goals, profile).filter((g) => g.id !== safePrimary);
}

export function resolveGoalForProfile(goalItem, profile) {
  if (!goalItem) return goalItem;

  const savingFor = getSavingFor(profile);
  const persona = getPersona(profile);
  const isMinor = isMinorBeneficiary(savingFor);

  if (goalItem.id === 'education') {
    if (isMinor) {
      return {
        ...goalItem,
        name: 'Child Education',
        desc: 'School support, scholarships & child education savings corpus',
      };
    }

    return {
      ...goalItem,
      name: 'Education & Skill Growth',
      desc: persona === 'young_adults' || persona === 'workers'
        ? 'Higher education, scholarships, loans & professional certifications'
        : 'Scholarships, higher education & skill certification funding',
    };
  }

  if (goalItem.id === 'marriage' && isMinor) {
    return {
      ...goalItem,
      name: 'Future Financial Security',
      desc: 'Lawful long-term corpus matured after legal adulthood (Age 18/21+)',
    };
  }

  if (goalItem.id === 'health' && isMinor) {
    return {
      ...goalItem,
      name: 'Child Healthcare & Nutrition',
      desc: 'Child health screening, nutrition programmes & hospital protection',
    };
  }

  if (goalItem.id === 'employment') {
    if (persona === 'unemployed') {
      return {
        ...goalItem,
        name: 'Employment & Govt Training',
        desc: 'Job-seeker training programmes, skill certification & placement support',
      };
    }

    return {
      ...goalItem,
      name: persona === 'young_adults'
        ? 'Career & Skill Development'
        : 'Skill Development & Training',
      desc: 'Certified vocational training, apprenticeship & career readiness',
    };
  }

  if (goalItem.id === 'wealth' && persona === 'workers') {
    return {
      ...goalItem,
      name: 'Wealth & Family Financial Security',
      desc: 'Disciplined sovereign wealth creation & household financial stability',
    };
  }

  if (goalItem.id === 'wealth' && isMinor) {
    return {
      ...goalItem,
      name: 'Long-Term Child Wealth',
      desc: 'Long-term sovereign compound growth held via parent/guardian',
    };
  }

  return goalItem;
}

export function resolvePreservedGoal(savedGoalId, profile) {
  if (!savedGoalId) return '';
  return isGoalCompatible(savedGoalId, profile) ? savedGoalId : '';
}

export function reconcileGoalsForProfile({ primaryGoal = '', otherGoals = [] } = {}, profile) {
  const safePrimary = String(primaryGoal || '').trim().toLowerCase();

  const safeOtherList = Array.isArray(otherGoals)
    ? [...new Set(otherGoals.map((g) => String(g || '').trim().toLowerCase()).filter(Boolean))]
    : [];

  const removedGoals = [];
  let nextPrimary = '';

  if (safePrimary) {
    if (isGoalCompatible(safePrimary, profile)) {
      nextPrimary = safePrimary;
    } else {
      removedGoals.push(safePrimary);
    }
  }

  const nextOther = [];

  for (const gId of safeOtherList) {
    if (gId === nextPrimary) continue;

    if (isGoalCompatible(gId, profile)) {
      nextOther.push(gId);
    } else if (!removedGoals.includes(gId)) {
      removedGoals.push(gId);
    }
  }

  return {
    primaryGoal: nextPrimary,
    otherGoals: nextOther,
    removedGoals,
  };
}

/**
 * Select a Primary Goal while removing it from secondary selections and
 * preserving all other compatible secondary goals in one atomic update.
 */
export function selectPrimaryGoalState(selectionState = {}, goalId, profile) {
  const normalizedId = String(goalId || '').trim().toLowerCase();
  const prevPrimary = String(selectionState?.primaryGoal || '').trim().toLowerCase();

  const prevOther = Array.isArray(selectionState?.otherGoals)
    ? selectionState.otherGoals
    : [];

  if (!normalizedId || !isGoalCompatible(normalizedId, profile)) {
    return {
      primaryGoal: prevPrimary,
      otherGoals: [...new Set(
        prevOther.map((g) => String(g || '').trim().toLowerCase()).filter(Boolean)
      )],
    };
  }

  const nextOther = [];

  for (const rawId of prevOther) {
    const id = String(rawId || '').trim().toLowerCase();

    if (!id || id === normalizedId) continue;

    if (isGoalCompatible(id, profile) && !nextOther.includes(id)) {
      nextOther.push(id);
    }
  }

  return {
    primaryGoal: normalizedId,
    otherGoals: nextOther,
  };
}

/**
 * Toggle a compatible secondary goal without ever duplicating or mutating
 * the active Primary Goal.
 */
export function toggleOtherGoalState(selectionState = {}, goalId, profile) {
  const normalizedId = String(goalId || '').trim().toLowerCase();
  const currentPrimary = String(selectionState?.primaryGoal || '').trim().toLowerCase();

  const prevOther = Array.isArray(selectionState?.otherGoals)
    ? [...new Set(
      selectionState.otherGoals.map((g) => String(g || '').trim().toLowerCase()).filter(Boolean)
    )]
    : [];

  if (
    !normalizedId
    || normalizedId === currentPrimary
    || !isGoalCompatible(normalizedId, profile)
  ) {
    return {
      primaryGoal: currentPrimary,
      otherGoals: prevOther.filter(
        (id) => id !== currentPrimary && isGoalCompatible(id, profile)
      ),
    };
  }

  const cleanOther = prevOther.filter(
    (id) => id !== currentPrimary && isGoalCompatible(id, profile)
  );

  const nextOther = cleanOther.includes(normalizedId)
    ? cleanOther.filter((id) => id !== normalizedId)
    : [...cleanOther, normalizedId];

  return {
    primaryGoal: currentPrimary,
    otherGoals: nextOther,
  };
}

/**
 * Build the sanitized sessionStorage payload for `sanchay_goal`.
 */
export function buildGoalStoragePayload(selectionState = {}, profile) {
  const reconciled = reconcileGoalsForProfile(
    {
      primaryGoal: selectionState?.primaryGoal || '',
      otherGoals: selectionState?.otherGoals || [],
    },
    profile
  );

  return {
    goal: reconciled.primaryGoal,
    other_goals: reconciled.otherGoals,
  };
}