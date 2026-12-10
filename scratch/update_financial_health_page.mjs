import fs from 'fs';

const file = 'c:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/pages/FinancialHealthPage.jsx';
let content = fs.readFileSync(file, 'utf8');

// 1. Add imports
const importTargetCrlf = "import { GoalFeasibilitySimulator } from '../components/financial/GoalFeasibilitySimulator';\r\n";
const importTargetLf = "import { GoalFeasibilitySimulator } from '../components/financial/GoalFeasibilitySimulator';\n";
const newImports = "import { GoalFeasibilitySimulator } from '../components/financial/GoalFeasibilitySimulator';\r\nimport { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';\r\nimport { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';\r\n";

if (content.includes(importTargetCrlf)) {
  content = content.replace(importTargetCrlf, newImports);
  console.log('Added imports (CRLF)');
} else if (content.includes(importTargetLf)) {
  content = content.replace(importTargetLf, newImports.replace(/\r\n/g, '\n'));
  console.log('Added imports (LF)');
} else {
  console.log('Import target not found');
}

// 2. Add sakhiChatOpen state & financialHealthContext
const stateTargetCrlf = "  const [activeTab, setActiveTab] = useState('budget'); // 'budget' (default) | 'health'\r\n";
const stateTargetLf = "  const [activeTab, setActiveTab] = useState('budget'); // 'budget' (default) | 'health'\n";
const newState = `  const [activeTab, setActiveTab] = useState('budget'); // 'budget' (default) | 'health'\r\n  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);\r\n`;

if (content.includes(stateTargetCrlf)) {
  content = content.replace(stateTargetCrlf, newState);
  console.log('Added state (CRLF)');
} else if (content.includes(stateTargetLf)) {
  content = content.replace(stateTargetLf, newState.replace(/\r\n/g, '\n'));
  console.log('Added state (LF)');
} else {
  console.log('State target not found');
}

// Add financialHealthContext after calculationResult
const calcTargetCrlf = "    return calculateFinancialHealth(payload);\r\n  }, [inputs]);\r\n";
const calcTargetLf = "    return calculateFinancialHealth(payload);\n  }, [inputs]);\n";
const newContext = `    return calculateFinancialHealth(payload);\r\n  }, [inputs]);\r\n\r\n  // Prepare structured financial health context for Sakhi\r\n  const financialHealthContext = useMemo(() => {\r\n    if (!calculationResult) return null;\r\n    return {\r\n      monthly_income: calculationResult.effective_monthly_income,\r\n      essential_expenses: Number(inputs.essential_expenses) || 0,\r\n      lifestyle_expenses: Number(inputs.lifestyle_expenses) || 0,\r\n      monthly_emi: Number(inputs.monthly_emi) || 0,\r\n      liquid_savings: Number(inputs.liquid_savings) || 0,\r\n      total_outflow: calculationResult.total_monthly_outflow,\r\n      monthly_surplus: calculationResult.monthly_surplus,\r\n      is_surplus_positive: calculationResult.is_surplus_positive,\r\n      emergency_runway_months: calculationResult.emergency_runway_months,\r\n      health_score: calculationResult.health_score,\r\n      status_tier: calculationResult.status_tier,\r\n      budget_breakdown: calculationResult.budget_breakdown ? {\r\n        needs_50_guideline: calculationResult.budget_breakdown.needs_guideline_50,\r\n        wants_30_guideline: calculationResult.budget_breakdown.wants_guideline_30,\r\n        savings_20_guideline: calculationResult.budget_breakdown.savings_guideline_20,\r\n        actual_needs: calculationResult.budget_breakdown.actual_needs,\r\n        actual_wants: calculationResult.budget_breakdown.actual_wants,\r\n        actual_savings: calculationResult.budget_breakdown.actual_savings,\r\n        needs_percentage: calculationResult.budget_breakdown.needs_percentage,\r\n        wants_percentage: calculationResult.budget_breakdown.wants_percentage,\r\n        savings_percentage: calculationResult.budget_breakdown.savings_percentage\r\n      } : null\r\n    };\r\n  }, [inputs, calculationResult]);\r\n`;

if (content.includes(calcTargetCrlf)) {
  content = content.replace(calcTargetCrlf, newContext);
  console.log('Added context memo (CRLF)');
} else if (content.includes(calcTargetLf)) {
  content = content.replace(calcTargetLf, newContext.replace(/\r\n/g, '\n'));
  console.log('Added context memo (LF)');
} else {
  console.log('Calc target not found');
}

// 3. Mount SakhiFloatingButton and SakhiChatPanel before closing </div>
const mountTargetCrlf = "      <Footer />\r\n    </div>\r\n  );\r\n};";
const mountTargetLf = "      <Footer />\n    </div>\n  );\n};";
const newMount = `      <Footer />\r\n\r\n      <SakhiFloatingButton\r\n        isOpen={sakhiChatOpen}\r\n        onClick={() => setSakhiChatOpen(!sakhiChatOpen)}\r\n      />\r\n\r\n      <SakhiChatPanel\r\n        isOpen={sakhiChatOpen}\r\n        onClose={() => setSakhiChatOpen(false)}\r\n        context={{\r\n          page: 'FinancialHealth',\r\n          monthly_budget: calculationResult?.monthly_surplus > 0 ? calculationResult.monthly_surplus : undefined,\r\n          financial_health: financialHealthContext\r\n        }}\r\n      />\r\n    </div>\r\n  );\r\n};`;

if (content.includes(mountTargetCrlf)) {
  content = content.replace(mountTargetCrlf, newMount);
  console.log('Mounted Sakhi (CRLF)');
} else if (content.includes(mountTargetLf)) {
  content = content.replace(mountTargetLf, newMount.replace(/\r\n/g, '\n'));
  console.log('Mounted Sakhi (LF)');
} else {
  console.log('Mount target not found');
}

fs.writeFileSync(file, content, 'utf8');

