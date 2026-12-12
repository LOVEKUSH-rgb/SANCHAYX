/**
 * Preferences configuration & isolated per-(beneficiary, lifeStage, goal) persistence.
 * Connects Step 1 (Beneficiary + Life Stage), Step 2 (Primary + Other Goals), and Step 3 (Preferences).
 */

import { isMinorBeneficiary, getSavingFor, getPersona, getLifeStageOption } from './goalCompatibility.js';

export function buildGoalPreferenceKey(goalId, profile = {}) {
  const safeGoal = String(goalId || 'wealth').trim().toLowerCase() || 'wealth';
  const scope = isMinorBeneficiary(getSavingFor(profile)) ? 'minor' : 'self';
  const persona = getPersona(profile) || (scope === 'minor' ? 'school_child' : 'workers');
  return `${scope}:${persona}:${safeGoal}`;
}

function suggestEducationStage(childAge) {
  const n = Number(childAge);
  if (Number.isNaN(n) || childAge === null || childAge === undefined || childAge === '') {
    return 'primary_middle';
  }
  if (n <= 5) return 'pre_school';
  if (n <= 14) return 'primary_middle';
  return 'high_school';
}

function suggestAdultStudentStage(age) {
  const n = Number(age);
  if (!Number.isNaN(n) && n > 0) {
    if (n <= 18) return 'high_school';
    if (n <= 22) return 'undergraduate';
    return 'postgraduate_research';
  }
  return 'undergraduate';
}

export function buildProfileContextSummary(profile = {}, goalId = 'wealth', otherGoals = []) {
  const isMinor = isMinorBeneficiary(getSavingFor(profile));
  const persona = getPersona(profile) || (isMinor ? 'school_child' : 'workers');
  const stageOpt = getLifeStageOption(persona, isMinor ? 'minor' : 'self');
  const items = [
    { label: 'Planning For', value: isMinor ? 'Child / Dependent Minor' : 'Myself' },
  ];
  if (stageOpt?.title) {
    items.push({ label: 'Life Stage', value: stageOpt.title });
  }
  if (isMinor && profile?.child_age !== null && profile?.child_age !== undefined) {
    items.push({ label: 'Child Age', value: `${profile.child_age} yrs` });
  } else if (!isMinor && profile?.age !== null && profile?.age !== undefined) {
    items.push({ label: 'Age', value: `${profile.age} yrs` });
  }
  if (profile?.state) {
    items.push({ label: 'State / UT', value: profile.state });
  } else {
    items.push({ label: 'State / UT', value: 'All India / Central' });
  }
  if (profile?.annual_income !== null && profile?.annual_income !== undefined) {
    items.push({
      label: 'Household Income',
      value: `₹${Number(profile.annual_income).toLocaleString('en-IN')}/yr`,
    });
  }
  if (Array.isArray(otherGoals) && otherGoals.length > 0) {
    items.push({
      label: 'Other Goals',
      value: otherGoals.map((g) => String(g).replace(/_/g, ' ')).join(', '),
    });
  }
  return items;
}

function getOtherGoalPreferenceFields(otherGoals = [], primaryExtraKeys = new Set(), isMinor = false, persona = 'workers') {
  const fields = [];
  const addedKeys = new Set(primaryExtraKeys);

  for (const rawOther of otherGoals) {
    const og = String(rawOther || '').trim().toLowerCase();
    if (!og) continue;

    if (og === 'tax' && !isMinor && !addedKeys.has('taxRegime')) {
      addedKeys.add('taxRegime');
      fields.push({
        key: 'taxRegime',
        forGoal: 'tax',
        label: 'Secondary Goal (Tax): Applicable Income Tax Regime',
        type: 'select',
        defaultValue: 'unsure',
        options: [
          { value: 'old_regime', label: 'Old Tax Regime (Section 80C eligible instruments)' },
          { value: 'new_regime', label: 'New Tax Regime' },
          { value: 'unsure', label: 'Not sure / show general statutory rules' },
        ],
      });
    } else if (og === 'health' && !addedKeys.has('existingHealthCover')) {
      addedKeys.add('existingHealthCover');
      fields.push({
        key: 'existingHealthCover',
        forGoal: 'health',
        label: isMinor
          ? 'Secondary Goal (Child Health): Existing Household Cover'
          : 'Secondary Goal (Health): Existing Health Insurance Cover',
        type: 'select',
        defaultValue: 'none',
        options: [
          { value: 'none', label: 'No existing insurance / cover' },
          { value: 'pmjay_ration_card', label: 'Ayushman Bharat / State Health Card / BPL' },
          { value: 'family_floater', label: 'Family Health Floater' },
          { value: 'employer_esic', label: 'Employer / ESIC / CGHS Cover' },
        ],
      });
    } else if (og === 'employment' && !isMinor && !addedKeys.has('skillInterestTrack')) {
      addedKeys.add('skillInterestTrack');
      fields.push({
        key: 'skillInterestTrack',
        forGoal: 'employment',
        label: 'Secondary Goal (Skill / Career): Preferred Focus',
        type: 'select',
        defaultValue: 'industry_skill_cert',
        options: [
          { value: 'industry_skill_cert', label: 'Government Skill Certification (PMKVY / NSDC)' },
          { value: 'apprenticeship_placement', label: 'Apprenticeship / Job Placement Support' },
          { value: 'self_employment_prep', label: 'Self-Employment & Micro-Enterprise Training' },
        ],
      });
    } else if (og === 'business' && !isMinor && !addedKeys.has('businessStage')) {
      addedKeys.add('businessStage');
      fields.push({
        key: 'businessStage',
        forGoal: 'business',
        label: 'Secondary Goal (Business): Enterprise Stage',
        type: 'select',
        defaultValue: 'new_idea',
        options: [
          { value: 'new_idea', label: 'New Micro-Enterprise / Startup Idea' },
          { value: 'existing_msme', label: 'Existing Small Business / Artisan Expansion' },
        ],
      });
    } else if (og === 'housing' && !isMinor && !addedKeys.has('firstTimeHomeBuyer')) {
      addedKeys.add('firstTimeHomeBuyer');
      fields.push({
        key: 'firstTimeHomeBuyer',
        forGoal: 'housing',
        label: 'Secondary Goal (Housing): Current Home Ownership',
        type: 'select',
        defaultValue: 'no_pucca_house',
        options: [
          { value: 'no_pucca_house', label: 'No pucca house owned in family (PMAY criteria)' },
          { value: 'upgrade_home_loan', label: 'Looking for home improvement / interest support' },
        ],
      });
    } else if (og === 'education' && !addedKeys.has('educationStage')) {
      addedKeys.add('educationStage');
      fields.push({
        key: 'educationStage',
        forGoal: 'education',
        label: isMinor ? 'Secondary Goal (Child Education): School Stage' : 'Secondary Goal (Education): Study Stage',
        type: 'select',
        defaultValue: isMinor ? 'primary_middle' : (persona === 'students' ? 'undergraduate' : 'professional_cert'),
        options: isMinor
          ? [
              { value: 'pre_school', label: 'Pre-school / Anganwadi (0–5 yrs)' },
              { value: 'primary_middle', label: 'Primary / Middle School (Classes 1–8)' },
              { value: 'high_school', label: 'Secondary / Senior Secondary (Classes 9–12)' },
            ]
          : [
              { value: 'undergraduate', label: 'Undergraduate / Diploma' },
              { value: 'postgraduate_research', label: 'Postgraduate / Research' },
              { value: 'professional_cert', label: 'Skill / Professional Certification' },
            ],
      });
    }
  }

  return fields;
}

export function resolveBeneficiaryAge(profile = {}) {
  const isMinor = isMinorBeneficiary(getSavingFor(profile));
  if (isMinor) {
    const rawChild = profile?.child_age ?? profile?.childAge;
    const parsedChild = Number(rawChild);
    const subjectAge = (rawChild !== null && rawChild !== undefined && rawChild !== '' && !Number.isNaN(parsedChild))
      ? Math.max(0, Math.min(17, parsedChild))
      : 6;
    const rawGuardian = profile?.age;
    const parsedGuardian = Number(rawGuardian);
    const guardianAge = (rawGuardian !== null && rawGuardian !== undefined && rawGuardian !== '' && !Number.isNaN(parsedGuardian))
      ? Math.max(18, Math.min(100, parsedGuardian))
      : null;
    return {
      isMinor: true,
      subjectAge,
      guardianAge,
      ageSource: 'child_age',
    };
  }
  const rawAdult = profile?.age;
  const parsedAdult = Number(rawAdult);
  const subjectAge = (rawAdult !== null && rawAdult !== undefined && rawAdult !== '' && !Number.isNaN(parsedAdult))
    ? Math.max(16, Math.min(100, parsedAdult))
    : 25;
  return {
    isMinor: false,
    subjectAge,
    guardianAge: null,
    ageSource: 'age',
  };
}

function buildCurrencyBand(value, label, description) {
  return {
    id: `budget_${value}`,
    value,
    label,
    description,
  };
}

function buildHorizonBand(value, label, description) {
  return {
    id: `horizon_${value}`,
    value,
    label,
    description,
  };
}

