import { resolveLocalSakhiAnswer } from '../src/services/sakhiLocalResponder.js';

console.log("Testing resolveLocalSakhiAnswer in Frontend Local Responder...");

const tests = [
  { q: "Can I buy a bike next year?", lang: "en" },
  { q: "mein agle saal bike lena chahta hu", lang: "hi" },
  { q: "अब मुझे अगले साल बाइक खरीदनी है", lang: "hi" },
  { q: "I want to save for a bike", lang: "en" },
  { q: "Can I buy a ₹1,20,000 bike in 2 years?", lang: "en" }
];

for (const t of tests) {
  const res = resolveLocalSakhiAnswer(t.q, t.lang);
  console.log(`\n---------------------------------`);
  console.log(`Query: ${t.q} (${t.lang})`);
  console.log(`Intent: ${res?.intent}`);
  console.log(`Has 70,000 assumed: ${res?.text?.includes("70,000") || res?.text?.includes("70000")}`);
  console.log(`Answer excerpt: ${res?.text?.substring(0, 180)}...`);
}

console.log("\nFrontend local responder tests complete!");

