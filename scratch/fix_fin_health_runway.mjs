import fs from 'fs';

const file = 'c:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/pages/FinancialHealthPage.jsx';
let content = fs.readFileSync(file, 'utf8');

content = content.replace(
  'const emCushion = calculationResult.pillars?.emergency_cushion;\r\n',
  ''
);
content = content.replace(
  'const emCushion = calculationResult.pillars?.emergency_cushion;\n',
  ''
);
content = content.replace(
  'emergency_runway_months: emCushion?.runway_months ?? 0,',
  'emergency_runway_months: calculationResult.pillars?.emergency_runway_months ?? 0,'
);

fs.writeFileSync(file, content, 'utf8');
console.log('Fixed emergency_runway_months in FinancialHealthPage.jsx');