export function getDynamicPreferenceRanges({ goalId = 'wealth', profile = {}, otherGoals = [] } = {}) {
  const safeGoal = String(goalId || 'wealth').trim().toLowerCase() || 'wealth';
  const isMinor = isMinorBeneficiary(getSavingFor(profile));
  const persona = getPersona(profile) || (isMinor ? 'school_child' : 'workers');
  const ageContext = resolveBeneficiaryAge(profile);
  const age = ageContext.subjectAge;
  const isSenior = !isMinor && (persona === 'seniors' || age >= 60);
  const isOlderAdult = !isMinor && !isSenior && age >= 50;
  const isStudent = !isMinor && persona === 'students';
  const isUnemployed = !isMinor && (persona === 'unemployed' || String(profile?.occupation || '').toLowerCase() === 'unemployed');
  const safeOtherGoals = Array.isArray(otherGoals)
    ? [...new Set(otherGoals.map((g) => String(g || '').trim().toLowerCase()).filter((g) => g && g !== safeGoal))]
    : [];

  // 1. Dynamic Budget / Repayment Capacity Configuration
  let budgetConfig;
  if (!isMinor && safeGoal === 'business') {
    const isStarter = isStudent || isUnemployed || persona === 'young_adults' || age < 30;
    const maxCap = isStarter ? 30000 : isSenior ? 50000 : 100000;
    const stepCap = maxCap >= 50000 ? 1000 : 500;
    const defaultCap = isStarter ? 3000 : isSenior ? 5000 : 10000;
    budgetConfig = {
      min: 500,
      max: maxCap,
      step: stepCap,
      defaultValue: defaultCap,
      unit: '₹/month',
      minLabel: '₹500/mo',
      maxLabel: `₹${maxCap.toLocaleString('en-IN')}/mo`,
      label: 'Monthly Business Repayment Capacity',
      explanation: 'Estimated monthly cashflow from operations available for business loan or working-capital repayment — distinct from personal household investments.',
      bands: isStarter
        ? [
            buildCurrencyBand(1000, '₹1,000/mo', 'Micro starter (PM SVANidhi / small MUDRA)'),
            buildCurrencyBand(3000, '₹3,000/mo', 'Early-stage working capital'),
            buildCurrencyBand(10000, '₹10,000/mo', 'Small unit setup (MUDRA Kishore)'),
            buildCurrencyBand(25000, '₹25,000+/mo', 'Growing MSME / PMEGP project'),
          ]
        : [
            buildCurrencyBand(2500, '₹2,500/mo', 'Micro / SHG livelihood unit'),
            buildCurrencyBand(10000, '₹10,000/mo', 'Small business / working capital'),
            buildCurrencyBand(25000, '₹25,000/mo', 'Established MSME expansion (Tarun)'),
            buildCurrencyBand(50000, '₹50,000+/mo', 'Larger enterprise / Stand-Up India'),
          ],
    };
  } else if (!isMinor && (isStudent || isUnemployed) && (safeGoal === 'education' || safeGoal === 'employment')) {
    budgetConfig = {
      min: 0,
      max: 10000,
      step: 250,
      defaultValue: 500,
      unit: '₹/month',
      minLabel: '₹0 (Govt Free)',
      maxLabel: '₹10,000/mo',
      label: safeGoal === 'education' ? 'Optional Monthly Study Savings' : 'Optional Skilling Co-Contribution',
      explanation: 'Government scholarships and PMKVY/DDU-GKY training programmes require ₹0 contribution; set a modest monthly budget only if also comparing savings accounts.',
      bands: [
        buildCurrencyBand(0, '₹0 / Govt Free', 'Scholarships & free training only'),
        buildCurrencyBand(500, '₹500/mo', 'Starter savings alongside study'),
        buildCurrencyBand(2000, '₹2,000/mo', 'Moderate monthly savings'),
        buildCurrencyBand(5000, '₹5,000+/mo', 'Higher study / self-funded reserve'),
      ],
    };
  } else if (safeGoal === 'health' || (isMinor && safeGoal === 'health')) {
    const maxHealth = isMinor ? 10000 : isSenior ? 15000 : 12000;
    budgetConfig = {
      min: 0,
      max: maxHealth,
      step: 250,
      defaultValue: 1000,
      unit: '₹/month',
      minLabel: '₹0 (Public Cover)',
      maxLabel: `₹${maxHealth.toLocaleString('en-IN')}/mo`,
      label: isMinor ? 'Optional Monthly Family Health Buffer' : 'Optional Monthly Health & Protection Budget',
      explanation: 'Public health benefits (PM-JAY, RBSK, state health cards) carry zero monthly premium; low-cost PMSBY/PMJJBY covers cost under ₹500/year.',
      bands: [
        buildCurrencyBand(0, '₹0 / Public Scheme', 'Free govt healthcare eligibility only'),
        buildCurrencyBand(500, '₹500/mo', 'Basic PMSBY/PMJJBY + buffer'),
        buildCurrencyBand(2000, '₹2,000/mo', 'Family health reserve / cover'),
        buildCurrencyBand(5000, '₹5,000+/mo', 'Comprehensive health buffer'),
      ],
    };
  } else if (isMinor) {
    budgetConfig = {
      min: 250,
      max: 50000,
      step: 250,
      defaultValue: 2000,
      unit: '₹/month',
      minLabel: '₹250/mo',
      maxLabel: '₹50,000/mo',
      label: safeGoal === 'education' ? 'Optional Monthly Education Savings Budget' : 'Monthly Child Savings Contribution',
      explanation: safeGoal === 'education'
        ? `Used when comparing child savings plans (SSY starts at ₹250/yr, PPF at ₹500/yr); school entitlements & scholarships require ₹0 for age ${age} yrs.`
        : `Parent/guardian monthly amount set aside for child age ${age} yrs (SSY/PPF statutory tax-exempt cap is ₹12,500/mo or ₹1.5L/yr).`,
      bands: [
        buildCurrencyBand(500, '₹500/mo', 'Starter (₹6,000/yr)'),
        buildCurrencyBand(2000, '₹2,000/mo', 'Steady (₹24,000/yr)'),
        buildCurrencyBand(5000, '₹5,000/mo', 'Balanced (₹60,000/yr)'),
        buildCurrencyBand(12500, '₹12,500/mo', 'Full ₹1.5L/yr SSY/PPF ceiling'),
      ],
    };
  } else if (safeGoal === 'housing') {
    const defaultHousing = isSenior ? 5000 : age < 30 ? 8000 : 15000;
    budgetConfig = {
      min: 1000,
      max: 100000,
      step: 1000,
      defaultValue: defaultHousing,
      unit: '₹/month',
      minLabel: '₹1,000/mo',
      maxLabel: '₹1,00,000/mo',
      label: 'Monthly Housing Savings / EMI Capacity',
      explanation: 'Helps match housing subsidies (PMAY) alongside down-payment accumulation capacity.',
      bands: [
        buildCurrencyBand(3000, '₹3,000/mo', 'PMAY rural/urban starter reserve'),
        buildCurrencyBand(10000, '₹10,000/mo', 'Moderate down-payment saving'),
        buildCurrencyBand(25000, '₹25,000/mo', 'Home loan / construction EMI band'),
        buildCurrencyBand(50000, '₹50,000+/mo', 'Accelerated housing corpus'),
      ],
    };
  } else if (safeGoal === 'farming') {
    budgetConfig = {
      min: 0,
      max: 25000,
      step: 500,
      defaultValue: 1000,
      unit: '₹/month',
      minLabel: '₹0 / Govt Benefit',
      maxLabel: '₹25,000/mo',
      label: 'Optional Monthly Farm Reserve / Pension Contribution',
      explanation: 'Direct income benefits like PM-KISAN need ₹0 contribution; optional savings/pension contributions (e.g., PM-KMY ₹55–₹200/mo) fit modest budgets.',
      bands: [
        buildCurrencyBand(0, '₹0 / Income Support', 'PM-KISAN & crop cover only'),
        buildCurrencyBand(500, '₹500/mo', 'PM-KMY pension + basic savings'),
        buildCurrencyBand(2000, '₹2,000/mo', 'Seasonal input reserve'),
        buildCurrencyBand(5000, '₹5,000+/mo', 'Farm asset / long-term reserve'),
      ],
    };
  } else if (isSenior) {
    budgetConfig = {
      min: 500,
      max: 50000,
      step: 500,
      defaultValue: 5000,
      unit: '₹/month',
      minLabel: '₹500/mo',
      maxLabel: '₹50,000/mo',
      label: safeGoal === 'retirement' ? 'Monthly / Lump-Sum Allocation Equivalent' : 'Monthly Allocation Capacity',
      explanation: 'Reflects monthly deployment capacity or periodic annuity/SCSS deposit equivalents without locking into high-risk long lock-ins unnecessarily.',
      bands: [
        buildCurrencyBand(1000, '₹1,000/mo', 'Modest Post Office / RD liquidity'),
        buildCurrencyBand(5000, '₹5,000/mo', 'Balanced SCSS / POMIS equivalent'),
        buildCurrencyBand(15000, '₹15,000/mo', 'Higher regular income reserve'),
        buildCurrencyBand(30000, '₹30,000+/mo', 'Large SCSS / senior capital tranche'),
      ],
    };
  } else if (persona === 'young_adults' || (age < 30 && !isMinor)) {
    const defaultYA = safeGoal === 'emergency' ? 2000 : 3000;
    budgetConfig = {
      min: 500,
      max: 40000,
      step: 500,
      defaultValue: defaultYA,
      unit: '₹/month',
      minLabel: '₹500/mo',
      maxLabel: '₹40,000/mo',
      label: safeGoal === 'tax' ? 'Planned Monthly Tax-Saving Contribution' : 'Monthly Savings & Investment Budget',
      explanation: 'Tailored to early-career cashflows so affordable ₹500–₹5,000 starter investments and higher growth contributions are both easy to select.',
      bands: [
        buildCurrencyBand(1000, '₹1,000/mo', 'Early starter habit'),
        buildCurrencyBand(3000, '₹3,000/mo', 'Balanced early-career SIP/PPF'),
        buildCurrencyBand(7500, '₹7,500/mo', 'Active wealth & 80C building'),
        buildCurrencyBand(12500, '₹12,500+/mo', 'Full ₹1.5L/yr statutory limit'),
      ],
    };
  } else {
    const defaultAdult = safeGoal === 'emergency' ? 3000 : (safeGoal === 'tax' || safeGoal === 'retirement') ? 10000 : 5000;
    budgetConfig = {
      min: 500,
      max: 75000,
      step: 500,
      defaultValue: defaultAdult,
      unit: '₹/month',
      minLabel: '₹500/mo',
      maxLabel: '₹75,000/mo',
      label: safeGoal === 'tax' ? 'Planned Monthly Tax-Saving Contribution' : safeGoal === 'retirement' ? 'Monthly Retirement Contribution' : 'Monthly Investment Capacity',
      explanation: 'Evaluates minimum contribution thresholds and statutory Section 80C (₹1.5L/yr) / 80CCD headroom for your household stage.',
      bands: [
        buildCurrencyBand(2000, '₹2,000/mo', 'Starter sovereign deposit'),
        buildCurrencyBand(5000, '₹5,000/mo', 'Steady (₹60,000/yr)'),
        buildCurrencyBand(12500, '₹12,500/mo', 'Section 80C ₹1.5L/yr pace'),
        buildCurrencyBand(25000, '₹25,000+/mo', 'Accelerated corpus & NPS 80CCD'),
      ],
    };
  }

  // 2. Dynamic Age-Aware & Goal-Aware Horizon Configuration
  let horizonConfig;
  if (isMinor && safeGoal === 'education') {
    const yearsTo18 = Math.max(1, 18 - age);
    const maxHorizon = Math.max(8, Math.min(20, 22 - age));
    const defHorizon = Math.min(maxHorizon, yearsTo18);
    horizonConfig = {
      min: 1,
      max: maxHorizon,
      step: 1,
      defaultValue: defHorizon,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: `${maxHorizon} Years`,
      label: 'Years Until Child Education Milestone',
      explanation: `Calculated from your child's age (${age} yrs — never guardian age). Suggests ${yearsTo18} year(s) to Age 18/college entry; adjust freely up to ${maxHorizon} years for postgraduate planning.`,
      bands: [
        buildHorizonBand(Math.min(maxHorizon, 2), '1–2 yrs', 'Immediate school / fees'),
        buildHorizonBand(Math.min(maxHorizon, Math.max(3, Math.round(yearsTo18 / 2))), `${Math.min(maxHorizon, Math.max(3, Math.round(yearsTo18 / 2)))} yrs`, 'Mid-school milestone'),
        buildHorizonBand(defHorizon, `${defHorizon} yrs`, `Target Age ${age + defHorizon} (UG entry)`),
        buildHorizonBand(maxHorizon, `${maxHorizon} yrs`, 'Extended PG / higher degree'),
      ],
    };
  } else if (isMinor && safeGoal === 'marriage') {
    const yearsTo21 = Math.max(3, 21 - age);
    const maxHorizon = Math.max(yearsTo21, 21 - age + 2);
    const defHorizon = age <= 10 ? Math.max(11, 21 - age) : yearsTo21;
    horizonConfig = {
      min: 3,
      max: maxHorizon,
      step: 1,
      defaultValue: Math.min(maxHorizon, defHorizon),
      unit: 'years',
      minLabel: '3 Years',
      maxLabel: `${maxHorizon} Years`,
      label: 'Child Adult Milestone Horizon',
      explanation: `Calculated strictly from child's age (${age} yrs) toward lawful adulthood (Age 18/21+). ${age <= 10 ? 'SSY accounts lock in for 21 years from opening with partial education withdrawal at 18.' : 'For ages > 10, PPF / sovereign deposits support flexible adulthood milestones.'}`,
      bands: [
        buildHorizonBand(Math.max(3, Math.min(maxHorizon, 18 - age > 2 ? 18 - age : 5)), `${Math.max(3, Math.min(maxHorizon, 18 - age > 2 ? 18 - age : 5))} yrs`, 'Age 18+ milestone'),
        buildHorizonBand(Math.min(maxHorizon, yearsTo21), `${Math.min(maxHorizon, yearsTo21)} yrs`, 'Age 21+ adulthood'),
        buildHorizonBand(maxHorizon, `${maxHorizon} yrs`, 'Full long-horizon maturity'),
      ],
    };
  } else if (isMinor && safeGoal === 'health') {
    const maxMinorHealth = Math.max(5, 18 - age);
    const defMinorHealth = Math.min(maxMinorHealth, 5);
    horizonConfig = {
      min: 1,
      max: maxMinorHealth,
      step: 1,
      defaultValue: defMinorHealth,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: `${maxMinorHealth} Years`,
      label: 'Child Healthcare Coverage Horizon',
      explanation: `Sized to childhood coverage through age 18 based on your child's current age (${age} yrs).`,
      bands: [
        buildHorizonBand(1, '1 Year', 'Immediate screening / annual cover'),
        buildHorizonBand(defMinorHealth, `${defMinorHealth} yrs`, 'Multi-year child protection'),
        buildHorizonBand(maxMinorHealth, `${maxMinorHealth} yrs`, 'Up to Age 18 coverage'),
      ],
    };
  } else if (isMinor) {
    const yearsToAdult = Math.max(5, 18 - age);
    const maxMinorWealth = safeGoal === 'emergency' ? 5 : Math.max(10, 21 - age);
    const defVal = safeGoal === 'emergency' ? 2 : Math.min(maxMinorWealth, yearsToAdult);
    horizonConfig = {
      min: safeGoal === 'emergency' ? 1 : 3,
      max: maxMinorWealth,
      step: 1,
      defaultValue: defVal,
      unit: 'years',
      minLabel: safeGoal === 'emergency' ? '1 Year' : '3 Years',
      maxLabel: `${maxMinorWealth} Years`,
      label: safeGoal === 'emergency' ? 'Child Emergency Buffer Horizon' : 'Child Wealth Planning Horizon',
      explanation: `Anchored to your child's age (${age} yrs) rather than guardian age.`,
      bands: safeGoal === 'emergency'
        ? [
            buildHorizonBand(1, '1 Year', 'Immediate liquid buffer'),
            buildHorizonBand(2, '2 Years', 'Recommended reserve'),
            buildHorizonBand(5, '5 Years', 'Extended family reserve'),
          ]
        : [
            buildHorizonBand(5, '5 Years', 'Medium-term (NSC / TD)'),
            buildHorizonBand(yearsToAdult, `${yearsToAdult} yrs`, 'Up to Age 18'),
            buildHorizonBand(maxMinorWealth, `${maxMinorWealth} yrs`, 'Long-term sovereign compounding'),
          ],
    };
  } else if (safeGoal === 'retirement') {
    if (isSenior) {
      horizonConfig = {
        min: 1,
        max: 15,
        step: 1,
        defaultValue: 5,
        unit: 'years',
        minLabel: '1 Year',
        maxLabel: '15 Years',
        label: 'Retirement Income / Liquidity Horizon',
        explanation: `For age ${age}, short- and medium-term income/liquidity horizons (1–10 years, e.g., 5-yr SCSS / POMIS) are highlighted first. Longer horizons (11–15 yrs) remain selectable for extended medical or annuity planning.`,
        bands: [
          buildHorizonBand(2, '1–3 yrs', 'High-liquidity / short FD'),
          buildHorizonBand(5, '5 yrs', 'SCSS / POMIS core income block'),
          buildHorizonBand(10, '10 yrs', 'Medium-term staggered income'),
          buildHorizonBand(15, '15 yrs', 'Extended reserve (lower liquidity)'),
        ],
      };
    } else {
      const yearsTo60 = Math.max(5, 60 - age);
      const maxRet = Math.max(15, Math.min(40, yearsTo60 + 5));
      const defRet = Math.min(maxRet, yearsTo60);
      horizonConfig = {
        min: age >= 50 ? 3 : 5,
        max: maxRet,
        step: 1,
        defaultValue: defRet,
        unit: 'years',
        minLabel: `${age >= 50 ? 3 : 5} Years`,
        maxLabel: `${maxRet} Years`,
        label: 'Years Until Intended Retirement',
        explanation: `Calculated from your age (${age} yrs): ~${yearsTo60} year(s) remain to age 60. Selecting a longer horizon allows post-60 continuation planning with higher lock-in commitment.`,
        bands: [
          buildHorizonBand(age >= 50 ? 5 : 10, `${age >= 50 ? 5 : 10} yrs`, 'Earlier / phased bridge'),
          buildHorizonBand(Math.min(maxRet, Math.max(5, 55 - age)), `${Math.min(maxRet, Math.max(5, 55 - age))} yrs`, 'Age ~55 target'),
          buildHorizonBand(defRet, `${defRet} yrs`, 'Standard Age 60 retirement'),
          buildHorizonBand(maxRet, `${maxRet} yrs`, 'Extended post-60 corpus'),
        ],
      };
    }
  } else if (safeGoal === 'business') {
    const maxBiz = isSenior ? 8 : 12;
    const defBiz = age >= 55 ? 3 : 5;
    horizonConfig = {
      min: 1,
      max: maxBiz,
      step: 1,
      defaultValue: defBiz,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: `${maxBiz} Years`,
      label: 'Business Establishment / Loan Repayment Horizon',
      explanation: 'Typical working-capital and MSME/MUDRA/PMEGP loan repayment window — intentionally shorter than 15-year personal wealth lock-ins.',
      bands: [
        buildHorizonBand(2, '1–2 yrs', 'Quick working capital cycle'),
        buildHorizonBand(5, '3–5 yrs', 'MUDRA / MSME setup & repayment'),
        buildHorizonBand(maxBiz, `${maxBiz} yrs`, 'Larger capital expansion'),
      ],
    };
  } else if (safeGoal === 'employment') {
    const maxEmp = 5;
    const defEmp = persona === 'young_adults' ? 3 : 2;
    horizonConfig = {
      min: 1,
      max: maxEmp,
      step: 1,
      defaultValue: defEmp,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: '5 Years',
      label: 'Skill Training & Placement Timeline',
      explanation: 'Government vocational training (PMKVY/DDU-GKY) and apprenticeships typically run 3 months to 3 years.',
      bands: [
        buildHorizonBand(1, '1 Year', 'Short certification / NAPS'),
        buildHorizonBand(2, '2 Years', 'Vocational diploma + placement'),
        buildHorizonBand(5, '3–5 yrs', 'Longer career transition'),
      ],
    };
  } else if (isStudent && safeGoal === 'education') {
    const maxStu = 8;
    const defStu = age <= 19 ? 4 : 3;
    horizonConfig = {
      min: 1,
      max: maxStu,
      step: 1,
      defaultValue: defStu,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: '8 Years',
      label: 'Study / Degree Duration',
      explanation: `Matched to Student age (${age} yrs) for school completion, undergraduate degree, or postgraduate fellowship years.`,
      bands: [
        buildHorizonBand(2, '1–2 yrs', 'Remaining high school / PG'),
        buildHorizonBand(4, '3–4 yrs', 'Undergraduate / B.Tech / Diploma'),
        buildHorizonBand(6, '5–8 yrs', 'Integrated / PhD fellowship'),
      ],
    };
  } else if (safeGoal === 'health' || safeGoal === 'emergency' || safeGoal === 'farming') {
    const maxShort = safeGoal === 'emergency' ? 5 : (isSenior ? 10 : 10);
    const defShort = safeGoal === 'emergency' ? 2 : safeGoal === 'farming' ? 3 : (isSenior ? 3 : 5);
    horizonConfig = {
      min: 1,
      max: maxShort,
      step: 1,
      defaultValue: defShort,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: `${maxShort} Years`,
      label: safeGoal === 'emergency' ? 'Emergency Buffer Horizon' : safeGoal === 'farming' ? 'Crop / Farm Planning Horizon' : 'Healthcare Protection Horizon',
      explanation: safeGoal === 'emergency'
        ? 'High-liquidity emergency funds focus on 1–5 year accessible horizons.'
        : 'Annual or medium-term coverage review timeframe.',
      bands: [
        buildHorizonBand(1, '1 Year', 'Immediate / annual review'),
        buildHorizonBand(defShort, `${defShort} yrs`, 'Recommended protection horizon'),
        buildHorizonBand(maxShort, `${maxShort} yrs`, 'Extended planning window'),
      ],
    };
  } else if (isSenior) {
    horizonConfig = {
      min: 1,
      max: 15,
      step: 1,
      defaultValue: 5,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: '15 Years',
      label: safeGoal === 'housing' ? 'Housing / Renovation Horizon' : 'Planned Time Horizon',
      explanation: `At age ${age}, 1–7 year liquid/sovereign income options are emphasized; extended horizons (8–15 yrs) remain available if you prefer longer lock-ins (lower early liquidity).`,
      bands: [
        buildHorizonBand(2, '1–3 yrs', 'Short liquidity / Post Office TD'),
        buildHorizonBand(5, '5 yrs', 'SCSS / NSC sovereign tenure'),
        buildHorizonBand(10, '10 yrs', 'Medium-term reserve'),
        buildHorizonBand(15, '15 yrs', 'Extended estate/PPF horizon'),
      ],
    };
  } else {
    // Young adults (e.g. age 25), working professionals (age 30-49), older adults (50-59)
    const maxYears = safeGoal === 'housing' ? 20 : isOlderAdult ? 20 : persona === 'young_adults' || age < 30 ? 30 : 25;
    const defYears = safeGoal === 'housing'
      ? 6
      : isOlderAdult
        ? Math.max(5, Math.min(12, 60 - age))
        : (persona === 'young_adults' || age < 30 ? 12 : 15);
    horizonConfig = {
      min: 1,
      max: maxYears,
      step: 1,
      defaultValue: defYears,
      unit: 'years',
      minLabel: '1 Year',
      maxLabel: `${maxYears} Years`,
      label: safeGoal === 'tax' ? 'Tax Lock-In Horizon' : safeGoal === 'housing' ? 'Target Home Purchase Horizon' : 'Investment Duration',
      explanation: `${isOlderAdult ? `Aligned with age ${age} (${Math.max(1, 60 - age)} yrs to age 60).` : `Tailored to age ${age} and your ${safeGoal} timeline.`}${safeOtherGoals.includes('retirement') ? ' Also factors in your secondary Retirement goal.' : ''}`,
      bands: [
        buildHorizonBand(3, '3 yrs', 'Short-to-medium flexibility'),
        buildHorizonBand(5, '5 yrs', 'NSC / 5-yr Tax-Saver FD lock-in'),
        buildHorizonBand(defYears, `${defYears} yrs`, 'Recommended goal horizon'),
        buildHorizonBand(Math.min(maxYears, 15), `${Math.min(maxYears, 15)} yrs`, 'PPF statutory 15-yr tenure'),
      ],
    };
  }

  return {
    ageContext,
    budgetConfig,
    horizonConfig,
  };
}

