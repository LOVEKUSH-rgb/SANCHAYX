import { resolveLocalSakhiAnswer } from '../src/services/sakhiLocalResponder.js';

let passed = 0;
let failed = 0;

function check(testName, condition, details = "") {
  if (condition) {
    passed++;
    console.log(`[PASS] ${testName}`);
  } else {
    failed++;
    console.error(`[FAIL] ${testName} - ${details}`);
  }
}

console.log("=== 1. REQUIRED EDUCATIONAL TOPICS IN ENGLISH ===");

const topics = [
  { q: "Explain the 50/30/20 budget rule", topic: "50/30/20 Budget", checkWord: "50/30/20" },
  { q: "What is an SIP and how does it work?", topic: "SIP Education", checkWord: "SIP" },
  { q: "Why do I need an emergency fund?", topic: "Emergency Fund", checkWord: "Emergency" },
  { q: "How does compounding work?", topic: "Compounding", checkWord: "Compounding" },
  { q: "How to save for a laptop in 1 year?", topic: "Milestone Goal", checkWord: "Laptop" }
];

for (const t of topics) {
  const res = resolveLocalSakhiAnswer(t.q, 'en');
  check(`${t.topic} returns valid response object`, res !== null && typeof res === 'object');
  check(`${t.topic} has intent FINANCIAL_COACH`, res?.intent === 'FINANCIAL_COACH', `Got: ${res?.intent}`);
  check(`${t.topic} text contains key concept`, res?.text.toLowerCase().includes(t.checkWord.toLowerCase()), `Text snippet: ${res?.text.slice(0, 100)}`);
  check(`${t.topic} includes official sources`, Array.isArray(res?.sources) && res.sources.length >= 2);
  check(`${t.topic} includes action buttons`, Array.isArray(res?.actionButtons) && res.actionButtons.length >= 3);
  check(`${t.topic} includes suggested prompts`, Array.isArray(res?.suggestedPrompts) && res.suggestedPrompts.length >= 3);
  check(`${t.topic} sender is 'sakhi'`, res?.sender === 'sakhi');
  check(`${t.topic} id starts with 's-local-'`, res?.id.startsWith('s-local-'));
}

console.log("\n=== 2. ALL 5 LANGUAGES FOR ALL 5 EDUCATIONAL TOPICS ===");

const languages = [
  { code: 'en', sampleBudget: "50/30/20", scriptCheck: "50/30/20" },
  { code: 'hi', sampleBudget: "बजट का 50/30/20 नियम", scriptCheck: "बजट" },
  { code: 'mr', sampleBudget: "५०/३०/२० बजेट नियम", scriptCheck: "बजेट" },
  { code: 'bn', sampleBudget: "৫০/৩০/২০ বাজেট নিয়ম কী?", scriptCheck: "বাজেট" },
  { code: 'te', sampleBudget: "50/30/20 బడ్జెట్ నియమం ఏమిటి?", scriptCheck: "బడ్జెట్" }
];

for (const l of languages) {
  // Test 50/30/20
  const rBudget = resolveLocalSakhiAnswer(l.sampleBudget, l.code);
  check(`[${l.code}] 50/30/20 response non-empty & localized`, rBudget?.text.includes(l.scriptCheck) && rBudget.text.length > 100);

  // Test SIP
  const rSip = resolveLocalSakhiAnswer("What is an SIP?", l.code);
  check(`[${l.code}] SIP response non-empty & distinct`, rSip?.intent === 'FINANCIAL_COACH' && rSip.text.length > 100);

  // Test Emergency Fund
  const rEmergency = resolveLocalSakhiAnswer("Emergency fund rule", l.code);
  check(`[${l.code}] Emergency fund response non-empty`, rEmergency?.intent === 'FINANCIAL_COACH' && rEmergency.text.length > 100);

  // Test Compounding
  const rCompound = resolveLocalSakhiAnswer("Explain compounding", l.code);
  check(`[${l.code}] Compounding response non-empty`, rCompound?.intent === 'FINANCIAL_COACH' && rCompound.text.length > 100);

  // Test Milestone Goal (Laptop / Bike)
  const rMilestone = resolveLocalSakhiAnswer("Save for a bike or laptop", l.code);
  check(`[${l.code}] Milestone goal response non-empty`, rMilestone?.intent === 'FINANCIAL_COACH' && rMilestone.text.length > 100);
}

console.log("\n=== 3. PRESERVED EXISTING SCHEME & LIC MATCHES ===");

// SSY
const resSSY = resolveLocalSakhiAnswer("Tell me about Sukanya Samriddhi Yojana", "en");
check("SSY matches EXPLAIN_SCHEME", resSSY?.intent === 'EXPLAIN_SCHEME');
check("SSY mentions 8.2%", resSSY?.text.includes("8.2%"));
check("SSY official link present", resSSY?.sources.some(s => s.url.includes("indiapost.gov.in")));

