
import React, { useState } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { Navbar } from '../components/layout/Navbar';
import { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';
import { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';
import { LIFE_STAGE_PERSONAS } from '../data/mockSchemes';
import { INDIAN_STATES, INDIAN_UNION_TERRITORIES } from '../data/indiaJurisdictions';
import {
  isGoalCompatible,
  reconcileGoalsForProfile,
  getSuggestedOccupationForLifeStage,
  getLifeStagesForBeneficiary,
  resolveInitialProfileSelections,
  transitionBeneficiarySelection,
  resolveLifeStageForBeneficiary,
  isMinorBeneficiary,
} from '../utils/goalCompatibility';
import { useProfileConfig } from '../hooks/useProfileConfig';
import { Users, ArrowRight, ArrowLeft, CheckCircle2, AlertCircle } from 'lucide-react';
import { Footer } from '../components/layout/Footer';
import { useLanguage } from '../context/LanguageContext';

export const ProfilePage = () => {
  const navigate = useNavigate();
  const { t, currentLang } = useLanguage();

  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);
  const urlPersona = searchParams.get('persona');

  const savedProfile = (() => {
    try {
      const parsed = JSON.parse(sessionStorage.getItem('sanchay_profile') || '{}');
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch (_err) {
      return {};
    }
  })();

  const initialSelection = resolveInitialProfileSelections({ urlPersona, savedProfile });

  const profileConfig = useProfileConfig(searchParams);

  const [savingFor, setSavingFor] = useState(initialSelection.savingFor);
  const [selectedPersona, setSelectedPersona] = useState(initialSelection.selectedPersona);
  const [adultPersona, setAdultPersona] = useState(initialSelection.adultPersona);
  const [minorPersona, setMinorPersona] = useState(initialSelection.minorPersona);
  const [age, setAge] = useState(savedProfile.age !== undefined ? savedProfile.age : 25);
  const [ageTouched, setAgeTouched] = useState(savedProfile.age_confirmed === true);
  const [gender, setGender] = useState(savedProfile.gender || 'all');

  // Prefer the explicitly saved child gender.
  // For older minor profiles, fall back to the legacy gender field.
  const initialChildGender =
    savedProfile.child_gender ||
    savedProfile.childGender ||
    (
      isMinorBeneficiary(initialSelection.savingFor)
        ? savedProfile.gender
        : null
    ) ||
    'all';

  const [childGender, setChildGender] = useState(initialChildGender);

  const [residencyStatus, setResidencyStatus] = useState(savedProfile.residency_status || savedProfile.residencyStatus || 'resident');
  const [residencyTouched, setResidencyTouched] = useState(savedProfile.residency_confirmed === true);
  const [state, setState] = useState(savedProfile.state || 'All India / Central');
  const [annualIncome, setAnnualIncome] = useState(savedProfile.annual_income ?? savedProfile.income ?? '');
  // Keep unknown separate from No: APY needs an explicit taxpayer declaration.
  const [incomeTaxPayerStatus, setIncomeTaxPayerStatus] = useState(
    savedProfile.is_income_tax_payer === true
      ? 'yes'
      : savedProfile.is_income_tax_payer === false
        ? 'no'
        : 'unknown'
  );
  const [occupation, setOccupation] = useState(savedProfile.occupation || 'salaried');
  const [residenceType, setResidenceType] = useState(savedProfile.residence_type || 'all');
  const [socialCategory, setSocialCategory] = useState(savedProfile.social_category || 'all');
  const [maritalStatus, setMaritalStatus] = useState(savedProfile.marital_status || 'all');
  const [hasDisability, setHasDisability] = useState(Boolean(savedProfile.has_disability));
  const [hasGuardian, setHasGuardian] = useState(initialSelection.hasGuardian);
  const [childAge, setChildAge] = useState(initialSelection.childAge);
  const [occupationTouched, setOccupationTouched] = useState(savedProfile.occupation_confirmed === true);

  const visibleLifeStages = getLifeStagesForBeneficiary(savingFor);

  const handleSelectSavingFor = (nextSavingFor) => {
    const nextState = transitionBeneficiarySelection({
      currentSavingFor: savingFor,
      nextSavingFor,
      selectedPersona,
      adultPersona,
      minorPersona,
      childAge,
    });

    setSavingFor(nextState.savingFor);
    setAdultPersona(nextState.adultPersona);
    setMinorPersona(nextState.minorPersona);
    setSelectedPersona(nextState.selectedPersona);
  };

  const handleSelectLifeStage = (stageId) => {
    const resolved = resolveLifeStageForBeneficiary(stageId, savingFor, childAge);
    setSelectedPersona(resolved);

    if (isMinorBeneficiary(savingFor)) {
      setMinorPersona(resolved);
    } else {
      setAdultPersona(resolved);

      if (!occupationTouched) {
        setOccupation(getSuggestedOccupationForLifeStage(resolved, occupation));
      }
    }
  };

  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  const occupationsList = [
    { id: 'salaried', label: currentLang === 'hi' ? 'वेतनभोगी / पेशेवर (Salaried)' : currentLang === 'mr' ? 'पगारदार / व्यावसायिक (Salaried)' : currentLang === 'bn' ? 'চাকরিজীবী / পেশাদার (Salaried)' : currentLang === 'te' ? 'ఉద్యోగి / నిపుణులు (Salaried)' : 'Salaried / Professional' },
    { id: 'student', label: currentLang === 'hi' ? 'विद्यार्थी (Student)' : currentLang === 'mr' ? 'विद्यार्थी (Student)' : currentLang === 'bn' ? 'শিক্ষার্থী (Student)' : currentLang === 'te' ? 'విద్యార్థి (Student)' : 'Student' },
    { id: 'farmer', label: currentLang === 'hi' ? 'किसान / कृषि (Farmer)' : currentLang === 'mr' ? 'शेतकरी / कृषी (Farmer)' : currentLang === 'bn' ? 'কৃষক / কৃষি (Farmer)' : currentLang === 'te' ? 'రైతు / వ్యవసాయం (Farmer)' : 'Farmer / Agriculturalist' },
    { id: 'business', label: currentLang === 'hi' ? 'स्वरोजगार / सूक्ष्म व्यवसाय (Self-Employed)' : currentLang === 'mr' ? 'स्वयंरोजगार / सूक्ष्म व्यवसाय' : currentLang === 'bn' ? 'স্বনির্ভর / ক্ষুদ্র ব্যবসা' : currentLang === 'te' ? 'స్వయం ఉపాధి / సూక్ష్మ వ్యాపారం' : 'Self-Employed / Micro Business' },
    { id: 'unorganized', label: currentLang === 'hi' ? 'असंगठित / गिग वर्कर (Gig Worker)' : currentLang === 'mr' ? 'असंघटित कामगार (Gig Worker)' : currentLang === 'bn' ? 'অসংগঠিত শ্রমিক (Gig Worker)' : currentLang === 'te' ? 'అసంఘటిత రంగ కార్మికులు' : 'Unorganised / Gig Worker' },
    { id: 'unemployed', label: currentLang === 'hi' ? 'रोजगार की तलाश / बेरोजगार (Unemployed / Job Seeker)' : currentLang === 'mr' ? 'बेरोजगार / नोकरी शोधणारा (Job Seeker)' : currentLang === 'bn' ? 'চাকরিপ্রার্থী / বেকার (Job Seeker)' : currentLang === 'te' ? 'నిరుద్యోగి / ఉద్యోగ అన్వేషకుడు' : 'Unemployed / Job Seeker' },
    { id: 'homemaker', label: currentLang === 'hi' ? 'गृहणी (Homemaker)' : currentLang === 'mr' ? 'गृहिणी (Homemaker)' : currentLang === 'bn' ? 'গৃহিনী (Homemaker)' : currentLang === 'te' ? 'గృహిణి (Homemaker)' : 'Homemaker' },
    { id: 'retired', label: currentLang === 'hi' ? 'सेवानिवृत्त वरिष्ठ नागरिक (Retired)' : currentLang === 'mr' ? 'सेवानिवृत्त ज्येष्ठ नागरिक' : currentLang === 'bn' ? 'অবসরপ্রাপ্ত প্রবীণ' : currentLang === 'te' ? 'పదవీ విరమణ పొందిన సీనియర్' : 'Retired Senior' },
  ];

  const statesList = [
    'All India / Central',
    ...INDIAN_STATES.map((s) => s.name),
    ...INDIAN_UNION_TERRITORIES.map((ut) => ut.name),
  ];

  const handleNext = (e) => {
    e.preventDefault();

    if (age === '' || isNaN(age) || age < 0 || age > 120) {
      setErrorMessage(currentLang === 'hi' ? 'कृपया 0 से 120 वर्ष के बीच एक मान्य आयु दर्ज करें।' : 'Please enter a valid age between 0 and 120 years.');
      return;
    }

    setErrorMessage('');

    // Normalize hidden state to prevent stale data leakage.
    const finalSavingFor = profileConfig.showSavingFor ? savingFor : 'self';
    const isMinorMode = isMinorBeneficiary(finalSavingFor);
    const activeLifeStage = resolveLifeStageForBeneficiary(selectedPersona, finalSavingFor, childAge);
    const adultOccLower = String(occupation || '').toLowerCase().trim();

    const profileData = {
      persona: activeLifeStage,
      life_stage: activeLifeStage,
      saving_for: finalSavingFor,
      savingFor: finalSavingFor,
      age: Number(age),
      age_confirmed: ageTouched || savedProfile.age_confirmed === true,

      // Applicant / account holder gender.
      gender,

      // Minor beneficiary gender. Never populate this for adult profiles.
      child_gender: isMinorMode ? childGender : null,

      residency_status: residencyStatus,
      residency_confirmed: residencyTouched || savedProfile.residency_confirmed === true,
      residency: residencyStatus === 'nri' ? 'NRI' : 'Resident Indian',
      state: state === 'All India / Central' ? null : state,
      annual_income: annualIncome === '' || annualIncome === null || annualIncome === undefined ? null : Number(annualIncome),
      income: annualIncome === '' || annualIncome === null || annualIncome === undefined ? null : Number(annualIncome),
      is_income_tax_payer:
        incomeTaxPayerStatus === 'yes'
          ? true
          : incomeTaxPayerStatus === 'no'
            ? false
            : null,
      occupation,
      occupation_confirmed: occupationTouched || savedProfile.occupation_confirmed === true,
      residence_type: residenceType !== 'all' ? residenceType : null,
      social_category: socialCategory !== 'all' ? socialCategory : null,
      marital_status: maritalStatus !== 'all' ? maritalStatus : null,
      has_disability: Boolean(hasDisability),
      is_student: isMinorMode
        ? (activeLifeStage === 'school_child' || activeLifeStage === 'teen_student')
        : (
          adultOccLower === 'student'
          || (
            (activeLifeStage === 'students' || activeLifeStage === 'student')
            && !['salaried', 'farmer', 'retired', 'homemaker', 'unemployed'].includes(adultOccLower)
          )
        ),
      is_unemployed: !isMinorMode && (adultOccLower === 'unemployed' || activeLifeStage === 'unemployed'),
      is_farmer: !isMinorMode && (adultOccLower === 'farmer' || activeLifeStage === 'rural' || activeLifeStage === 'farmers'),
      is_senior: !isMinorMode && (Number(age) >= 60 || activeLifeStage === 'seniors'),
      has_guardian: isMinorMode ? hasGuardian : true,
      child_age: isMinorMode ? Number(childAge) : null
    };

    // Preserve previous compatible primary & secondary goals; remove only invalid selections.
    try {
      const existingGoal = JSON.parse(sessionStorage.getItem('sanchay_goal') || '{}');

      if (existingGoal?.goal || Array.isArray(existingGoal?.other_goals)) {
        const reconciled = reconcileGoalsForProfile(
          {
            primaryGoal: existingGoal.goal || '',
            otherGoals: existingGoal.other_goals || existingGoal.secondary_goals || [],
          },
          profileData
        );

        if (!reconciled.primaryGoal && reconciled.otherGoals.length === 0) {
          sessionStorage.removeItem('sanchay_goal');
          sessionStorage.removeItem('sanchay_goal_plan');
        } else {
          if (!reconciled.primaryGoal) {
            sessionStorage.removeItem('sanchay_goal_plan');
          }

          sessionStorage.setItem(
            'sanchay_goal',
            JSON.stringify({
              goal: reconciled.primaryGoal,
              other_goals: reconciled.otherGoals,
              removed_goals: reconciled.removedGoals,
            })
          );
        }
      }
    } catch (_err) {
      sessionStorage.removeItem('sanchay_goal');
    }

    sessionStorage.setItem('sanchay_profile', JSON.stringify(profileData));
    sessionStorage.removeItem('sanchay_recommendation_result');

    const schemeId = searchParams.get('schemeId');
    navigate('/goal' + (schemeId ? `?schemeId=${schemeId}` : ''));
  };

  return (
    <div className="min-h-screen bg-[#060b08] text-slate-100 flex flex-col selection:bg-emerald-600 selection:text-white">
      <Navbar />

      <main className="flex-1 py-10 sm:py-16">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">

          {/* Step Progress Bar */}
          <div className="mb-8">
            <div className="flex items-center justify-between text-xs font-mono font-bold text-slate-400 mb-2">
              <span className="text-emerald-400 uppercase tracking-widest">{t('profile.stepIndicator', 'STEP 1 OF 3')}</span>
              <span className="uppercase tracking-widest text-slate-400">{t('profile.personaLabel', 'Profile & Hard Eligibility Parameters')}</span>
            </div>
            <div className="w-full h-2 bg-emerald-950/60 rounded-full overflow-hidden border border-emerald-500/20">
              <div className="w-1/3 h-full bg-emerald-500 rounded-full transition-all duration-300" />
            </div>
          </div>

          {/* Page Card Container */}
          <form onSubmit={handleNext} className="bg-[#0c1611]/90 rounded-3xl p-6 sm:p-10 shadow-2xl border border-emerald-500/20 space-y-8 backdrop-blur-sm">

            <div>
              <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-emerald-950/80 text-emerald-300 text-xs font-mono font-bold uppercase tracking-wider mb-3 border border-emerald-500/30">
                <Users className="w-3.5 h-3.5" />
                <span>{t('profile.title', 'Demographic & Statutory Profile')}</span>
              </div>
              <h1 className="font-serif font-extrabold text-3xl sm:text-4xl text-white">
                {searchParams.get('schemeId')
                  ? t('profile.applicantProfile', 'Applicant Profile')
                  : t('profile.savingFor', 'Who are you saving for?')}
              </h1>
              <p className="text-xs sm:text-sm text-slate-400 mt-2 leading-relaxed">
                {searchParams.get('schemeId')
                  ? t('profile.schemeSubtitle', "Provide the details required to check this scheme's eligibility.")
                  : t('profile.subtitle', 'Provide statutory details so the rule engine can evaluate mandatory eligibility criteria.')}
              </p>
            </div>

            {/* Question: Saving for Self or Minor? */}
            {profileConfig.showSavingFor && (
              <div className="p-5 rounded-2xl bg-[#08120d] border border-emerald-500/15">
                <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-3">
                  {t('profile.savingFor', 'Account Beneficiary')}
                </label>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => handleSelectSavingFor('self')}
                    className={`p-4 rounded-xl border text-left font-bold text-sm transition-all flex items-center justify-between cursor-pointer ${
                      savingFor === 'self'
                        ? 'bg-emerald-950/80 border-emerald-500 text-white shadow-xs ring-2 ring-emerald-500/20'
                        : 'bg-[#060b08] border-emerald-500/20 text-slate-400 hover:border-emerald-500/40 hover:text-slate-200'
                    }`}
                  >
                    <div>
                      <span className="block text-white font-serif">{t('profile.forSelf', 'Saving for Myself / Family')}</span>
                      <span className="text-[11px] text-slate-400 font-normal">Adult applicant (PPF, APY, SCSS, NSC, KVP)</span>
                    </div>
                    {savingFor === 'self' && <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />}
                  </button>

                  <button
                    type="button"
                    onClick={() => handleSelectSavingFor('minor')}
                    className={`p-4 rounded-xl border text-left font-bold text-sm transition-all flex items-center justify-between cursor-pointer ${
                      savingFor === 'minor'
                        ? 'bg-emerald-950/80 border-emerald-500 text-white shadow-xs ring-2 ring-emerald-500/20'
                        : 'bg-[#060b08] border-emerald-500/20 text-slate-400 hover:border-emerald-500/40 hover:text-slate-200'
                    }`}
                  >
                    <div>
                      <span className="block text-white font-serif">{t('profile.forMinor', 'Saving for Minor / Child')}</span>
                      <span className="text-[11px] text-slate-400 font-normal">Operated by Natural/Legal Guardian (SSY, PPF Minor)</span>
                    </div>
                    {savingFor === 'minor' && <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />}
                  </button>
                </div>

                {/* Child Age, Child Gender + Guardian Toggle if Minor */}
                {savingFor === 'minor' && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4 pt-4 border-t border-emerald-500/15">

                    {profileConfig.showChildAge && (
                      <div>
                        <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                          {t('profile.childAgeLabel', 'Child Age (Years)')}
                        </label>
                        <input
                          type="number"
                          min="0"
                          max="17"
                          value={childAge}
                          onChange={(e) => setChildAge(Number(e.target.value))}
                          className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-sm font-bold text-white focus:outline-none focus:border-emerald-400"
                        />
                      </div>
                    )}

                    <div>
                      <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                        Child Gender
                      </label>
                      <select
                        value={childGender}
                        onChange={(e) => setChildGender(e.target.value)}
                        className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-sm font-semibold text-white focus:outline-none focus:border-emerald-400 cursor-pointer"
                      >
                        <option value="all">Prefer not to specify</option>
                        <option value="female">Female</option>
                        <option value="male">Male</option>
                      </select>
                      <p className="text-[10px] text-slate-500 mt-1">
                        Used for schemes whose eligibility depends on the child's gender.
                      </p>
                    </div>

                    {profileConfig.showGuardian && (
                      <div>
                        <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                          {t('profile.guardianLabel', 'Guardian Representation')}
                        </label>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => setHasGuardian(true)}
                            className={`px-3 py-2 rounded-xl text-xs font-bold cursor-pointer ${hasGuardian ? 'bg-emerald-600 text-white' : 'bg-[#060b08] text-slate-300 border border-emerald-500/25'}`}
                          >
                            {t('profile.guardianYes', 'Guardian Available')}
                          </button>
                          <button
                            type="button"
                            onClick={() => setHasGuardian(false)}
                            className={`px-3 py-2 rounded-xl text-xs font-bold cursor-pointer ${!hasGuardian ? 'bg-red-600 text-white' : 'bg-[#060b08] text-slate-300 border border-emerald-500/25'}`}
                          >
                            {t('profile.guardianNo', 'No Guardian')}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Life Stage Persona Selection */}
            {profileConfig.showPersona && (
              <div>
                <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-3">
                  {isMinorBeneficiary(savingFor)
                    ? t('profile.childPersonaLabel', 'Select Child Life Stage')
                    : t('profile.personaLabel', 'Select Life Stage')}
                </label>

                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                  {visibleLifeStages.map((p) => {
                    const isSelected = selectedPersona === p.id;

                    return (
                      <button
                        type="button"
                        key={p.id}
                        onClick={() => handleSelectLifeStage(p.id)}
                        className={`p-4 rounded-2xl text-left border transition-all duration-200 flex flex-col justify-between cursor-pointer ${
                          isSelected
                            ? 'border-emerald-500 bg-emerald-950/60 shadow-xs ring-2 ring-emerald-500/20'
                            : 'border-emerald-500/20 bg-[#08120d] hover:border-emerald-400/50 hover:bg-[#101e17]'
                        }`}
                      >
                        <div>
                          <div className="flex items-center justify-between mb-1.5">
                            <span className="font-serif font-bold text-sm text-white">
                              {p.title}
                            </span>
                            {isSelected && <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />}
                          </div>
                          <p className="text-[11px] text-slate-400 leading-snug">
                            {p.subtitle}
                          </p>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Form Inputs Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4 p-5 rounded-2xl bg-[#08120d] border border-emerald-500/15">

              {/* Applicant Age */}
              {profileConfig.showAge && (
                <div>
                  <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                    {t('profile.ageLabel', 'Age of Applicant *')}
                  </label>
                  <div className="flex items-center gap-2">
                    <input
                      type="number"
                      min="0"
                      max="120"
                      value={age}
                      onChange={(e) => {
                        setAgeTouched(true);
                        setAge(e.target.value === '' ? '' : Number(e.target.value));
                      }}
                      required
                      className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-sm font-bold text-white focus:outline-none focus:border-emerald-400 shadow-2xs"
                    />
                    <span className="font-mono text-xs text-slate-400 font-bold">Yrs</span>
                  </div>
                </div>
              )}

              {/* Applicant Gender */}
              {profileConfig.showGender && (
                <div>
                  <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                    {t('profile.genderLabel', 'Applicant Gender')}
                  </label>
                  <select
                    value={gender}
                    onChange={(e) => setGender(e.target.value)}
                    className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                  >
                    <option value="all">{t('profile.genderAll', 'All / Any')}</option>
                    <option value="female">{t('profile.genderFemale', 'Female')}</option>
                    <option value="male">{t('profile.genderMale', 'Male')}</option>
                  </select>
                </div>
              )}

              {/* Residency Status */}
              {profileConfig.showResidency && (
                <div>
                  <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                    {t('profile.residencyLabel', 'Residency Status')}
                  </label>
                  <select
                    value={residencyStatus}
                    onChange={(e) => {
                      setResidencyTouched(true);
                      setResidencyStatus(e.target.value);
                    }}
                    className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                  >
                    <option value="resident">{t('profile.residencyResident', 'Resident Indian')}</option>
                    <option value="nri">{t('profile.residencyNRI', 'NRI (Non-Resident Indian)')}</option>
                  </select>
                </div>
              )}

              {/* State */}
              {profileConfig.showState && (
                <div>
                  <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                    {t('profile.stateLabel', 'State of Residence')}
                  </label>
                  <select
                    value={state}
                    onChange={(e) => setState(e.target.value)}
                    className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                  >
                    {statesList.map(st => (
                      <option key={st} value={st}>{st}</option>
                    ))}
                  </select>
                </div>
              )}

              {/* Occupation */}
              {profileConfig.showOccupation && (
                <div>
                  <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                    {t('profile.occLabel', 'Occupation')}
                  </label>
                  <select
                    value={occupation}
                    onChange={(e) => {
                      setOccupationTouched(true);
                      setOccupation(e.target.value);
                    }}
                    className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                  >
                    {occupationsList.map(o => (
                      <option key={o.id} value={o.id}>{o.label}</option>
                    ))}
                  </select>
                </div>
              )}

              {/* Annual Income */}
              {profileConfig.showIncome && (
                <div>
                  <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                    {t('profile.incomeLabel', 'Annual Household Income (₹)')}
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="25000"
                    value={annualIncome}
                    onChange={(e) => setAnnualIncome(Number(e.target.value))}
                    className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-sm font-bold text-white focus:outline-none focus:border-emerald-400 shadow-2xs"
                  />
                </div>
              )}

              {/* APY statutory declaration: salary/income alone does not determine taxpayer status. */}
              <div>
                <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                  Income-tax payer status (for APY eligibility)
                </label>
                <select
                  value={incomeTaxPayerStatus}
                  onChange={(e) => setIncomeTaxPayerStatus(e.target.value)}
                  className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                >
                  <option value="unknown">Not sure / Prefer not to say</option>
                  <option value="yes">Yes, I am or have been an income-tax payer</option>
                  <option value="no">No, I have never been an income-tax payer</option>
                </select>
                <p className="mt-1 text-[11px] text-slate-400">
                  This is a separate declaration. Annual income or being salaried does not by itself mean you are an income-tax payer.
                </p>
              </div>

              {/* Optional Residence Type */}
              <div>
                <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                  {t('profile.residenceTypeLabel', 'Residence Type (Optional)')}
                </label>
                <select
                  value={residenceType}
                  onChange={(e) => setResidenceType(e.target.value)}
                  className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                >
                  <option value="all">Any / Not Specified</option>
                  <option value="rural">Rural Area</option>
                  <option value="urban">Urban / City Area</option>
                </select>
              </div>

              {/* Optional Social Category */}
              <div>
                <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                  {t('profile.socialCategoryLabel', 'Social Category (Optional)')}
                </label>
                <select
                  value={socialCategory}
                  onChange={(e) => setSocialCategory(e.target.value)}
                  className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                >
                  <option value="all">Prefer Not to Specify</option>
                  <option value="general">General</option>
                  <option value="sc">SC (Scheduled Caste)</option>
                  <option value="st">ST (Scheduled Tribe)</option>
                  <option value="obc">OBC</option>
                  <option value="ews">EWS</option>
                  <option value="minority">Minority</option>
                </select>
              </div>

              {/* Optional Marital Status */}
              <div>
                <label className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                  {t('profile.maritalStatusLabel', 'Marital Status (Optional)')}
                </label>
                <select
                  value={maritalStatus}
                  onChange={(e) => setMaritalStatus(e.target.value)}
                  className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 shadow-2xs cursor-pointer"
                >
                  <option value="all">Prefer Not to Specify</option>
                  <option value="single">Single</option>
                  <option value="married">Married</option>
                  <option value="widowed">Widowed</option>
                </select>
              </div>

              {/* Disability */}
              <div className="sm:col-span-2 md:col-span-3 pt-2 border-t border-emerald-500/15">
                <label className="inline-flex items-center gap-2.5 cursor-pointer text-xs font-semibold text-slate-300">
                  <input
                    type="checkbox"
                    checked={hasDisability}
                    onChange={(e) => setHasDisability(e.target.checked)}
                    className="w-4 h-4 rounded text-emerald-600 border-emerald-500/30 bg-[#060b08] focus:ring-emerald-500"
                  />
                  <span>Applicant is a Person with Disability (Divyangjan / PwD)</span>
                </label>
              </div>
            </div>

            {/* Error banner */}
            {errorMessage && (
              <div className="p-3.5 rounded-xl bg-red-950/60 text-red-300 border border-red-500/40 text-xs font-bold flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-red-400" />
                <span>{errorMessage}</span>
              </div>
            )}

            {/* Footer Navigation Actions */}
            <div className="flex items-center justify-between pt-4 border-t border-emerald-500/15">
              <Link
                to="/"
                className="inline-flex items-center gap-1.5 text-xs font-mono font-bold text-slate-400 hover:text-emerald-400 transition-colors uppercase tracking-wider"
              >
                <ArrowLeft className="w-4 h-4" />
                <span>{t('profile.backBtn', 'Back to Home')}</span>
              </Link>

              <button
                type="submit"
                className="inline-flex items-center gap-2 px-8 py-4 rounded-2xl bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold text-xs uppercase tracking-wider shadow-lg shadow-emerald-950/50 hover:-translate-y-0.5 transition-all cursor-pointer"
              >
                <span>{t('profile.continueBtn', 'Continue to Goal Selection →')}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </form>
        </div>
      </main>

      <Footer />

      <SakhiFloatingButton
        isOpen={sakhiChatOpen}
        onClick={() => setSakhiChatOpen(!sakhiChatOpen)}
      />

      {sakhiChatOpen && (
        <SakhiChatPanel
          isOpen={sakhiChatOpen}
          onClose={() => setSakhiChatOpen(false)}
          context={{
            page: 'Profile',
            profile: {
              age,
              gender,
              child_gender: isMinorBeneficiary(savingFor) ? childGender : null,
              residency_status: residencyStatus,
              state,
              annual_income: annualIncome,
              is_income_tax_payer:
                incomeTaxPayerStatus === 'yes'
                  ? true
                  : incomeTaxPayerStatus === 'no'
                    ? false
                    : null,
              occupation,
              saving_for: savingFor,
              has_guardian: hasGuardian,
              child_age: childAge
            }
          }}
        />
      )}
    </div>
  );
};
