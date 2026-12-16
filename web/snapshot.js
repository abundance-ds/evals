// Reports contain only the selected summaries. Use explicit field lists so
// future changes to the local API cannot silently add data to saved reports.
function pick(record, fields) {
  return Object.fromEntries(fields.split(' ').map((key) => [key, record[key]]));
}
export function snapshot(rows, systems, jobs, view, guides = {}) {
  const datasets = new Set(rows.map((t) => t.dataset));
  const jobIds = new Set(rows.map((t) => t.job));
  const ids = new Set(rows.map((t) => t.id));
  const systemIds = new Set(rows.map((t) => t.system));
  const selected = systems.filter((m) => systemIds.has(m.id));
  return {
    created: new Date().toISOString(),
    view: pick(view, 'versions metric weight direction x scale layout'),
    labels: Object.fromEntries(selected.map((m) => [m.id, m.label])),
    results: {
      metricGuides: Object.fromEntries(
        Object.entries(guides)
          .filter(([dataset]) => datasets.has(dataset))
          .map(([dataset, guide]) => [
            dataset,
            {
              source: guide.source,
              assertionRewards: guide.assertionRewards,
              metrics: guide.metrics.map((m) =>
                pick(m, 'key title short section description criteria tiers note scoring'),
              ),
            },
          ]),
      ),
      jobs: jobs
        .filter((j) => jobIds.has(j.id))
        .map((j) => ({
          ...pick(j, 'id name dir started finished harbor regrade'),
          sources: j.sources.filter((id) => jobIds.has(id)),
          metrics: {},
        })),
      systems: selected.map((m) => ({
        ...pick(m, 'model agent version effort id skillVariant color added'),
        skills: m.skills.map((skill) => pick(skill, 'name digest')),
        settings: {},
      })),
      trials: rows.map((t) => ({
        ...pick(
          t,
          'id dir dataset task digest regrade started finished executed seconds wall steps cost input output cache error valid rewards checks checkRewards checkGroups job system',
        ),
        source: ids.has(t.source) ? t.source : null,
        origin: t.id,
      })),
      warnings: [],
    },
  };
}

export function embed(data) {
  // A JSON data block is still parsed as raw HTML by the browser.
  return JSON.stringify(data).replaceAll('<', '\\u003c');
}