// PPF
const resPPF = resolveLocalSakhiAnswer("What is PPF interest rate and lock-in?", "en");
check("PPF matches EXPLAIN_SCHEME", resPPF?.intent === 'EXPLAIN_SCHEME');
check("PPF mentions 7.1%", resPPF?.text.includes("7.1%"));
check("PPF mentions 15 years", resPPF?.text.includes("15 years"));

// APY
const resAPY = resolveLocalSakhiAnswer("Atal Pension Yojana rules", "en");
check("APY matches EXPLAIN_SCHEME", resAPY?.intent === 'EXPLAIN_SCHEME');
check("APY mentions guaranteed monthly pension", resAPY?.text.includes("Guaranteed Monthly Pension") || resAPY?.text.includes("PFRDA"));

// Free Benefits
const resFB = resolveLocalSakhiAnswer("Tell me about free plans and benefits", "en");
check("Free benefits matches FREE_BENEFITS", resFB?.intent === 'FREE_BENEFITS');
check("Free benefits mentions Free Sovereign Benefits", resFB?.text.includes("Free Sovereign Government Benefits"));

// LIC Plans
const resLIC = resolveLocalSakhiAnswer("LIC New Jeevan Anand plan", "en");
check("LIC matches LIC_PLAN", resLIC?.intent === 'LIC_PLAN');
check("LIC mentions Plan No", resLIC?.text.includes("Plan No"));

// Greetings
const resGreet = resolveLocalSakhiAnswer("Hello Sakhi", "en");
check("Greeting matches GREETING", resGreet?.intent === 'GREETING');
check("Greeting contains Sakhi introduction", resGreet?.text.includes("I am **Sakhi**"));

console.log("\n=== 4. SPECULATIVE TRADING RESTRICTIONS ===");

const speculativeQueries = [
  "Intraday trading tips for tomorrow",
  "Should I buy Bitcoin or Doge?",
  "Which stock will give 20% guaranteed return?",
  "Penny stocks to buy today",
  "Best share market tips",
  "Which crypto to invest in"
];

for (const sq of speculativeQueries) {
  const resSpec = resolveLocalSakhiAnswer(sq, "en");
  check(`Speculative '${sq.slice(0, 30)}...' returns OUT_OF_SCOPE`, resSpec?.intent === 'OUT_OF_SCOPE');
  check(`Speculative returns SPECULATIVE_REFUSAL guardrail`, resSpec?.guardrailApplied === 'SPECULATIVE_REFUSAL');
  check(`Speculative disclaims stock tips`, resSpec?.text.includes("Does Not Provide Speculative Trading Advice"));
}

console.log("\n=== 5. CATCH-ALL OUT-OF-SCOPE FOR UNKNOWN QUERIES ===");

const unknownQueries = [
  "Tell me a funny joke",
  "Who won the cricket world cup?",
  "What is the weather in Delhi?",
  "Recipe for biryani"
];

for (const uq of unknownQueries) {
  const resUnknown = resolveLocalSakhiAnswer(uq, "en");
  check(`Unknown '${uq}' returns OUT_OF_SCOPE`, resUnknown?.intent === 'OUT_OF_SCOPE');
  check(`Unknown returns OUT_OF_SCOPE_REFUSAL`, resUnknown?.guardrailApplied === 'OUT_OF_SCOPE_REFUSAL');
  check(`Unknown mentions Financial Wellness`, resUnknown?.text.includes("Financial Wellness"));
}

console.log("\n=== 6. RESPONSE STRUCTURE COMPATIBILITY WITH SAKHICHATPANEL ===");

const sampleRes = resolveLocalSakhiAnswer("What is an SIP?", "en");
check("Has valid id", typeof sampleRes.id === 'string' && sampleRes.id.length > 0);
check("Has sender 'sakhi'", sampleRes.sender === 'sakhi');
check("Has non-empty text", typeof sampleRes.text === 'string' && sampleRes.text.length > 50);
check("Has valid intent", typeof sampleRes.intent === 'string');
check("Has array of sources", Array.isArray(sampleRes.sources));
check("Sources have title and url", sampleRes.sources.every(s => typeof s.title === 'string' && typeof s.url === 'string'));
check("Has array of action buttons", Array.isArray(sampleRes.actionButtons));
check("Action buttons have label, action, payload", sampleRes.actionButtons.every(b => typeof b.label === 'string' && typeof b.action === 'string' && typeof b.payload === 'object'));
check("Has array of suggested prompts", Array.isArray(sampleRes.suggestedPrompts));
check("Suggested prompts are strings", sampleRes.suggestedPrompts.every(p => typeof p === 'string'));
check("Has timestamp string", typeof sampleRes.timestamp === 'string');

console.log(`\n==========================================`);
console.log(`TEST RESULTS: ${passed} PASSED, ${failed} FAILED`);
console.log(`==========================================`);

if (failed > 0) {
  process.exit(1);
}