function attachSharedMetadata(baseConfig, { profile, safeGoal, safeOtherGoals, isMinor, persona }) {
  const primaryExtraKeys = new Set((baseConfig.extraFields || []).map((f) => f.key));
  const otherGoalFields = getOtherGoalPreferenceFields(safeOtherGoals, primaryExtraKeys, isMinor, persona);
  const { ageContext, budgetConfig, horizonConfig } = getDynamicPreferenceRanges({
    goalId: safeGoal,
    profile,
    otherGoals: safeOtherGoals,
  });

  return {
    ...baseConfig,
    lifeStage: persona,
    otherGoals: safeOtherGoals,
    ageContext,
    budgetConfig,
    horizonConfig,
    budgetLabel: budgetConfig.label,
    budgetHint: budgetConfig.explanation,
    budgetScaleLabels: [budgetConfig.minLabel, ...(budgetConfig.bands || []).slice(1, 3).map((b) => b.label), budgetConfig.maxLabel],
    horizonLabel: horizonConfig.label,
    horizonHint: horizonConfig.explanation,
    defaultBudget: budgetConfig.defaultValue,
    defaultHorizon: horizonConfig.defaultValue,
    profileContextSummary: buildProfileContextSummary(profile, safeGoal, safeOtherGoals),
    otherGoalFields,
    extraFields: [...(baseConfig.extraFields || []), ...otherGoalFields],
  };
}

