import fs from 'fs';

const file = 'c:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/pages/GoalPage.jsx';
let content = fs.readFileSync(file, 'utf8');

const targetCrlf = "  const savedGoalPlan = JSON.parse(sessionStorage.getItem('sanchay_goal_plan') || 'null');\r\n";
const targetLf = "  const savedGoalPlan = JSON.parse(sessionStorage.getItem('sanchay_goal_plan') || 'null');\n";

if (content.includes(targetCrlf)) {
  content = content.replace(targetCrlf, targetCrlf + "  const [activeGoalPlan, setActiveGoalPlan] = useState(savedGoalPlan);\r\n");
  console.log('Added activeGoalPlan (CRLF)');
} else if (content.includes(targetLf)) {
  content = content.replace(targetLf, targetLf + "  const [activeGoalPlan, setActiveGoalPlan] = useState(savedGoalPlan);\n");
  console.log('Added activeGoalPlan (LF)');
} else {
  console.log('Target not found');
}
fs.writeFileSync(file, content, 'utf8');

