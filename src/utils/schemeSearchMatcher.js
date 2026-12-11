/**
 * Client-side scheme text search matcher aligned with backend `search_schemes`.
 * Supports multi-word queries, short names/acronyms, keywords, tax sections, states, and hyphen/space normalization.
 */

function pushTextOrLocalized(parts, val) {
  if (val && typeof val === 'object' && !Array.isArray(val)) {
    parts.push(...Object.values(val));
  } else if (val !== null && val !== undefined) {
    parts.push(val);
  }
}

function collectSearchableStrings(scheme, localized = {}) {
  const parts = [];
  if (localized.displayName) parts.push(localized.displayName);
  if (localized.displayDescription) parts.push(localized.displayDescription);

  pushTextOrLocalized(parts, scheme.name);
  pushTextOrLocalized(parts, scheme.short_description);
  pushTextOrLocalized(parts, scheme.full_description);
  pushTextOrLocalized(parts, scheme.descriptionSimple);

  parts.push(
    scheme.name_en,
    scheme.name_hi,
    scheme.short_name,
    scheme.shortName,
    scheme.scheme_id,
    scheme.id,
    scheme.benefitsOverview,
    scheme.authority,
    scheme.officialAuthority,
    scheme.ministry,
    scheme.department,
    scheme.state,
    scheme.ownership?.state,
    scheme.ownership?.ministry,
    scheme.category,
    scheme.sub_category,
    scheme.benefits?.summary,
    scheme.benefits?.amount,
    scheme.benefits?.tax_benefit,
    scheme.financial?.tax_treatment
  );

  const listFields = [
    scheme.tags,
    scheme.keywords,
    scheme.search?.keywords,
    scheme.raw?.search?.keywords,
    scheme.goals,
    scheme.target_groups,
    scheme.life_stages,
    scheme.eligibility?.occupation,
  ];
  for (const arr of listFields) {
    if (Array.isArray(arr)) {
      parts.push(...arr);
    }
  }

  return parts
    .filter((v) => v !== null && v !== undefined && String(v).trim() !== '')
    .map((v) => String(v).toLowerCase())
    .join(' ');
}

export function matchesSchemeSearch(scheme, rawQuery, localized = {}) {
  if (!rawQuery || typeof rawQuery !== 'string' || !rawQuery.trim()) {
    return true;
  }

  const trimmed = rawQuery.trim().toLowerCase();
  const tokens = trimmed.split(/[\s\-_/]+/).filter(Boolean);
  if (tokens.length === 0) return true;

  const haystackRaw = collectSearchableStrings(scheme, localized);
  const haystackCompact = haystackRaw.replace(/[^a-z0-9]/g, '');

  return tokens.every((tok) => {
    if (haystackRaw.includes(tok)) return true;
    const compactTok = tok.replace(/[^a-z0-9]/g, '');
    return compactTok.length >= 2 && haystackCompact.includes(compactTok);
  });
}