export function getGoalPreferenceConfig(goalId = 'wealth', profile = {}, otherGoals = []) {
  const safeGoal = String(goalId || 'wealth').trim().toLowerCase();
  const isMinor = isMinorBeneficiary(getSavingFor(profile));
  const persona = getPersona(profile) || (isMinor ? 'school_child' : 'workers');
  const childAge = profile?.child_age ?? 6;
  const childGender = String(profile?.gender || 'all').toLowerCase();
  const safeOtherGoals = Array.isArray(otherGoals)
    ? [...new Set(otherGoals.map((g) => String(g || '').trim().toLowerCase()).filter((g) => g && g !== safeGoal))]
    : [];

  let baseConfig = null;

  // =========================================================
  // A. CHILD / DEPENDENT MINOR PREFERENCES
  // =========================================================
  if (isMinor && safeGoal === 'education') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: true,
      badgeLabel: 'Child + Education Preferences',
      heading: 'Tell us about your child’s education plan',
      subtitle: 'Reuses your child’s age and state from Profile. SANCHAY separates scholarships, school programmes, and child education savings.',
      budgetLabel: 'Optional Monthly Education Savings Budget',
      budgetHint: 'Scholarships and government school programmes require ₹0 contribution; budget is used only for optional long-term corpus plans.',
      budgetScaleLabels: ['Min ₹250/mo (SSY)', '₹2,500/mo', '₹10,000/mo', '₹25,000+/mo'],
      horizonLabel: 'Expected Education Timeline',
      horizonHint: 'Years until school/college tuition milestone',
      defaultHorizon: Number(childAge) <= 8 ? 12 : 6,
      defaultBudget: 2000,
      defaultLiquidity: 'medium',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Scholarships and school benefits depend on child age, class stage, state, and household eligibility — not parent deposit size.',
      extraFields: [
        {
          key: 'educationStage',
          label: 'Current School / Education Stage',
          type: 'select',
          defaultValue: suggestEducationStage(childAge),
          options: [
            { value: 'pre_school', label: 'Pre-school / Anganwadi (0–5 yrs)' },
            { value: 'primary_middle', label: 'Primary / Middle School (Classes 1–8)' },
            { value: 'high_school', label: 'Secondary / Senior Secondary (Classes 9–12)' },
            { value: 'college_higher', label: 'College / Higher Education Planning' },
          ],
        },
        {
          key: 'institutionType',
          label: 'School / Institution Type',
          type: 'select',
          defaultValue: 'govt_or_aided',
          options: [
            { value: 'govt_or_aided', label: 'Government / Government-Aided School' },
            { value: 'private_recognized', label: 'Recognised Private / CBSE / ICSE School' },
            { value: 'not_decided', label: 'Undecided / Future Admission' },
          ],
        },
        {
          key: 'expectedHigherStudy',
          label: 'Expected Education Requirements',
          type: 'select',
          defaultValue: 'india_degree',
          options: [
            { value: 'india_degree', label: 'Undergraduate / Professional Degree in India' },
            { value: 'stem_technical', label: 'STEM / Technical / Medical Education' },
            { value: 'vocational_skill', label: 'Vocational / Skill Certification' },
            { value: 'undecided', label: 'Undecided — keep options flexible' },
          ],
        },
        {
          key: 'scholarshipFocus',
          label: 'Primary Education Focus',
          type: 'select',
          defaultValue: 'both',
          options: [
            { value: 'both', label: 'Both Scholarships / School Support & Child Savings' },
            { value: 'scholarships_grants', label: 'Scholarships & Government School Support' },
            { value: 'education_savings', label: 'Dedicated Long-Term Savings Accounts' },
          ],
        },
      ],
    };
  } else if (isMinor && safeGoal === 'marriage') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: true,
      badgeLabel: 'Child + Future Financial Security',
      heading: "Plan long-term financial security for your child's adult milestone",
      subtitle: 'Reuses child age, gender, guardian confirmation, and state from Profile. Evaluates lawful adult-maturity options.',
      budgetLabel: 'Monthly Savings Contribution',
      budgetHint: 'Amount a parent or legal guardian can set aside each month.',
      budgetScaleLabels: ['Min ₹250/mo (SSY)', '₹5,000/mo', '₹12,500/mo', '₹25,000+/mo'],
      horizonLabel: 'Intended Planning Horizon',
      horizonHint: 'Lawful adult milestone duration (e.g., 15–21 years for SSY maturity)',
      defaultHorizon: Number(childAge) <= 6 ? 15 : Math.max(5, 21 - Number(childAge || 6)),
      defaultBudget: 2000,
      defaultLiquidity: 'low',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice:
        'Lawful Planning Notice: SANCHAY supports long-term financial preparation for adult life milestones (Age 18/21+) and never facilitates child marriage. ' +
        (childGender === 'male'
          ? 'Note: Girl-child specific schemes like Sukanya Samriddhi Yojana (SSY) require a girl child aged ≤ 10; boy children evaluate gender-neutral sovereign savings instead.'
          : 'Note: Dedicated girl-child savings like SSY apply strictly when girl-child criteria (age ≤ 10) and guardian operation are verified.'),
      extraFields: [
        {
          key: 'maturityTiming',
          label: 'Expected Adult Withdrawal / Maturity Stage',
          type: 'select',
          defaultValue: '21_years_plus',
          options: [
            { value: '21_years_plus', label: 'Age 21+ (Statutory SSY maturity / long horizon)' },
            { value: '18_plus_legal_age', label: 'Age 18+ (Legal adulthood milestone)' },
          ],
        },
        {
          key: 'targetCorpus',
          label: 'Optional Target Future Amount (₹)',
          type: 'number',
          defaultValue: '',
          placeholder: 'e.g., 1500000 (optional)',
        },
      ],
    };
  } else if (isMinor && safeGoal === 'health') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: true,
      badgeLabel: 'Child + Healthcare Preferences',
      heading: 'Check child healthcare & nutrition benefit fit',
      subtitle: 'Reuses your child’s age, state, and household income from Profile to match child health screening, nutrition & cover.',
      budgetLabel: 'Optional Monthly Family Health Buffer',
      budgetHint: 'Public child healthcare programmes are free or subsidised; budget only helps compare optional family protection.',
      budgetScaleLabels: ['₹0 / Govt Benefit', '₹1,000/mo', '₹3,000/mo', '₹5,000+/mo'],
      horizonLabel: 'Coverage Planning Duration',
      horizonHint: 'Years of healthcare coverage planning for your child',
      defaultHorizon: 5,
      defaultBudget: 1000,
      defaultLiquidity: 'high',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Public healthcare schemes like RBSK (0–18 yrs), PM POSHAN, and Ayushman Bharat evaluate child age, state, or household criteria — not deposit yield.',
      extraFields: [
        {
          key: 'existingHealthCover',
          label: 'Existing Child / Household Health Coverage',
          type: 'select',
          defaultValue: 'none',
          options: [
            { value: 'none', label: 'No existing insurance / cover' },
            { value: 'pmjay_ration_card', label: 'Ayushman Bharat / State Health Card / BPL' },
            { value: 'family_floater', label: 'Family Health Insurance Floater' },
            { value: 'employer_esic', label: 'Employer / ESIC / CGHS Cover' },
          ],
        },
        {
          key: 'healthPriority',
          label: 'Primary Child Healthcare Requirement',
          type: 'select',
          defaultValue: 'preventive_nutrition',
          options: [
            { value: 'preventive_nutrition', label: 'Child Health Screening & Nutrition Programmes' },
            { value: 'hospitalisation_cover', label: 'Cashless Hospitalisation & Critical Care' },
            { value: 'special_needs', label: 'Chronic / Special Healthcare Assistance' },
          ],
        },
      ],
    };
  }

  // =========================================================
  // B. STUDENT PREFERENCES
  // =========================================================
  else if (!isMinor && persona === 'students' && safeGoal === 'education') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: 'Student + Education Preferences',
      heading: 'Tailor scholarships, education grants & study support',
      subtitle: 'Reuses your state, household income, and social category from Profile so you only specify academic & financing details.',
      budgetLabel: 'Optional Monthly Study Savings',
      budgetHint: 'Government scholarships & fellowships require ₹0 contribution; optional savings budget guides starter accounts if needed.',
      budgetScaleLabels: ['₹0 (Scholarship)', '₹1,000/mo', '₹3,000/mo', '₹5,000+/mo'],
      horizonLabel: 'Course / Study Duration',
      horizonHint: 'Remaining years in your current or upcoming programme',
      defaultHorizon: 4,
      defaultBudget: 1000,
      defaultLiquidity: 'high',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Central and State scholarships verify enrolled course level, recognised institution type, household income ceiling, and state/category rules on official portals.',
      extraFields: [
        {
          key: 'educationStage',
          label: 'Current Education Level & Study Stage',
          type: 'select',
          defaultValue: suggestAdultStudentStage(profile?.age),
          options: [
            { value: 'high_school', label: 'Class 11–12 / Higher Secondary' },
            { value: 'diploma_iti', label: 'ITI / Polytechnic / Vocational Diploma' },
            { value: 'undergraduate', label: 'Undergraduate Degree (B.A. / B.Sc. / B.Tech / Medical)' },
            { value: 'postgraduate_research', label: 'Postgraduate / M.Tech / Ph.D. / Fellowship' },
          ],
        },
        {
          key: 'institutionType',
          label: 'Current / Target Institution Type',
          type: 'select',
          defaultValue: 'govt_public',
          options: [
            { value: 'govt_public', label: 'Government / Central / State University or College' },
            { value: 'govt_aided', label: 'Government-Aided Institution' },
            { value: 'private_recognized', label: 'Recognised Private Institution / Deemed University' },
          ],
        },
        {
          key: 'expectedHigherStudy',
          label: 'Expected Course / Academic Stream',
          type: 'select',
          defaultValue: 'india_degree',
          options: [
            { value: 'india_degree', label: 'General Degree / Humanities / Commerce in India' },
            { value: 'stem_technical', label: 'Engineering / Medical / STEM / Technical' },
            { value: 'research_phd', label: 'Research / Doctoral Fellowship' },
            { value: 'vocational_skill', label: 'Skill Certification / Apprenticeship' },
          ],
        },
        {
          key: 'scholarshipFocus',
          label: 'Scholarship vs Education Financing Need',
          type: 'select',
          defaultValue: 'scholarships_grants',
          options: [
            { value: 'scholarships_grants', label: 'Scholarships, Fee Waivers & Merit Stipends' },
            { value: 'education_loans', label: 'Interest Subsidy / Education Loan Support (CSIS / Vidyalakshmi)' },
            { value: 'both', label: 'Both Scholarships & Education Financing' },
          ],
        },
      ],
    };
  } else if (!isMinor && safeGoal === 'employment') {
    const isUnemployedStage = persona === 'unemployed' || String(profile?.occupation || '').toLowerCase() === 'unemployed';
    const isYoungAdultStage = persona === 'young_adults';
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: isUnemployedStage
        ? 'Unemployed + Employment & Training Preferences'
        : isYoungAdultStage
          ? 'Young Adult + Career & Employment Preferences'
          : 'Student + Skill Development Preferences',
      heading: isYoungAdultStage
        ? 'Define your career growth & certification goals'
        : 'Specify your training & employment requirements',
      subtitle: 'Reuses your state, age, and household eligibility details from Profile. Matches free government training, apprenticeships & job programmes.',
      budgetLabel: 'Optional Personal Skilling Co-Contribution',
      budgetHint: 'Programmes like PMKVY, DDU-GKY & NAPS are free or stipend-supported for eligible applicants.',
      budgetScaleLabels: ['₹0 (Govt Free)', '₹1,000/mo', '₹2,500/mo', '₹5,000+/mo'],
      horizonLabel: 'Training-to-Job Timeline',
      horizonHint: 'Months/years targeted for certification and placement',
      defaultHorizon: 2,
      defaultBudget: 500,
      defaultLiquidity: 'high',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Skill programmes depend on age band, minimum qualification, rural/urban residency, and training centre availability.',
      extraFields: [
        {
          key: 'educationQualification',
          label: 'Current Education / Qualification',
          type: 'select',
          defaultValue: persona === 'students' ? 'pursuing_college' : 'graduate_diploma',
          options: [
            { value: 'up_to_class_10', label: 'Up to Class 10 / School Level' },
            { value: 'class_12_iti', label: 'Class 12 / ITI Passout' },
            { value: 'pursuing_college', label: 'Currently Enrolled College Student' },
            { value: 'graduate_diploma', label: 'Graduate / Polytechnic Diploma' },
          ],
        },
        ...(isYoungAdultStage
          ? [{
              key: 'employmentStatus',
              label: 'Current Work / Career Status',
              type: 'select',
              defaultValue: 'early_career_seeking_growth',
              options: [
                { value: 'looking_first_job', label: 'Seeking First Full-Time Job / Apprenticeship' },
                { value: 'early_career_seeking_growth', label: 'Working Early Career — Upskilling for Higher Role' },
                { value: 'self_employed_transition', label: 'Transitioning to Self-Employment / Freelance' },
              ],
            }]
          : []),
        {
          key: 'skillInterestTrack',
          label: isYoungAdultStage ? 'Desired Career / Certification Track' : 'Skills & Training Track of Interest',
          type: 'select',
          defaultValue: 'digital_tech',
          options: [
            { value: 'digital_tech', label: 'IT / Digital / Electronics & Emerging Tech' },
            { value: 'industrial_trades', label: 'Manufacturing, Electrical, Auto & Trades (ITI/PMKVY)' },
            { value: 'healthcare_services', label: 'Healthcare, Retail, BFSI & Logistics' },
            { value: 'self_employment_prep', label: 'Self-Employment & Micro-Enterprise Training' },
          ],
        },
        {
          key: 'trainingGoal',
          label: 'Primary Employment Objective',
          type: 'select',
          defaultValue: isUnemployedStage ? 'placement_linked_training' : 'certified_upskilling',
          options: [
            { value: 'placement_linked_training', label: 'Free Certified Training with Job Placement / Allowance' },
            { value: 'certified_upskilling', label: 'Government Certification & Apprenticeship Stipend' },
            { value: 'entrepreneurship_launch', label: 'Launch Small Business / Self-Employment Post Training' },
          ],
        },
      ],
    };
  }

  // =========================================================
  // C. WORKING PROFESSIONAL / TAX PLANNING / WEALTH / RETIREMENT
  // =========================================================
  else if (!isMinor && safeGoal === 'tax') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: persona === 'workers' ? 'Working Professional + Tax Planning' : 'Tax Planning Preferences',
      heading: 'Configure your tax-saving & income regime preferences',
      subtitle: 'Reuses your income and age from Profile to surface statutory EEE / 80C / 80CCD options accurately.',
      budgetLabel: 'Planned Monthly Tax-Saving Contribution',
      budgetHint: 'Used to check statutory ceilings (e.g., ₹1.5L/yr under Section 80C or ₹50k extra under 80CCD(1B)).',
      budgetScaleLabels: ['₹500/mo', '₹5,000/mo', '₹12,500/mo (₹1.5L/yr)', '₹25,000+/mo'],
      horizonLabel: 'Tax Lock-In Horizon',
      horizonHint: 'Statutory tax instruments carry 5 to 15-year lock-in rules',
      defaultHorizon: 10,
      defaultBudget: 5000,
      defaultLiquidity: 'low',
      showTaxPriority: true,
      defaultTaxPriority: true,
      legalNotice: 'Important Disclaimer: Section 80C / 80CCD tax deductions are NOT guaranteed and apply only if you file under an eligible tax regime within statutory caps.',
      extraFields: [
        {
          key: 'taxRegime',
          label: 'Applicable Income Tax Regime',
          type: 'select',
          defaultValue: 'old_regime',
          options: [
            { value: 'old_regime', label: 'Old Tax Regime (Section 80C / 80CCD deductions eligible)' },
            { value: 'new_regime', label: 'New Tax Regime (Verify employer NPS 80CCD(2) applicability)' },
            { value: 'unsure', label: 'Not sure / compare statutory tax rules' },
          ],
        },
        {
          key: 'existingDeductions',
          label: 'Existing 80C / Eligible Investments Already Utilised',
          type: 'select',
          defaultValue: 'partial_80c',
          options: [
            { value: 'none_used', label: 'None yet — full ₹1.5L 80C headroom available' },
            { value: 'partial_80c', label: 'Partially used via EPF / Insurance / Tuition' },
            { value: 'maxed_80c_need_nps', label: '80C already full — evaluating NPS 80CCD(1B) or EEE' },
          ],
        },
        {
          key: 'taxObjective',
          label: 'Tax-Planning Objective',
          type: 'select',
          defaultValue: 'eee_sovereign',
          options: [
            { value: 'eee_sovereign', label: 'EEE Sovereign Savings (e.g., PPF / SSY if eligible)' },
            { value: 'nps_80ccd_pension', label: 'Long-Term Retirement Tax Planning (NPS / 80CCD)' },
            { value: 'medium_lock_in', label: '5-Year Fixed Deposit / NSC Section 80C' },
          ],
        },
      ],
    };
  } else if (safeGoal === 'wealth') {
    const isYoungAdultWealth = !isMinor && persona === 'young_adults';
    baseConfig = {
      goalId: safeGoal,
      isMinor,
      badgeLabel: isMinor
        ? 'Child + Long-Term Wealth Preferences'
        : isYoungAdultWealth
          ? 'Young Adult + Wealth Creation Preferences'
          : persona === 'workers'
            ? 'Working Professional + Wealth Preferences'
            : 'Long-Term Wealth Preferences',
      heading: isMinor
        ? 'Plan disciplined long-term wealth for your child'
        : isYoungAdultWealth
          ? 'Build early financial independence & disciplined wealth'
          : 'Configure your wealth creation & investment preferences',
      subtitle: 'Clearly distinguishes sovereign fixed-income savings schemes from market-linked wealth options.',
      budgetLabel: 'Monthly Investment Capacity',
      budgetHint: 'Amount you can invest consistently each month.',
      budgetScaleLabels: ['Min ₹250/mo', '₹5,000/mo', '₹15,000/mo', '₹50,000+/mo'],
      horizonLabel: 'Investment Duration',
      horizonHint: 'How many years can this corpus stay invested?',
      defaultHorizon: isMinor ? 15 : isYoungAdultWealth ? 12 : 10,
      defaultBudget: isYoungAdultWealth ? 3000 : 2000,
      defaultLiquidity: 'medium',
      showTaxPriority: !isMinor && persona !== 'students' && persona !== 'unemployed',
      defaultTaxPriority: persona === 'workers' || persona === 'young_adults',
      legalNotice: 'Sovereign deposit schemes offer government-backed terms, whereas market-linked options (e.g., SGB gold price or NPS equity tiers) carry market risk and are not government welfare benefits.',
      extraFields: [
        ...(isYoungAdultWealth
          ? [{
              key: 'wealthObjective',
              label: 'Primary Young-Adult Wealth Objective',
              type: 'select',
              defaultValue: 'financial_independence',
              options: [
                { value: 'financial_independence', label: 'Long-Term Financial Independence Corpus' },
                { value: 'starter_savings', label: 'Disciplined First Sovereign Savings Habit' },
                { value: 'goal_milestone', label: 'Medium-Term Milestone (Higher Study / Home Deposit)' },
              ],
            }]
          : []),
        {
          key: 'riskPreference',
          label: isMinor ? 'Parent / Guardian Risk Preference' : 'Risk Preference',
          type: 'select',
          defaultValue: isYoungAdultWealth ? 'balanced_hybrid' : 'sovereign_guaranteed',
          options: [
            { value: 'sovereign_guaranteed', label: 'Capital Safety / Government-Backed Fixed Terms' },
            { value: 'balanced_hybrid', label: 'Balanced Mix (Sovereign + Moderate Market Exposure)' },
            { value: 'growth_market_linked', label: 'Long-Term Growth (Market-Linked Options Accepted)' },
          ],
        },
        ...(!isMinor
          ? [{
              key: 'existingInvestments',
              label: 'Existing Savings / Investments',
              type: 'select',
              defaultValue: 'none',
              options: [
                { value: 'none', label: 'Starting fresh — no major investments yet' },
                { value: 'ppf_or_fd', label: 'Bank FD / RD / Post Office / PPF' },
                { value: 'epf_nps_mf', label: 'EPF / NPS / Equity Mutual Funds' },
              ],
            }]
          : []),
        {
          key: 'targetCorpus',
          label: 'Optional Target Wealth Amount (₹)',
          type: 'number',
          defaultValue: '',
          placeholder: 'e.g., 2500000 (optional)',
        },
      ],
    };
  } else if (safeGoal === 'emergency') {
    baseConfig = {
      goalId: safeGoal,
      isMinor,
      badgeLabel: isMinor ? 'Child + Emergency Protection' : 'Emergency Protection Preferences',
      heading: 'Build liquid emergency protection',
      subtitle: 'Separates high-liquidity savings buffers from statutory life, accident & social security programmes.',
      budgetLabel: 'Monthly Emergency Reserve Contribution',
      budgetHint: 'Amount you can set aside until your emergency buffer target is reached.',
      budgetScaleLabels: ['₹500/mo', '₹2,500/mo', '₹5,000/mo', '₹15,000+/mo'],
      horizonLabel: 'Buffer Build Horizon',
      horizonHint: 'Short-term accessible liquidity timeframe',
      defaultHorizon: 2,
      defaultBudget: persona === 'students' ? 1000 : 2000,
      defaultLiquidity: 'high',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Emergency reserves need high liquidity and low lock-in; basic life/accident insurance covers (PMJJBY/PMSBY) evaluate applicant age & bank KYC separately.',
      extraFields: [
        {
          key: 'existingEmergencyMonths',
          label: 'Emergency Savings Already Available',
          type: 'select',
          defaultValue: 'none_or_low',
          options: [
            { value: 'none_or_low', label: 'Less than 1 month of expenses' },
            { value: '1_to_3_months', label: '1–3 months of expenses saved' },
            { value: '3_to_6_months', label: '3–6+ months covered' },
          ],
        },
        {
          key: 'desiredEmergencyAmount',
          label: 'Desired Emergency Buffer (₹)',
          type: 'number',
          defaultValue: '',
          placeholder: 'e.g., 150000 (optional)',
        },
        {
          key: 'existingFamilyCover',
          label: 'Existing Life / Accident Protection',
          type: 'select',
          defaultValue: 'none',
          options: [
            { value: 'none', label: 'None' },
            { value: 'basic_govt', label: 'PMJJBY / PMSBY Cover' },
            { value: 'private_term', label: 'Private Term / Family Cover' },
          ],
        },
      ],
    };
  } else if (!isMinor && safeGoal === 'retirement') {
    const ageNow = resolveBeneficiaryAge(profile).subjectAge;
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: persona === 'seniors' ? 'Senior Citizen + Pension & Income' : 'Working Professional + Retirement Preferences',
      heading: persona === 'seniors' ? 'Plan regular post-retirement income & safety' : 'Plan your long-term retirement & pension corpus',
      subtitle: 'Reuses your age, occupation, and income from Profile to match SCSS, NPS, APY/PM-SYM (if non-taxpayer), and sovereign income plans.',
      budgetLabel: persona === 'seniors' ? 'Monthly / Lump-Sum Allocation Equivalent' : 'Monthly Retirement Contribution',
      budgetHint: 'Used to compare minimum deposit thresholds and pension contribution options.',
      budgetScaleLabels: ['₹500/mo', '₹5,000/mo', '₹15,000/mo', '₹30,000+/mo'],
      horizonLabel: 'Retirement Horizon',
      horizonHint: persona === 'seniors' ? 'Desired payout tenure (e.g., 5 yrs SCSS)' : 'Years until intended retirement',
      defaultHorizon: persona === 'seniors' ? 5 : 15,
      defaultBudget: 5000,
      defaultLiquidity: 'low',
      showTaxPriority: true,
      defaultTaxPriority: true,
      legalNotice: 'Atal Pension Yojana (APY) excludes income-tax payers (since Oct 2022); SCSS requires age 60+ (or eligible VRS/defense criteria).',
      extraFields: [
        ...(ageNow < 60
          ? [{
              key: 'intendedRetirementAge',
              label: `Intended Retirement Age (Current Age: ${ageNow} yrs)`,
              type: 'select',
              defaultValue: ageNow >= 55 ? '65' : '60',
              options: [
                ...(ageNow < 55 ? [{ value: '55', label: `Age 55 (${55 - ageNow} years remaining)` }] : []),
                ...(ageNow < 58 ? [{ value: '58', label: `Age 58 (${58 - ageNow} years remaining)` }] : []),
                { value: '60', label: `Age 60 (${Math.max(1, 60 - ageNow)} years remaining — Standard)` },
                { value: '65', label: `Age 65 (${65 - ageNow} years remaining)` },
              ],
            }]
          : []),
        {
          key: 'existingPensionCover',
          label: 'Existing Retirement / Pension Coverage',
          type: 'select',
          defaultValue: 'none',
          options: [
            { value: 'none', label: 'No pension or EPF/NPS cover' },
            { value: 'epf_only', label: 'EPF / Employer PF only' },
            { value: 'nps_or_annuity', label: 'Existing NPS / Annuity Plan' },
          ],
        },
        {
          key: 'payoutPreference',
          label: 'Preferred Retirement Structure',
          type: 'select',
          defaultValue: persona === 'seniors' ? 'quarterly_regular_income' : 'long_term_pension_corpus',
          options: [
            { value: 'quarterly_regular_income', label: 'Regular Quarterly / Monthly Guaranteed Payout' },
            { value: 'long_term_pension_corpus', label: 'Long-Term Accumulation + Annuity at 60' },
          ],
        },
      ],
    };
  } else if (!isMinor && safeGoal === 'health') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: `${getLifeStageOption(persona, 'self')?.title || 'Profile'} + Health & Protection`,
      heading: 'Check healthcare & protection scheme alignment',
      subtitle: 'Reuses your age, state, and income from Profile to match health insurance, cashless hospitalisation & accident cover.',
      budgetLabel: 'Optional Monthly Insurance / Health Budget',
      budgetHint: 'Public health schemes like Ayushman Bharat are free for eligible households; low-cost PMSBY/PMJJBY cover costs under ₹500/yr.',
      budgetScaleLabels: ['₹0 / Govt Cover', '₹500/mo', '₹2,000/mo', '₹5,000+/mo'],
      horizonLabel: 'Protection Review Horizon',
      horizonHint: 'Preferred annual/multi-year protection horizon',
      defaultHorizon: 5,
      defaultBudget: 1000,
      defaultLiquidity: 'high',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Health assurance schemes like PM-JAY check SECC/ration-card or state health eligibility criteria separately.',
      extraFields: [
        {
          key: 'existingHealthCover',
          label: 'Existing Health / Accident Coverage',
          type: 'select',
          defaultValue: 'none',
          options: [
            { value: 'none', label: 'No existing insurance / health cover' },
            { value: 'pmjay_ration_card', label: 'Ayushman Bharat / State Health Card / Ration Card' },
            { value: 'employer_esic', label: 'Employer / ESIC / CGHS Cover' },
            { value: 'private_floater', label: 'Private Individual / Family Insurance' },
          ],
        },
        {
          key: 'healthPriority',
          label: 'Primary Protection Priority',
          type: 'select',
          defaultValue: 'hospitalisation_cover',
          options: [
            { value: 'hospitalisation_cover', label: 'Cashless Hospitalisation & Critical Illness' },
            { value: 'life_accident_cover', label: 'Low-Cost Life & Accidental Insurance (PMJJBY/PMSBY)' },
          ],
        },
      ],
    };
  } else if (!isMinor && safeGoal === 'business') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: `${getLifeStageOption(persona, 'self')?.title || 'Applicant'} + Business & Livelihood`,
      heading: 'Configure micro-enterprise & credit support preferences',
      subtitle: 'Reuses your occupation, gender, social category & state from Profile to match MUDRA, PMEGP, Stand-Up India & SHG schemes.',
      budgetLabel: 'Monthly Business Surplus / Repayment Capacity',
      budgetHint: 'Used only for comparing credit-linked support schemes.',
      budgetScaleLabels: ['₹500/mo', '₹5,000/mo', '₹15,000/mo', '₹30,000+/mo'],
      horizonLabel: 'Business Establishment / Repayment Horizon',
      horizonHint: 'Planned years to scale or repay working capital support',
      defaultHorizon: 5,
      defaultBudget: 3000,
      defaultLiquidity: 'medium',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Subsidy & credit-linked enterprise schemes (PMEGP, MUDRA, Stand-Up India) verify project DPR, bank appraisal, and greenfield rules.',
      extraFields: [
        {
          key: 'businessStage',
          label: 'Enterprise Stage',
          type: 'select',
          defaultValue: 'new_idea',
          options: [
            { value: 'new_idea', label: 'New Venture / Greenfield Startup Idea' },
            { value: 'existing_msme', label: 'Existing Micro-Enterprise / Vendor / Artisan' },
          ],
        },
        {
          key: 'fundingRequirementBand',
          label: 'Estimated Business Funding Requirement Band',
          type: 'select',
          defaultValue: '50k_to_5l',
          options: [
            { value: 'up_to_50k', label: 'Up to ₹50,000 (PM SVANidhi / MUDRA Shishu)' },
            { value: '50k_to_5l', label: '₹50,000 – ₹5 Lakh (MUDRA Kishore)' },
            { value: '5l_to_20l', label: '₹5 Lakh – ₹20 Lakh (MUDRA Tarun / PMEGP)' },
            { value: 'above_20l', label: 'Above ₹20 Lakh (Stand-Up India / MSME Credit)' },
          ],
        },
        {
          key: 'creditRequirement',
          label: 'Support Needed',
          type: 'select',
          defaultValue: 'collateral_free_loan',
          options: [
            { value: 'collateral_free_loan', label: 'Collateral-Free Loan (MUDRA Shishu / Kishore / Tarun)' },
            { value: 'margin_subsidy', label: 'Capital Margin Subsidy (PMEGP)' },
            { value: 'shg_livelihood', label: 'Self-Help Group / Livelihood Working Capital' },
          ],
        },
      ],
    };
  } else if (!isMinor && safeGoal === 'housing') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: 'Home Ownership & Housing Preferences',
      heading: 'Check housing subsidy & down-payment savings options',
      subtitle: 'Reuses your residence type (rural/urban), income & state from Profile.',
      budgetLabel: 'Monthly Housing Savings / EMI Capacity',
      budgetHint: 'Helps match housing support plus down-payment accumulation schemes.',
      budgetScaleLabels: ['₹1,000/mo', '₹10,000/mo', '₹25,000/mo', '₹50,000+/mo'],
      horizonLabel: 'Target Home Purchase / Construction Timeline',
      horizonHint: 'Planned timeframe for buying or constructing your home',
      defaultHorizon: 5,
      defaultBudget: 10000,
      defaultLiquidity: 'medium',
      showTaxPriority: true,
      defaultTaxPriority: false,
      legalNotice: 'Housing grants like PMAY require verifying that no household member already owns a pucca house across India.',
      extraFields: [
        {
          key: 'firstTimeHomeBuyer',
          label: 'Current Pucca House Ownership Status',
          type: 'select',
          defaultValue: 'no_pucca_house',
          options: [
            { value: 'no_pucca_house', label: 'No pucca house owned in family (First-time)' },
            { value: 'renovation_extension', label: 'Own house — planning upgrade / loan' },
          ],
        },
      ],
    };
  } else if (!isMinor && safeGoal === 'farming') {
    baseConfig = {
      goalId: safeGoal,
      isMinor: false,
      badgeLabel: 'Farmer + Agriculture Preferences',
      heading: 'Specify your farming & rural support needs',
      subtitle: 'Reuses your state and farmer profile to match PM-KISAN, PMFBY crop insurance, KCC & state farmer programmes.',
      budgetLabel: 'Optional Monthly Agricultural Reserve',
      budgetHint: 'Direct income support schemes like PM-KISAN pay benefits with ₹0 deposit requirement.',
      budgetScaleLabels: ['₹0 / Income Support', '₹1,000/mo', '₹3,000/mo', '₹10,000+/mo'],
      horizonLabel: 'Crop / Farm Planning Horizon',
      horizonHint: 'Seasonal or multi-year agricultural cycle',
      defaultHorizon: 3,
      defaultBudget: 1000,
      defaultLiquidity: 'high',
      showTaxPriority: false,
      defaultTaxPriority: false,
      legalNotice: 'Agricultural benefits depend on state landholding / tenant-farmer registration and notified crop records.',
      extraFields: [
        {
          key: 'cropSupportFocus',
          label: 'Primary Agricultural Requirement',
          type: 'select',
          defaultValue: 'income_and_crop_cover',
          options: [
            { value: 'income_and_crop_cover', label: 'Direct Farmer Income Support & Crop Insurance' },
            { value: 'kisan_credit', label: 'Subsidised Farm Credit / Kisan Credit Card (KCC)' },
            { value: 'farmer_pension', label: 'Small/Marginal Farmer Old-Age Pension (PM-KMY)' },
          ],
        },
      ],
    };
  } else {
    baseConfig = {
      goalId: safeGoal,
      isMinor,
      badgeLabel: 'Savings Capacity & Preferences',
      heading: 'What are your budget and time preferences?',
      subtitle: 'Set your monthly contribution capacity, timeframe, and liquidity requirements.',
      budgetLabel: 'Monthly Contribution Capacity',
      budgetHint: 'Amount you can comfortably set aside each month.',
      budgetScaleLabels: ['Min ₹250/mo', '₹5,000/mo', '₹15,000/mo', '₹50,000+/mo'],
      horizonLabel: 'Planned Time Horizon',
      horizonHint: 'How many years can you stay invested?',
      defaultHorizon: 10,
      defaultBudget: 2000,
      defaultLiquidity: 'medium',
      showTaxPriority: !isMinor,
      defaultTaxPriority: !isMinor,
      legalNotice: null,
      extraFields: [],
    };
  }

  return attachSharedMetadata(baseConfig, {
    profile,
    safeGoal,
    safeOtherGoals,
    isMinor,
    persona,
  });
}

