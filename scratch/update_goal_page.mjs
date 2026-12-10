import fs from 'fs';

const file = 'c:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/pages/GoalPage.jsx';
let content = fs.readFileSync(file, 'utf8');

// 1. Update import React, { useState } to { useState, useMemo }
const importTargetCrlf = "import React, { useState } from 'react';\r\n";
const importTargetLf = "import React, { useState } from 'react';\n";
const newImport = "import React, { useState, useMemo } from 'react';\r\n";

if (content.includes(importTargetCrlf)) {
  content = content.replace(importTargetCrlf, newImport);
  console.log('Updated import (CRLF)');
} else if (content.includes(importTargetLf)) {
  content = content.replace(importTargetLf, newImport.replace(/\r\n/g, '\n'));
  console.log('Updated import (LF)');
} else {
  console.log('Import target not found');
}

// 2. Add activeGoalPlan state & goalPlanContext
const planStateTargetCrlf = "  // Read separate goal simulation plan if previously stored\r\n  const savedGoalPlan = JSON.parse(sessionStorage.getItem('sanchay_goal_plan') || 'null');\r\n  const [showSimulator, setShowSimulator] = useState(() => !!savedGoalPlan);\r\n";
const planStateTargetLf = "  // Read separate goal simulation plan if previously stored\n  const savedGoalPlan = JSON.parse(sessionStorage.getItem('sanchay_goal_plan') || 'null');\n  const [showSimulator, setShowSimulator] = useState(() => !!savedGoalPlan);\n";

const newPlanState = `  // Read separate goal simulation plan if previously stored
  const savedGoalPlan = JSON.parse(sessionStorage.getItem('sanchay_goal_plan') || 'null');
  const [activeGoalPlan, setActiveGoalPlan] = useState(savedGoalPlan);
  const [showSimulator, setShowSimulator] = useState(() => !!savedGoalPlan);
`;

if (content.includes(planStateTargetCrlf)) {
  content = content.replace(planStateTargetCrlf, newPlanState.replace(/\n/g, '\r\n'));
  console.log('Updated plan state (CRLF)');
} else if (content.includes(planStateTargetLf)) {
  content = content.replace(planStateTargetLf, newPlanState);
  console.log('Updated plan state (LF)');
} else {
  console.log('Plan state target not found');
}

// 3. Add onSaveGoal prop to GoalFeasibilitySimulator
const simTargetCrlf = "                      initialDeposit={(GOAL_CATEGORY_DEFAULTS[selectedGoal] || { deposit: 50000 }).deposit}\r\n                    />";
const simTargetLf = "                      initialDeposit={(GOAL_CATEGORY_DEFAULTS[selectedGoal] || { deposit: 50000 }).deposit}\n                    />";

const newSim = `                      initialDeposit={(GOAL_CATEGORY_DEFAULTS[selectedGoal] || { deposit: 50000 }).deposit}
                      onSaveGoal={(plan) => setActiveGoalPlan(plan)}
                    />`;

if (content.includes(simTargetCrlf)) {
  content = content.replace(simTargetCrlf, newSim.replace(/\n/g, '\r\n'));
  console.log('Added onSaveGoal prop (CRLF)');
} else if (content.includes(simTargetLf)) {
  content = content.replace(simTargetLf, newSim);
  console.log('Added onSaveGoal prop (LF)');
} else {
  console.log('Simulator target not found');
}

// 4. Update SakhiChatPanel context
const panelTargetCrlf = `      <SakhiChatPanel\r\n        isOpen={sakhiChatOpen}\r\n        onClose={() => setSakhiChatOpen(false)}\r\n        context={{ page: 'Goal' }}\r\n      />`;
const panelTargetLf = `      <SakhiChatPanel\n        isOpen={sakhiChatOpen}\n        onClose={() => setSakhiChatOpen(false)}\n        context={{ page: 'Goal' }}\n      />`;

// Helper computation before panel
const helperBeforePanel = `  const selectedGoalObj = goals.find(g => g.id === selectedGoal);

  // Safely assemble goal context for Sakhi only when available and valid
  const goalPlanContext = useMemo(() => {
    if (!activeGoalPlan || (activeGoalPlan.goalCategory && activeGoalPlan.goalCategory !== selectedGoal)) {
      return null;
    }
    return {
      goal_category: activeGoalPlan.goalCategory || selectedGoal,
      goal_name: activeGoalPlan.goalName || selectedGoalObj?.name || 'Financial Milestone',
      target_amount: Number(activeGoalPlan.targetAmount) || 0,
      horizon_years: Number(activeGoalPlan.years) || 0,
      initial_amount: Number(activeGoalPlan.initialAmount) || 0,
      proposed_monthly_contribution: Number(activeGoalPlan.proposedContribution) || 0,
      required_monthly_contribution: Number(activeGoalPlan.requiredMonthlyContribution) || 0,
      projected_future_value: Number(activeGoalPlan.projectedFutureValue) || 0,
      feasibility_status: activeGoalPlan.feasibilityStatus,
      sub_status: activeGoalPlan.subStatus,
      monthly_shortfall: activeGoalPlan.monthlyShortfall !== undefined ? Number(activeGoalPlan.monthlyShortfall) : undefined,
      surplus_remaining: activeGoalPlan.surplusRemainingAfterContribution !== undefined ? activeGoalPlan.surplusRemainingAfterContribution : undefined
    };
  }, [activeGoalPlan, selectedGoal, selectedGoalObj]);
`;

// Insert helper computation inside component before return
const returnTargetCrlf = "  const handleNext = () => {\r\n";
const returnTargetLf = "  const handleNext = () => {\n";

if (content.includes(returnTargetCrlf)) {
  content = content.replace(returnTargetCrlf, helperBeforePanel.replace(/\n/g, '\r\n') + "\r\n" + returnTargetCrlf);
  console.log('Added goalPlanContext memo (CRLF)');
} else if (content.includes(returnTargetLf)) {
  content = content.replace(returnTargetLf, helperBeforePanel + "\n" + returnTargetLf);
  console.log('Added goalPlanContext memo (LF)');
} else {
  console.log('Return target not found');
}

const newPanel = `      <SakhiChatPanel
        isOpen={sakhiChatOpen}
        onClose={() => setSakhiChatOpen(false)}
        context={{
          page: 'Goal',
          goal: selectedGoal || undefined,
          goal_name: selectedGoalObj?.name || undefined,
          monthly_budget: goalPlanContext?.proposed_monthly_contribution || undefined,
          horizon_years: goalPlanContext?.horizon_years || (GOAL_CATEGORY_DEFAULTS[selectedGoal]?.years) || undefined,
          goal_plan: goalPlanContext
        }}
      />`;

if (content.includes(panelTargetCrlf)) {
  content = content.replace(panelTargetCrlf, newPanel.replace(/\n/g, '\r\n'));
  console.log('Updated panel context (CRLF)');
} else if (content.includes(panelTargetLf)) {
  content = content.replace(panelTargetLf, newPanel);
  console.log('Updated panel context (LF)');
} else {
  console.log('Panel target not found');
}

fs.writeFileSync(file, content, 'utf8');

