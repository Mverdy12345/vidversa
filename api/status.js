const { OWNER, REPO, gh, send } = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'GET') return send(res, 405, { error: 'method' });
  const url = new URL(req.url, 'http://x');
  const job = String(url.searchParams.get('job') || '');
  if (!/^[a-z0-9]{4,16}$/.test(job)) return send(res, 400, { error: 'job' });

  const base = '/repos/' + OWNER + '/' + REPO;
  try {
    let run = null;
    const runs = await gh(base + '/actions/workflows/render.yml/runs?event=workflow_dispatch&per_page=50');
    const list = (runs && runs.workflow_runs) || [];
    run = list.find((r) => (r.display_title || '') === 'job-' + job || (r.run_name || '') === 'job-' + job || r.name === 'job-' + job) || null;
    if (!run) {
      const byBranch = await gh(base + '/actions/workflows/render.yml/runs?branch=job-' + job + '&per_page=1');
      run = (byBranch && byBranch.workflow_runs && byBranch.workflow_runs[0]) || null;
    }

    const out = {
      job,
      status: run ? run.status : 'queued',
      conclusion: run ? run.conclusion : null,
      run_url: run ? run.html_url : null,
      started_at: run ? run.run_started_at : null,
      assets: [],
      report_url: null,
    };

    if (run && run.conclusion && run.conclusion !== 'success') {
      try {
        const rel = await gh(base + '/releases/tags/job-' + job);
        const err = (rel.assets || []).find((a) => a.name === 'error.txt');
        if (err) {
          const r = await fetch(err.browser_download_url);
          if (r.ok) out.error = (await r.text()).slice(0, 300);
        }
      } catch (e) {}
    }

    if (run && run.conclusion === 'success') {
      try {
        const rel = await gh(base + '/releases/tags/job-' + job);
        out.assets = (rel.assets || []).map((a) => ({
          name: a.name,
          size: a.size,
          url: a.browser_download_url,
        }));
        const rep = out.assets.find((a) => a.name === 'report.txt');
        out.report_url = rep ? rep.url : null;
      } catch (e) {
        out.release_error = String(e.message || e);
      }
    }
    return send(res, 200, out);
  } catch (e) {
    return send(res, 502, { error: String(e.message || e) });
  }
};
