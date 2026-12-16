// An assertion can contribute to more than one reward. Show only links
// supported by every recorded instance of that assertion in this selection.
export function metricGroups(rows, groupRewards = {}) {
  const rewards = new Map(),
    checks = new Map();
  for (const row of rows) {
    for (const key of Object.keys(row.rewards)) {
      if (!rewards.has(key)) rewards.set(key, []);
    }
    for (const name of Object.keys(row.checks)) {
      const group = Object.hasOwn(row.checkGroups || {}, name) ? row.checkGroups[name] : null;
      const fallback = group && Object.hasOwn(groupRewards, group) ? groupRewards[group] : null;
      // An explicit empty list also wins over the dataset guide.
      const links = Object.hasOwn(row.checkRewards || {}, name)
        ? row.checkRewards[name]
        : fallback && Object.hasOwn(row.rewards, fallback)
          ? [fallback]
          : [];
      const prior = checks.get(name);
      checks.set(
        name,
        prior
          ? {
              links: prior.links.filter((k) => links.includes(k)),
              group: prior.group === group ? group : null,
            }
          : { links: [...new Set(links)], group },
      );
    }
  }
  const gates = [],
    other = [];
  for (const [name, info] of checks) {
    const parents = info.links.filter((k) => rewards.has(k));
    const key = 'check:' + name;
    if (!parents.length) (info.group === 'gate' ? gates : other).push(key);
    else for (const parent of parents) rewards.get(parent).push(key);
  }
  const groups = [...rewards].map(([reward, children]) => ({ reward, children }));
  groups.sort((a, b) => Number(b.reward === 'reward') - Number(a.reward === 'reward'));
  if (gates.length) groups.push({ name: 'Gates', children: gates });
  if (other.length) groups.push({ name: rewards.size ? 'Other assertions' : 'Assertions', children: other });
  return groups;
}

// Project documentation applies to the dataset. Verifier descriptions come
// from the selected records and may vary between tasks or verifier versions.
export function metricDefinitions(guide, rows) {
  const entries = new Map((guide?.metrics || []).map((m) => [m.key, { ...m, source: guide.source }]));
  const descriptions = new Map();
  for (const t of rows) {
    for (const [name, text] of Object.entries(t.checkDescriptions || {})) {
      const key = 'check:' + name;
      if (!text || entries.has(key) || !Object.hasOwn(t.checks, name)) continue;
      if (!descriptions.has(key)) descriptions.set(key, new Set());
      descriptions.get(key).add(text);
    }
  }
  for (const [key, texts] of descriptions) {
    const [description, ...other] = texts;
    entries.set(key, {
      key,
      title: key.slice(6),
      section: 'Recorded assertions',
      source: 'Verifier · reward-details.json',
      description,
      other,
    });
  }
  return entries;
}

export function findDefinitions(entries, search) {
  const all = Array.from(entries.values());
  // Looking up an item by name should open it even if other entries mention it.
  const named = all.filter((m) => search([m.key, m.title, m.short].filter(Boolean).join(' ')));
  if (named.length) return named;
  return all.filter((m) =>
    search(
      [
        m.section,
        m.description,
        ...(m.criteria || []),
        ...(m.other || []),
        ...Object.entries(m.tiers || {}).flat(),
        m.scoring,
        m.note,
      ]
        .filter(Boolean)
        .join(' '),
    ),
  );
}
