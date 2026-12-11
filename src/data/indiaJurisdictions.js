/**
 * Canonical Indian Geographic Jurisdictions Catalog (28 States + 8 Union Territories)
 *
 * Shared across Profile, Schemes, Free Benefits, and Sakhi integrations.
 * Mirrors backend/data/india_jurisdictions.json.
 */

export const CENTRAL_JURISDICTION = {
  code: 'IN',
  name: 'All India',
  level: 'central',
};

export const INDIAN_STATES = [
  { code: 'IN-AP', name: 'Andhra Pradesh', level: 'state' },
  { code: 'IN-AR', name: 'Arunachal Pradesh', level: 'state' },
  { code: 'IN-AS', name: 'Assam', level: 'state' },
  { code: 'IN-BR', name: 'Bihar', level: 'state' },
  { code: 'IN-CG', name: 'Chhattisgarh', level: 'state' },
  { code: 'IN-GA', name: 'Goa', level: 'state' },
  { code: 'IN-GJ', name: 'Gujarat', level: 'state' },
  { code: 'IN-HR', name: 'Haryana', level: 'state' },
  { code: 'IN-HP', name: 'Himachal Pradesh', level: 'state' },
  { code: 'IN-JH', name: 'Jharkhand', level: 'state' },
  { code: 'IN-KA', name: 'Karnataka', level: 'state' },
  { code: 'IN-KL', name: 'Kerala', level: 'state' },
  { code: 'IN-MP', name: 'Madhya Pradesh', level: 'state' },
  { code: 'IN-MH', name: 'Maharashtra', level: 'state' },
  { code: 'IN-MN', name: 'Manipur', level: 'state' },
  { code: 'IN-ML', name: 'Meghalaya', level: 'state' },
  { code: 'IN-MZ', name: 'Mizoram', level: 'state' },
  { code: 'IN-NL', name: 'Nagaland', level: 'state' },
  { code: 'IN-OD', name: 'Odisha', level: 'state' },
  { code: 'IN-PB', name: 'Punjab', level: 'state' },
  { code: 'IN-RJ', name: 'Rajasthan', level: 'state' },
  { code: 'IN-SK', name: 'Sikkim', level: 'state' },
  { code: 'IN-TN', name: 'Tamil Nadu', level: 'state' },
  { code: 'IN-TS', name: 'Telangana', level: 'state' },
  { code: 'IN-TR', name: 'Tripura', level: 'state' },
  { code: 'IN-UP', name: 'Uttar Pradesh', level: 'state' },
  { code: 'IN-UK', name: 'Uttarakhand', level: 'state' },
  { code: 'IN-WB', name: 'West Bengal', level: 'state' },
];

export const INDIAN_UNION_TERRITORIES = [
  { code: 'IN-AN', name: 'Andaman and Nicobar Islands', level: 'ut' },
  { code: 'IN-CH', name: 'Chandigarh', level: 'ut' },
  { code: 'IN-DH', name: 'Dadra and Nagar Haveli and Daman and Diu', level: 'ut' },
  { code: 'IN-DL', name: 'Delhi', level: 'ut' },
  { code: 'IN-JK', name: 'Jammu and Kashmir', level: 'ut' },
  { code: 'IN-LA', name: 'Ladakh', level: 'ut' },
  { code: 'IN-LD', name: 'Lakshadweep', level: 'ut' },
  { code: 'IN-PY', name: 'Puducherry', level: 'ut' },
];

export const ALL_INDIA_JURISDICTIONS = [
  CENTRAL_JURISDICTION,
  ...INDIAN_STATES,
  ...INDIAN_UNION_TERRITORIES,
];

const ALIAS_MAP = {
  'all india / central': 'All India',
  'all india': 'All India',
  'pan india': 'All India',
  india: 'All India',
  nationwide: 'All India',
  central: 'All India',
  'nct of delhi': 'Delhi',
  'new delhi': 'Delhi',
  pondicherry: 'Puducherry',
  orissa: 'Odisha',
  uttaranchal: 'Uttarakhand',
  'andaman and nicobar': 'Andaman and Nicobar Islands',
  'andaman & nicobar islands': 'Andaman and Nicobar Islands',
  'andaman & nicobar': 'Andaman and Nicobar Islands',
  'dadra and nagar haveli': 'Dadra and Nagar Haveli and Daman and Diu',
  'daman and diu': 'Dadra and Nagar Haveli and Daman and Diu',
  dnhdd: 'Dadra and Nagar Haveli and Daman and Diu',
  'jammu & kashmir': 'Jammu and Kashmir',
};

/**
 * Strictly resolve a state/UT name, alias, or ISO code to a canonical jurisdiction name
 * ('All India', 28 states, or 8 UTs). Returns null when missing or ambiguous.
 */
export function resolveCanonicalJurisdiction(value) {
  if (!value || typeof value !== 'string') return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase();
  if (ALIAS_MAP[lower]) return ALIAS_MAP[lower];
  const direct = ALL_INDIA_JURISDICTIONS.find(
    (j) => j.name.toLowerCase() === lower || j.code.toLowerCase() === lower
  );
  return direct ? direct.name : null;
}

export function normalizeJurisdictionName(value) {
  if (!value || typeof value !== 'string') return '';
  const trimmed = value.trim();
  return resolveCanonicalJurisdiction(trimmed) || trimmed;
}
