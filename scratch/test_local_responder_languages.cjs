const { resolveLocalSakhiAnswer, detectLocalInputLanguage } = require('../src/services/sakhiLocalResponder');

const testCases = [
  { q: 'mein 30k kaise bacha sakta hu', fallback: 'en', expectedLang: 'hinglish' },
  { q: 'मुझे ₹30,000 कैसे बचाने चाहिए?', fallback: 'en', expectedLang: 'hi' },
  { q: 'How can I save ₹30,000?', fallback: 'hi', expectedLang: 'en' },
  { q: 'Mujhe SIP samjhao', fallback: 'en', expectedLang: 'hinglish' },
  { q: 'मला पैसे वाचवायचे आहेत', fallback: 'en', expectedLang: 'mr' },
  { q: 'Now explain it in English.', fallback: 'hi', expectedLang: 'en' }
];

console.log('Testing Offline Local Responder Automatic Language Detection:\n');
let allOk = true;

for (const tc of testCases) {
  const det = detectLocalInputLanguage(tc.q, tc.fallback);
  const resp = resolveLocalSakhiAnswer(tc.q, tc.fallback);
  const pass = det === tc.expectedLang && resp && resp.text && resp.text.length > 20;
  if (!pass) allOk = false;
  console.log(`[${pass ? 'PASS' : 'FAIL'}] Query: "${tc.q}"`);
  console.log(`  Detected Lang: ${det} (Expected: ${tc.expectedLang})`);
  console.log(`  Response Preview: ${resp ? resp.text.slice(0, 100).replace(/\n/g, ' ') : 'NULL'}...\n`);
}

console.log('All Local Responder Tests Passed:', allOk);
if (!allOk) process.exit(1);

