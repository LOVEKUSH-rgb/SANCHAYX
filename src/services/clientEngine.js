import { MOCK_SCHEMES } from '../data/mockSchemes.js';

/**
 * Deterministic Client-side Scheme Fit & Recommendation Engine
 * Acts as an instant offline/online fallback ensuring 100% platform uptime.
 */
export function calculateLocalRecommendations(profile = {}, goal = {}, preferences = {}, categoryFilter = 'all', schemeIdFilter = null) {
  const isMinor = (profile.saving_for === 'minor' || profile.savingFor === 'minor');
  // resolveEligibilitySubject: determines the actual age to evaluate based on the beneficiary
  const targetAge = isMinor && profile.child_age !== undefined && profile.child_age !== null 
    ? Number(profile.child_age) 
    : (Number(profile.age) || 25);
    
  const userGender = (profile.gender || 'all').toLowerCase();
  const userResidency = (profile.residency_status || profile.residency || 'resident').toLowerCase();
  const userGoal = (goal.goal || goal.id || 'wealth').toLowerCase();
  const otherGoals = Array.isArray(goal.other_goals || goal.secondary_goals)
    ? [...new Set((goal.other_goals || goal.secondary_goals).map(g => String(g || '').toLowerCase().trim()).filter(g => g && g !== userGoal))]
    : [];
  const goalDetails = (preferences.goalDetails || preferences.goal_details || {});
  const rawBudgetPref = preferences.monthly_budget ?? preferences.monthlyBudget;
  const monthlyBudget = (rawBudgetPref !== undefined && rawBudgetPref !== null && rawBudgetPref !== '' && !Number.isNaN(Number(rawBudgetPref)))
    ? Number(rawBudgetPref)
    : 2000;
  const rawHorizonPref = preferences.horizon_years ?? preferences.horizonYears;
  const horizonYears = (rawHorizonPref !== undefined && rawHorizonPref !== null && rawHorizonPref !== '' && !Number.isNaN(Number(rawHorizonPref)))
    ? Number(rawHorizonPref)
    : 10;
  const taxPref = preferences.tax_preference !== undefined ? preferences.tax_preference : (preferences.taxPriority !== undefined ? preferences.taxPriority : true);
  
  const userIncome = Number(profile.annual_income || profile.income) || 0;
  const userState = String(profile.state || '').toLowerCase().trim();

  const eligibleSchemes = [];
  const rejectedSchemes = [];
  const goalRelevantFailedReasons = [];

  for (const s of MOCK_SCHEMES) {
    const failedCriteria = [];
    const elig = s.eligibility || {};

    // 0. Specific Scheme Filter
    if (schemeIdFilter) {
      if (s.id !== schemeIdFilter && s.scheme_id !== schemeIdFilter) {
        continue;
      }
    }

    // 1. Verification check
    if (s.verified === false || s.active === false) {
      failedCriteria.push('Scheme inactive or unverified.');
      rejectedSchemes.push({ scheme_id: s.id || s.scheme_id, name: s.name, failedCriteria });
      continue;
    }

    // 2. Residency check
    const isNri = userResidency.includes('nri');
    const sRes = Array.isArray(elig.residency) ? elig.residency.join(' ').toLowerCase() : String(elig.residency || '').toLowerCase();
    if (isNri && (sRes.includes('resident') || sRes.includes('indian citizen')) && !sRes.includes('nri') && !sRes.includes('all')) {
      failedCriteria.push('Requires Resident Indian status.');
    }

    // 3. Age check (using resolved targetAge; guardian-operated PPF Minor evaluates adult guardian age)
    const schemeIdForAge = String(s.scheme_id || s.id || '').toLowerCase();
    const effectiveEvalAge = (isMinor && (schemeIdForAge === 'ppf' || schemeIdForAge === 'ppf_001') && (profile.has_guardian ?? profile.hasGuardian) !== false)
      ? (Number(profile.age) || 25)
      : targetAge;
    const minAge = elig.min_age !== undefined ? elig.min_age : (s.minAge !== undefined ? s.minAge : null);
    const maxAge = elig.max_age !== undefined ? elig.max_age : (s.maxAge !== undefined ? s.maxAge : null);
    if (minAge !== null && effectiveEvalAge < minAge) {
      failedCriteria.push(`Minimum age required is ${minAge} years (Target applicant is ${effectiveEvalAge}).`);
    }
    if (maxAge !== null && effectiveEvalAge > maxAge) {
      failedCriteria.push(`Maximum age limit is ${maxAge} years (Target applicant is ${effectiveEvalAge}).`);
    }

    // 3.1 Income check
    if (elig.income_limit !== null && elig.income_limit !== undefined) {
      if (userIncome > elig.income_limit) {
        failedCriteria.push(`Income exceeds maximum limit of ₹${elig.income_limit}.`);
      }
    }

    // 3.2 State check
    const sStateRaw = elig.state || elig.states;
    const sStateArr = Array.isArray(sStateRaw) ? sStateRaw.map(st => String(st).toLowerCase().trim()) : (sStateRaw ? [String(sStateRaw).toLowerCase().trim()] : []);
    if (sStateArr.length > 0 && userState) {
      if (userState !== 'all' && !sStateArr.some(st => st === 'all' || st === 'any' || st === userState)) {
        failedCriteria.push(`Scheme is restricted to residents of specific states.`);
      }
    }

    // 4. Gender check (token-safe so 'female only' never matches substring 'male')
    const sGender = Array.isArray(elig.gender) ? elig.gender.join(' ').toLowerCase() : String(elig.gender || s.genderRequirement || 'all').toLowerCase();
    const genderTokens = sGender.split(/[^a-z]+/).filter(Boolean);
    const hasFemaleToken = genderTokens.some(tok => ['female', 'girl', 'women', 'woman'].includes(tok));
    const hasMaleToken = genderTokens.some(tok => ['male', 'boy', 'men', 'man'].includes(tok));
    const hasAllGender = genderTokens.some(tok => ['all', 'any', 'both'].includes(tok));
    const isFemaleRestricted = hasFemaleToken && !hasMaleToken && !hasAllGender;
    if (userGender === 'male' && isFemaleRestricted) {
      failedCriteria.push('Scheme restricted to female applicants.');
    } else if (isMinor && isFemaleRestricted && (userGender === 'all' || userGender === 'any' || !userGender)) {
      failedCriteria.push('Girl child confirmation required: Verify that the minor beneficiary is a female child.');
    }

    // 4A. Maternity / Pregnancy check (never match male or child >= 1 year old)
    const schemeGoalsRawLower = (s.goals || []).map(g => String(g).toLowerCase());
    const isMaternityOnly = schemeGoalsRawLower.some(g => g.includes('maternity'))
      && !schemeGoalsRawLower.some(g => g.includes('child health') || g.includes('medical cover') || g.includes('health assurance'));
    const isJsskInfantMaternity = schemeGoalsRawLower.includes('maternity support') && (isMinor && targetAge >= 1);
    if ((isMaternityOnly || isJsskInfantMaternity) && (userGender === 'male' || (isMinor && targetAge >= 1))) {
      failedCriteria.push('Maternal / neonatal care scheme applies to pregnant women or newborn infants.');
    }

    // 4B. Guardian & Minor Check (mirrors backend evaluate_eligibility section 6)
    const savingForVal = String(profile.saving_for || profile.savingFor || (isMinor ? 'minor' : 'self')).toLowerCase().trim();
    const rawAgeVal = profile.age !== undefined && profile.age !== null && profile.age !== '' ? Number(profile.age) : null;
    const childAgeVal = profile.child_age ?? profile.childAge;
    const hasGuardianVal = profile.has_guardian ?? profile.hasGuardian;
    const rawTgLower = (Array.isArray(s.target_groups) ? s.target_groups : []).map(g => String(g).toLowerCase().trim()).filter(Boolean);
    const catLowerVal = String(s.cat || s.category || '').toLowerCase().trim();
    const schemeIdLowerVal = String(s.scheme_id || s.id || '').toLowerCase();

    const requiresMinorGuardian = Boolean(elig.guardian_required) || schemeIdLowerVal.startsWith('ssy');
    const isMinorExclusiveGuardian = requiresMinorGuardian && (
      elig.child_age_limit != null
      || (elig.max_age != null && Number(elig.max_age) <= 18)
      || rawTgLower.some(g => ['girl_child', 'bpl_girl_children', 'children', 'minor'].includes(g))
      || catLowerVal === 'education'
      || schemeIdLowerVal.startsWith('ssy')
    );

    if (isMinorExclusiveGuardian || (isMinor && requiresMinorGuardian)) {
      if (isMinorExclusiveGuardian && savingForVal === 'self' && (rawAgeVal === null || rawAgeVal >= 18)) {
        failedCriteria.push('Scheme is exclusively for minor/child beneficiaries opened through a parent or guardian.');
      } else if (requiresMinorGuardian && hasGuardianVal === false && (isMinor || (rawAgeVal !== null && rawAgeVal < 18))) {
        failedCriteria.push('Scheme mandates account opening and operation by a natural or legal guardian.');
      }
    }
    if (elig.child_age_limit != null && (isMinor || savingForVal === 'minor' || savingForVal === 'children' || savingForVal === 'daughter')) {
      const effectiveChildAgeVal = (childAgeVal !== undefined && childAgeVal !== null && childAgeVal !== '')
        ? Number(childAgeVal)
        : (rawAgeVal !== null && rawAgeVal < 18 ? rawAgeVal : null);
      if (effectiveChildAgeVal !== null && effectiveChildAgeVal > Number(elig.child_age_limit)) {
        failedCriteria.push(`Child age (${effectiveChildAgeVal} yrs) exceeds statutory maximum limit of ${elig.child_age_limit} years.`);
      }
    }

    // 5. Occupation, Employment Status & Target-Group Exclusions check
    const userOcc = String(profile.occupation || '').toLowerCase().trim();
    const userPersona = String(profile.persona || profile.life_stage || '').toLowerCase().trim();
    const isSalaried = ['salaried', 'private', 'employee', 'corporate', 'it', 'formal', 'banker', 'tech', 'executive', 'clerk', 'manager', 'staff'].some(w => userOcc.includes(w));
    const isMinorBeneficiary = isMinor || savingForVal === 'minor' || savingForVal === 'children' || savingForVal === 'daughter' || (rawAgeVal !== null && rawAgeVal < 18);
    const isExplicitStudent = (
      userOcc.includes('student')
      || userOcc.includes('scholar')
      || Boolean(profile.is_student)
      || (
        userPersona === 'students'
        && !isSalaried
        && !['farmer', 'agri', 'retired', 'senior', 'homemaker', 'unemployed'].some(w => userOcc.includes(w))
      )
    );

    const exclOccs = (elig.excluded_occupations || []).map(e => String(e).toLowerCase().trim());
    if (exclOccs.length > 0 && exclOccs.some(e => userOcc.includes(e) || e.includes(userOcc))) {
      failedCriteria.push(`Not eligible based on occupational criteria: Scheme explicitly excludes '${userOcc}' applicants.`);
    }

    const reqOccs = (elig.occupation || []).map(o => String(o).toLowerCase().trim()).filter(o => !['any', 'all', 'general_public', ''].includes(o));
    if (reqOccs.length > 0) {
      if (reqOccs.some(r => r.includes('student'))) {
        if (!isExplicitStudent && !isMinorBeneficiary) {
          failedCriteria.push(`Occupational mismatch: Scheme requires enrolled student or minor beneficiary, applicant is '${userOcc || 'adult'}'.`);
        }
      } else if (userOcc && !reqOccs.some(req => req.includes(userOcc) || userOcc.includes(req))) {
        // If occupation is salaried but scheme is for farmer/unorganised, give a clearer message
        if (isSalaried && (reqOccs.some(r => r.includes('farmer')) || reqOccs.some(r => r.includes('unorganised')))) {
          failedCriteria.push("Not eligible based on occupational criteria: Scheme is reserved for specific non-salaried occupations; formal salaried employees are ineligible.");
        } else {
          failedCriteria.push(`Not eligible based on occupational criteria: Applicant's occupation does not match the required categories.`);
        }
      }
    } else if (rawTgLower.length > 0) {
      const openGroups = new Set([
        'general_public', 'small_savers', 'first_time_savers', 'bank_account_holders',
        'unbanked_citizens', 'rural_urban_citizens', 'families', 'parents',
        'first_time_home_buyers', 'women_co_owners', 'patients', 'consumers'
      ]);
      const studentGroups = new Set([
        'student', 'students', 'higher_education_students', 'technical_students',
        'meritorious_students', 'ews_students',
        'science_students', 'phd_scholars', 'phd_students', 'iit_iisc_researchers',
        'meritorious_graduates', 'obc_researchers', 'girl_students', 'school_students',
        'college_students', 'meritorious_college_students', 'sc_students', 'st_students',
        'obc_students', 'minority_students', 'obc_ebc_dnt_students',
        'premier_institute_students', 'foreign_university_students', 'top_quality_heis_students',
        'cbse_students', 'single_girl_children', 'primary_students', 'upper_primary_students',
        'balvatika_children', 'government_school_children', 'government_school_girls',
        'college_girls', 'ba_bsc_bcom_students'
      ]);
      const higherEdOnlyGroups = new Set([
        'phd_scholars', 'phd_students', 'iit_iisc_researchers',
        'meritorious_graduates', 'obc_researchers', 'foreign_university_students'
      ]);
      const childOnlyGroups = new Set([
        'girl_child', 'bpl_girl_children', 'children', 'children_0_6_years',
        'children_in_need_of_care', 'street_children', 'infants', 'sick_infants',
        'adolescents', 'adolescent_girls', 'orphans', 'covid_orphaned_children',
        'martyr_children'
      ]);
      const youthEmploymentGroups = new Set([
        'youth', 'job_seekers', 'school_dropouts', 'iti_passouts',
        'diploma_holders', 'graduates', 'rural_urban_youth', 'first_time_entrepreneurs',
        'rural_poor_youth', 'unemployed_youth', 'unemployed_graduates',
        'unemployed_diploma_holders', 'educated_unemployed_youth', 'general_graduates',
        'iti_diploma_graduates', 'first_generation_entrepreneurs', 'class_12_pass',
        'school_college_dropouts', 'sc_st_youth', 'ebc_youth'
      ]);

      const tgFiltered = rawTgLower.filter(g => !openGroups.has(g) && !['any', 'all', 'none'].includes(g));
      const hasOpenPublic = rawTgLower.includes('general_public');
      const hasStudentTg = tgFiltered.some(g => studentGroups.has(g));
      const hasYouthTg = tgFiltered.some(g => youthEmploymentGroups.has(g));
      const hasChildTg = tgFiltered.some(g => childOnlyGroups.has(g));
      const hasStartupTg = tgFiltered.some(g => g === 'startups' || g === 'msme_innovators');

      if (hasStudentTg && !hasOpenPublic && !(catLowerVal === 'employment' && hasYouthTg) && !(catLowerVal === 'business' && hasStartupTg)) {
        const effectiveMinorAge = (childAgeVal !== undefined && childAgeVal !== null && childAgeVal !== '') ? Number(childAgeVal) : rawAgeVal;
        const isYoungMinorOnly = (
          (savingForVal === 'minor' || savingForVal === 'children' || savingForVal === 'daughter')
          && effectiveMinorAge !== null
          && effectiveMinorAge < 17
          && tgFiltered.some(g => higherEdOnlyGroups.has(g))
          && !isExplicitStudent
        );
        if (isYoungMinorOnly) {
          failedCriteria.push(`Stage mismatch: Fellowship/research scheme targets higher-education/PhD scholars, whereas child age is ${effectiveMinorAge} yrs.`);
        } else if (!isExplicitStudent && !isMinorBeneficiary) {
          failedCriteria.push(`Occupational mismatch: Scholarship/student scheme requires enrolled student or minor beneficiary, applicant is '${userOcc || 'adult'}'.`);
        }
      } else if (hasChildTg && !hasOpenPublic) {
        if (!isMinorBeneficiary) {
          failedCriteria.push('Child-benefit mismatch: Scheme is specifically intended for minor or girl-child beneficiaries.');
        }
      } else if (hasYouthTg) {
        const isYouthEligible = (
          ['student', 'youth', 'seeker', 'unemployed', 'business', 'self', 'unorganized', 'unorganised'].some(k => userOcc.includes(k))
          || ['students', 'student', 'young_adults', 'young_adult', 'unemployed', 'job_seeker', 'women'].includes(userPersona)
          || (rawAgeVal !== null && rawAgeVal <= 40 && !isSalaried)
        );
        if (!isYouthEligible) {
          failedCriteria.push('Occupational mismatch: Scheme primarily targets youth, job seekers, or first-time entrepreneurs.');
        }
      }
    }

    // 6. Category filter
    if (categoryFilter && categoryFilter.toLowerCase() !== 'all') {
      const cat = (s.category || '').toLowerCase();
      if (!cat.includes(categoryFilter.toLowerCase())) {
        continue;
      }
    }

    const goalsList = (s.goals || []).map(g => String(g).toLowerCase());
    const tagsList = (s.tags || []).map(t => String(t).toLowerCase());
    const catStr = String(s.category || s.cat || '').toLowerCase();
    const subCatStr = String(s.sub_category || '').toLowerCase();

    const matchesGoalKey = (targetKey) => (
      goalsList.some(g => g === targetKey
        || (targetKey === 'education' && (g.includes('child education') || g.includes('education') || g.includes('skill')))
        || (targetKey === 'child_education' && (g.includes('child education') || g.includes('education')))
        || (targetKey === 'health' && (g.includes('health') || g.includes('medical') || g.includes('child health')))
        || (targetKey === 'wealth' && (g.includes('wealth') || g.includes('savings') || g.includes('financial inclusion')))
        || (targetKey === 'marriage' && g.includes('marriage'))
        || (targetKey === 'retirement' && (g.includes('retirement') || g.includes('pension')))
        || (targetKey === 'employment' && (g.includes('employment') || g.includes('skill') || g.includes('livelihood')))
        || (targetKey === 'business' && (g.includes('business') || g.includes('entrepreneur') || g.includes('self employment')))
        || (targetKey === 'tax' && g.includes('tax'))
        || (targetKey === 'farming' && (g.includes('agri') || g.includes('farm')))
        || (targetKey === 'housing' && (g.includes('housing') || g.includes('home')))
        || (targetKey === 'emergency' && (g.includes('emergency') || g.includes('insurance') || g.includes('short')))
      )
      || (targetKey === 'health' && catStr.includes('health'))
      || (targetKey === 'wealth' && catStr.includes('savings'))
      || (targetKey === 'retirement' && (catStr.includes('pension') || subCatStr.includes('pension') || catStr.includes('social security')))
      || (targetKey === 'employment' && (catStr.includes('employment') || subCatStr.includes('skill')))
      || (targetKey === 'business' && catStr.includes('business'))
      || (targetKey === 'farming' && catStr.includes('agri'))
      || (targetKey === 'housing' && catStr.includes('housing'))
    );

    const matchesGoalDirectly = matchesGoalKey(userGoal);

    if (failedCriteria.length > 0) {
      rejectedSchemes.push({ scheme_id: s.id || s.scheme_id, name: s.name, failedCriteria });
      if (matchesGoalDirectly) {
        goalRelevantFailedReasons.push(...failedCriteria);
      }
      continue;
    }

    // Scoring Engine (goal-specific relevance separated cleanly from statutory eligibility)
    let goalScore = 20;

    if (matchesGoalDirectly) {
      goalScore = 95;
      if (isMinor && (userGoal === 'education' || userGoal === 'child_education' || userGoal === 'marriage') && (s.id === 'ssy' || s.scheme_id === 'ssy_001' || catStr.includes('education'))) {
        goalScore = 99;
      } else if (isMinor && userGoal === 'health' && catStr.includes('health')) {
        goalScore = 98;
      }
    } else if (isMinor && (userGoal === 'education' || userGoal === 'child_education') && (s.id === 'ppf' || s.scheme_id === 'ppf_001')) {
      // PPF Minor legitimately supports long-term child education savings as a multi-goal instrument
      goalScore = 88;
    } else if (
      (userGoal === 'education' && catStr.includes('financial inclusion'))
      || ((userGoal === 'education' || userGoal === 'marriage') && catStr.includes('savings'))
      || (userGoal === 'emergency' && (catStr.includes('health') || catStr.includes('savings')))
    ) {
      // Supplementary savings/corpus option rather than a primary goal match
      goalScore = 48;
    }

    // Budget match
    const minContrib = s.financial?.minimum_contribution || s.minimumContribution || 0;
    const maxContrib = s.financial?.maximum_contribution || s.maximumContribution || Infinity;
    let budgetScore = 90;
    if (monthlyBudget >= minContrib && monthlyBudget <= maxContrib) {
      budgetScore = 96;
    } else if (monthlyBudget < minContrib) {
      budgetScore = 65;
    }

    // Horizon match
    const lockIn = s.financial?.lock_in_years !== undefined ? s.financial.lock_in_years : (s.lockInYears || 0);
    let horizonScore = 85;
    if (Math.abs(horizonYears - lockIn) <= 3) {
      horizonScore = 95;
    } else if (horizonYears >= lockIn) {
      horizonScore = 90;
    }

    // Tax match
    const hasTaxBenefit = (s.taxBenefit || s.benefits?.tax_benefit || '').length > 0;
    const taxScore = (taxPref && hasTaxBenefit) ? 95 : 85;

    // Secondary goals bonus & preference details refinement
    const matchedSecondaryGoals = otherGoals.filter((og) => matchesGoalKey(og));
    const secondaryBonus = Math.min(6, matchedSecondaryGoals.length * 3);

    let detailBonus = 0;
    const riskPref = String(goalDetails.riskPreference || '').toLowerCase();
    const idLower = String(s.scheme_id || s.id || '').toLowerCase();
    if (riskPref === 'growth_market_linked' && (idLower.includes('sgb') || idLower.includes('nps'))) {
      detailBonus += 4;
    }
    if (goalDetails.taxRegime === 'old_regime' && hasTaxBenefit) {
      detailBonus += 2;
    }

    // Total Composite Fit Score
    const fitScore = Math.round(
      goalScore * 0.35 +
      budgetScore * 0.25 +
      horizonScore * 0.20 +
      taxScore * 0.20 +
      secondaryBonus +
      detailBonus
    );

    eligibleSchemes.push({
      ...s,
      fitScore: Math.min(fitScore, 99),
      goalScore,
      budgetScore,
      horizonScore,
      taxScore,
      matchedSecondaryGoals
    });
  }

  // Separate strong goal-aligned matches from eligible-but-unrelated (closest_fits) options
  const strongMatches = eligibleSchemes.filter((s) => s.goalScore >= 60);
  const potentialMatches = eligibleSchemes.filter((s) => s.goalScore >= 45 && s.goalScore < 60);

  strongMatches.sort((a, b) => (b.goalScore - a.goalScore) || (b.fitScore - a.fitScore));
  potentialMatches.sort((a, b) => (b.goalScore - a.goalScore) || (b.fitScore - a.fitScore));

  const topExact = strongMatches.slice(0, 6);
  const topPotential = potentialMatches.slice(0, 3);
  const formatUiItem = (item) => {
    const fin = item.financial || {};
    const ben = item.benefits || {};
    const nameStr = typeof item.name === 'object' ? (item.name.en || Object.values(item.name)[0]) : item.name;
    const itemCat = String(item.category || '').toLowerCase();
    const itemIdLower = String(item.scheme_id || item.id || '').toLowerCase();
    const productType = itemIdLower.includes('sgb') || itemIdLower.includes('nps')
      ? 'market_linked'
      : (itemCat.includes('insurance') || itemIdLower.includes('bima')
        ? 'insurance'
        : (itemCat.includes('saving') || itemCat.includes('pension') || ['ssy', 'ssy_001', 'ppf', 'ppf_001', 'scss', 'scss_001', 'apy', 'apy_001'].includes(itemIdLower)
          ? 'government_savings'
          : 'government_scheme'));

    return {
      id: item.id || item.scheme_id,
      scheme_id: item.scheme_id || item.id,
      name: nameStr,
      short_name: item.short_name || item.shortName || nameStr,
      category: item.category,
      sub_category: item.sub_category,
      product_type: productType,
      operational_status: item.active === false ? 'closed_to_new_applicants' : 'operational',
      application_window_status: item.active === false ? 'closed' : (item.application_url ? 'open' : 'unknown'),
      source_mode: 'offline_fallback',
      fit_score: item.fitScore,
      fitScore: item.fitScore,
      short_description: item.short_description || item.descriptionSimple || ben.summary || 'Government scheme.',
      full_description: item.full_description || item.description || ben.summary,
      descriptionSimple: item.descriptionSimple || item.short_description || ben.summary,
      authority: item.authority || item.officialAuthority || 'Government of India',
      officialAuthority: item.officialAuthority || item.authority || 'Government of India',
      official_url: item.official_url || item.officialSourceUrl || 'https://india.gov.in',
      officialSourceUrl: item.officialSourceUrl || item.official_url || 'https://india.gov.in',
      application_url: item.application_url || null,
      last_verified_date: item.last_verified_date || item.lastVerifiedDate || null,
      lastVerifiedDate: item.lastVerifiedDate || item.last_verified_date || null,
      benefits: {
        interest_rate: ben.interest_rate || item.currentInterestRate || ben.amount || 'Statutory Benefit',
        summary: ben.summary || item.descriptionSimple
      },
      currentInterestRate: item.currentInterestRate || ben.interest_rate || ben.amount || 'Statutory Yield',
      financial: {
        minimum_contribution: fin.minimum_contribution || item.minimumContribution || 500,
        maximum_contribution: fin.maximum_contribution || item.maximumContribution || null,
        lock_in_years: fin.lock_in_years !== undefined ? fin.lock_in_years : (item.lockInYears || 0),
        tax_treatment: fin.tax_treatment || item.taxBenefit || 'Statutory Provisions'
      },
      eligibility: item.eligibility || {},
      why_it_fits: [
        `Evaluated for your ${goal.goal || 'financial'} goal using the bundled offline dataset (verify latest national & state updates when online).`,
        ...(item.matchedSecondaryGoals?.length
          ? [`Also supports secondary goal(s): ${item.matchedSecondaryGoals.map((g) => g.replace(/_/g, ' ')).join(', ')}.`]
          : []),
      ].join(' '),
      match_reasons: [
        `Aligned with primary goal: ${goal.goal || userGoal}`,
        ...(item.matchedSecondaryGoals?.length
          ? [`Also supports your secondary goal(s): ${item.matchedSecondaryGoals.map((g) => g.replace(/_/g, ' ')).join(', ')}.`]
          : []),
      ],
      breakdown: {
        goal_score: item.goalScore,
        monthly_budget_score: item.budgetScore,
        time_horizon_score: item.horizonScore,
        liquidity_score: 85,
        tax_preference_score: item.taxScore,
        eligibility_score: 100
      }
    };
  };

  const uiRecommendations = topExact.map(formatUiItem);
  const uiClosestFits = topPotential.map((item) => ({
    ...formatUiItem(item),
    match_tier: 'potential',
    missing_information: [
      item.category && String(item.category).toLowerCase().includes('saving')
        ? 'General government-backed savings option for long-term corpus planning (not a dedicated welfare grant for this goal).'
        : 'Partial goal alignment — review official scheme conditions carefully.',
    ],
  }));

  const dedupGoalReasons = [...new Set(goalRelevantFailedReasons)];
  const finalFailedReasons = dedupGoalReasons.length > 0
    ? dedupGoalReasons.slice(0, 6)
    : (uiRecommendations.length === 0
      ? [`No bundled offline scheme matched '${goal.goal || userGoal}' for this beneficiary profile. Connect to the backend catalog for nationwide central, state, and UT schemes.`]
      : []);

  const recId = `local_rec_${Date.now()}`;
  return {
    recommendation_id: recId,
    status: 'success',
    data_source: 'offline_fallback',
    recommendation_type: uiRecommendations.length > 0 ? 'exact_match' : 'no_exact_match',
    explanation: uiRecommendations.length > 0
      ? `Found ${uiRecommendations.length} matching options from the bundled offline dataset (connect to the backend catalog for nationwide central, state, and UT schemes).`
      : 'No exact match found in the bundled offline dataset. Showing closest potential savings/corpus options.',
    exact_matches: uiRecommendations,
    closest_matches: uiClosestFits,
    rejected_schemes: rejectedSchemes,
    review_required: [],
    total_evaluated: MOCK_SCHEMES.length,
    total_eligible: uiRecommendations.length,
    total_ineligible: rejectedSchemes.length,
    recommendations: uiRecommendations,
    closest_fits: uiClosestFits,
    failed_reasons: finalFailedReasons,
  };
}
