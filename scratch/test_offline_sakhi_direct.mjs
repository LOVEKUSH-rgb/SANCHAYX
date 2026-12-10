import { resolveLocalSakhiAnswer } from '../src/services/sakhiLocalResponder.js';

console.log('Testing sakhiLocalResponder.js offline capabilities:');

const queries = [
  { q: 'What is an SIP?', lang: 'en', topic: 'SIP' },
  { q: 'Why do I need an emergency fund?', lang: 'en', topic: 'Emergency Fund' },
  { q: 'Explain compound interest', lang: 'en', topic: 'Compounding' },
  { q: 'How does 50/30/20 budget work?', lang: 'en', topic: 'Budgeting' },
  { q: 'How to save for a laptop?', lang: 'en', topic: 'Milestone Goal' },
  { q: 'एसआयपी म्हणजे काय?', lang: 'mr', topic: 'Marathi SIP' },
  { q: 'इमरजेंसी फंड क्या है?', lang: 'hi', topic: 'Hindi Emergency Fund' },
  { q: 'কম্পাউন্ডিং কী?', lang: 'bn', topic: 'Bengali Compounding' },
  { q: '50/30/20 నియమం అంటే ఏమిటి?', lang: 'te', topic: 'Telugu 50/30/20' },
  { q: 'Give me stock tips', lang: 'en', topic: 'Speculation Refusal' },
  { q: 'Which crypto to buy?', lang: 'en', topic: 'Crypto Refusal' }
];

queries.forEach(({ q, lang, topic }) => {
  const res = resolveLocalSakhiAnswer(q, lang);
  console.log(`- ${topic}: [Intent: ${res.intent}] [Answer snippet: ${res.text.slice(0, 80).replace(/\n/g, ' ')}...]`);
});