export function loadGoalPreferences(goalId, profile, preferencesMap = {}, _legacyPref = {}, otherGoals = []) {
  const cfg = getGoalPreferenceConfig(goalId, profile, otherGoals);
  const key = buildGoalPreferenceKey(goalId, profile);
  const storedForGoal = preferencesMap && typeof preferencesMap === 'object' ? preferencesMap[key] : null;
  const { budgetConfig, horizonConfig } = cfg;

  const extraValues = {};
  for (const field of cfg.extraFields || []) {
    const savedExtraVal = storedForGoal?.goalDetails?.[field.key];
    extraValues[field.key] = savedExtraVal !== undefined ? savedExtraVal : field.defaultValue;
  }

  if (storedForGoal && typeof storedForGoal === 'object') {
    const rawBudget = storedForGoal.monthlyBudget ?? storedForGoal.monthly_budget;
    const rawHorizon = storedForGoal.horizonYears ?? storedForGoal.horizon_years;
    const parsedBudget = (rawBudget !== undefined && rawBudget !== null && rawBudget !== '' && !Number.isNaN(Number(rawBudget)))
      ? Number(rawBudget)
      : budgetConfig.defaultValue;
    const parsedHorizon = (rawHorizon !== undefined && rawHorizon !== null && rawHorizon !== '' && !Number.isNaN(Number(rawHorizon)))
      ? Number(rawHorizon)
      : horizonConfig.defaultValue;

    const adjustmentNotices = [];
    const budgetOutOfRange = parsedBudget < budgetConfig.min || parsedBudget > budgetConfig.max;
    const horizonOutOfRange = parsedHorizon < horizonConfig.min || parsedHorizon > horizonConfig.max;
    const budgetUserExtended = Boolean(storedForGoal.allowExtendedBudget);
    const horizonUserExtended = Boolean(storedForGoal.allowExtendedHorizon);

    if (budgetOutOfRange && !budgetUserExtended) {
      const suggestedBudget = Math.max(budgetConfig.min, Math.min(budgetConfig.max, parsedBudget));
      adjustmentNotices.push({
        field: 'monthlyBudget',
        label: budgetConfig.label,
        previousValue: parsedBudget,
        suggestedValue: suggestedBudget,
        unit: budgetConfig.unit,
        reason: `Previously saved value (₹${parsedBudget.toLocaleString('en-IN')}/mo) is outside the typical range for this profile and goal (${budgetConfig.minLabel} – ${budgetConfig.maxLabel}).`,
      });
    }
    if (horizonOutOfRange && !horizonUserExtended) {
      const suggestedHorizon = Math.max(horizonConfig.min, Math.min(horizonConfig.max, parsedHorizon));
      adjustmentNotices.push({
        field: 'horizonYears',
        label: horizonConfig.label,
        previousValue: parsedHorizon,
        suggestedValue: suggestedHorizon,
        unit: horizonConfig.unit,
        reason: `Previously saved horizon (${parsedHorizon} yrs) is outside the typical range for age ${cfg.ageContext.subjectAge} (${horizonConfig.minLabel} – ${horizonConfig.maxLabel}).`,
      });
    }

    return {
      monthlyBudget: parsedBudget,
      horizonYears: parsedHorizon,
      liquidityNeed: storedForGoal.liquidityNeed || storedForGoal.liquidity_preference || cfg.defaultLiquidity,
      taxPriority: cfg.showTaxPriority
        ? (storedForGoal.taxPriority !== undefined ? Boolean(storedForGoal.taxPriority) : cfg.defaultTaxPriority)
        : false,
      goalDetails: extraValues,
      allowExtendedBudget: budgetUserExtended,
      allowExtendedHorizon: horizonUserExtended,
      adjustmentNotices,
    };
  }

  // Fresh defaults for this specific (beneficiary, lifeStage, goal) tuple
  return {
    monthlyBudget: budgetConfig.defaultValue,
    horizonYears: horizonConfig.defaultValue,
    liquidityNeed: cfg.defaultLiquidity,
    taxPriority: cfg.defaultTaxPriority,
    goalDetails: extraValues,
    allowExtendedBudget: false,
    allowExtendedHorizon: false,
    adjustmentNotices: [],
  };
}

