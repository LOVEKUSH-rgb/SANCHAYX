import fs from 'fs';

const file = 'c:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/pages/FinancialHealthPage.jsx';
let content = fs.readFileSync(file, 'utf8');

const targetOld = `  // Prepare structured financial health context for Sakhi
  const financialHealthContext = useMemo(() => {
    if (!calculationResult) return null;
    return {
      monthly_income: calculationResult.effective_monthly_income,
      essential_expenses: Number(inputs.essential_expenses) || 0,
      lifestyle_expenses: Number(inputs.lifestyle_expenses) || 0,
      monthly_emi: Number(inputs.monthly_emi) || 0,
      liquid_savings: Number(inputs.liquid_savings) || 0,
      total_outflow: calculationResult.total_monthly_outflow,
      monthly_surplus: calculationResult.monthly_surplus,
      is_surplus_positive: calculationResult.is_surplus_positive,
      emergency_runway_months: calculationResult.emergency_runway_months,
      health_score: calculationResult.health_score,
      status_tier: calculationResult.status_tier,
      budget_breakdown: calculationResult.budget_breakdown ? {
        needs_50_guideline: calculationResult.budget_breakdown.needs_guideline_50,
        wants_30_guideline: calculationResult.budget_breakdown.wants_guideline_30,
        savings_20_guideline: calculationResult.budget_breakdown.savings_guideline_20,
        actual_needs: calculationResult.budget_breakdown.actual_needs,
        actual_wants: calculationResult.budget_breakdown.actual_wants,
        actual_savings: calculationResult.budget_breakdown.actual_savings,
        needs_percentage: calculationResult.budget_breakdown.needs_percentage,
        wants_percentage: calculationResult.budget_breakdown.wants_percentage,
        savings_percentage: calculationResult.budget_breakdown.savings_percentage
      } : null
    };
  }, [inputs, calculationResult]);`;

const replacement = `  // Prepare structured financial health context for Sakhi
  const financialHealthContext = useMemo(() => {
    if (!calculationResult) return null;
    const b50 = calculationResult.budget_50_30_20 || {};
    const emCushion = calculationResult.pillars?.emergency_cushion;
    return {
      monthly_income: calculationResult.monthly_income ?? (Number(inputs.monthly_income) || 0),
      essential_expenses: Number(inputs.essential_expenses) || 0,
      lifestyle_expenses: Number(inputs.lifestyle_expenses) || 0,
      monthly_emi: Number(inputs.monthly_emi) || 0,
      liquid_savings: Number(inputs.liquid_savings) || 0,
      total_outflow: calculationResult.total_outflow ?? 0,
      monthly_surplus: calculationResult.monthly_surplus ?? 0,
      is_surplus_positive: Boolean(calculationResult.is_surplus_positive),
      emergency_runway_months: emCushion?.runway_months ?? 0,
      health_score: calculationResult.total_health_score ?? 0,
      score_grade: calculationResult.score_grade ?? 'UNSPECIFIED',
      budget_breakdown: calculationResult.budget_50_30_20 ? {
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
  }, [inputs, calculationResult]);`;

if (content.includes(targetOld)) {
  content = content.replace(targetOld, replacement);
  console.log('Replaced with exact mapping (LF)');
} else if (content.includes(targetOld.replace(/\n/g, '\r\n'))) {
  content = content.replace(targetOld.replace(/\n/g, '\r\n'), replacement.replace(/\n/g, '\r\n'));
  console.log('Replaced with exact mapping (CRLF)');
} else {
  console.log('Target not found');
}

fs.writeFileSync(file, content, 'utf8');