export function saveGoalPreferences(goalId, profile, prefState, existingMap = {}, otherGoals = []) {
  const cfg = getGoalPreferenceConfig(goalId, profile, otherGoals);
  const key = buildGoalPreferenceKey(goalId, profile);
  const safeMap = existingMap && typeof existingMap === 'object' ? { ...existingMap } : {};

  const sanitizedGoalDetails = {};
  for (const field of cfg.extraFields || []) {
    const val = prefState?.goalDetails?.[field.key];
    sanitizedGoalDetails[field.key] = val !== undefined ? val : field.defaultValue;
  }

  const rawBudget = prefState?.monthlyBudget ?? prefState?.monthly_budget;
  const finalBudget = (rawBudget !== undefined && rawBudget !== null && rawBudget !== '' && !Number.isNaN(Number(rawBudget)))
    ? Number(rawBudget)
    : cfg.budgetConfig.defaultValue;

  const rawHorizon = prefState?.horizonYears ?? prefState?.horizon_years;
  const finalHorizon = (rawHorizon !== undefined && rawHorizon !== null && rawHorizon !== '' && !Number.isNaN(Number(rawHorizon)))
    ? Number(rawHorizon)
    : cfg.horizonConfig.defaultValue;

  const normalized = {
    goalKey: key,
    goalId: cfg.goalId,
    lifeStage: cfg.lifeStage,
    otherGoals: cfg.otherGoals,
    monthlyBudget: finalBudget,
    monthly_budget: finalBudget,
    horizonYears: finalHorizon,
    horizon_years: finalHorizon,
    liquidityNeed: prefState?.liquidityNeed || cfg.defaultLiquidity,
    liquidity_preference: prefState?.liquidityNeed || cfg.defaultLiquidity,
    taxPriority: cfg.showTaxPriority ? Boolean(prefState?.taxPriority) : false,
    tax_preference: cfg.showTaxPriority ? Boolean(prefState?.taxPriority) : false,
    allowExtendedBudget: Boolean(prefState?.allowExtendedBudget),
    allowExtendedHorizon: Boolean(prefState?.allowExtendedHorizon),
    goalDetails: sanitizedGoalDetails,
  };

  safeMap[key] = normalized;
  return {
    prefData: normalized,
    updatedMap: safeMap,
  };
}

export function buildRecommendationRequestKey({ profileRaw = '', goalRaw = '', prefRaw = '', schemeId = '' } = {}) {
  return JSON.stringify({
    profileRaw: profileRaw || '',
    goalRaw: goalRaw || '',
    prefRaw: prefRaw || '',
    schemeId: schemeId || '',
  });
}

export function shouldReuseCachedRecommendation(cachedResult, requestKey) {
  if (!cachedResult || typeof cachedResult !== 'object' || !requestKey) {
    return false;
  }
  if (cachedResult._requestKey !== requestKey) {
    return false;
  }
  return Array.isArray(cachedResult.recommendations) || cachedResult.recommendation_type === 'no_exact_match';
}
