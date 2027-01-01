const { OWNER, REPO, gh, authed, send, readBody } = require('./_lib');

const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36';

function hostOf(u) {
  try { return new URL(u).hostname.replace(/^www\./, '').toLowerCase(); } catch (e) { return ''; }
}

// hosts whose link is only a redirect to the real video page
const SHORT = ['youtu.be', 'vm.tiktok.com', 'vt.tiktok.com', 'fb.watch', 'fb.me',
               'l.facebook.com', 'm.facebook.com', 'youtube.com', 'm.youtube.com'];

async function follow(u) {
  let cur = u;
  for (let i = 0; i < 6; i++) {
    const h = hostOf(cur);
    if (!SHORT.includes(h)) break;
    let r;
    try {
      r = await fetch(cur, { method: 'GET', redirect: 'manual', headers: { 'user-agent': UA } });
    } catch (e) { break; }
    const loc = r.headers.get('location');
    if (!loc) break;
    try { cur = new URL(loc, cur).toString(); } catch (e) { break; }
  }
  return cur;
}

async function title(url) {
  const h = hostOf(url);
  try {
    if (h.endsWith('youtube.com')) {
      const r = await fetch('https://www.youtube.com/oembed?format=json&url=' + encodeURIComponent(url), { headers: { 'user-agent': UA } });
      if (r.ok) { const j = await r.json(); return { platform: 'youtube', title: j.title, channel: (j.author_name || '') }; }
    }
    if (h.endsWith('tiktok.com')) {
      const r = await fetch('https://www.tiktok.com/oembed?url=' + encodeURIComponent(url), { headers: { 'user-agent': UA } });
      if (r.ok) { const j = await r.json(); return { platform: 'tiktok', title: j.title, channel: (j.author_name || '') }; }
    }
  } catch (e) {}
  return { platform: h, title: null, channel: null };
}

module.exports = async (req, res) => {
  if (req.method !== 'POST') return send(res, 405, { error: 'method' });
  if (!authed(req)) return send(res, 401, { error: 'pass' });

  let body;
  try {
    body = JSON.parse((await readBody(req, 32 * 1024)).toString('utf8'));
  } catch (e) {
    return send(res, 400, { error: 'bad_json' });
  }

  const raw = String(body.url || '').trim();
  if (!/^https?:\/\//i.test(raw)) return send(res, 400, { error: 'bad_url', why: 'حط لينك كامل يبدأ بـ https' });

  const preset = String(body.preset || 'medium');
  const mode = body.mode === 'split' ? 'split' : 'same';
  const splitBy = body.split_by === 'length' ? 'length' : 'count';
  const splitValue = Math.max(2, Math.min(20, parseFloat(body.split_value) || 3));
  const count = Math.max(1, Math.min(10, parseInt(body.count, 10) || 3));
  if (!['light', 'medium', 'strong'].includes(preset)) return send(res, 400, { error: 'preset' });

  let finalUrl;
  try {
    finalUrl = await follow(raw);
  } catch (e) {
    finalUrl = raw;
  }

  if (!/^https?:\/\//i.test(finalUrl)) return send(res, 400, { error: 'bad_url', why: 'اللينك مش مفهوم' });
  const info = await title(finalUrl);

  const base = '/repos/' + OWNER + '/' + REPO;
  const job = Math.random().toString(36).slice(2, 10);

  try {
    const ref = await gh(base + '/git/ref/heads/main');
    const headSha = ref.object.sha;
    const headCommit = await gh(base + '/git/commits/' + headSha);
    const meta = {
      preset, count, mode, splitBy, splitValue,
      filename: info.title || 'link', ext: '.mp4',
      url: finalUrl, platform: info.platform, channel: info.channel,
      createdAt: new Date().toISOString(), source: 'link',
    };
    const metaBlob = await gh(base + '/git/blobs', {
      method: 'POST',
      body: { content: Buffer.from(JSON.stringify(meta)).toString('base64'), encoding: 'base64' },
    });
    const tree = await gh(base + '/git/trees', {
      method: 'POST',
      body: {
        base_tree: headCommit.tree.sha,
        tree: [{ path: 'jobs/' + job + '/job.json', mode: '100644', type: 'blob', sha: metaBlob.sha }],
      },
    });
    const commit = await gh(base + '/git/commits', {
      method: 'POST',
      body: { message: 'link job ' + job, tree: tree.sha, parents: [headSha] },
    });
    await gh(base + '/git/refs', { method: 'POST', body: { ref: 'refs/heads/job-' + job, sha: commit.sha } });
    await gh(base + '/actions/workflows/render.yml/dispatches', {
      method: 'POST',
      body: {
        ref: 'job-' + job,
        inputs: {
          job, preset, count: String(count), url: finalUrl,
          mode, split_by: splitBy, split_value: String(splitValue),
        },
      },
    });
    return send(res, 200, { job, preset, count, channel: info.channel, platform: info.platform, title: info.title || null });
  } catch (e) {
    return send(res, 502, { error: String(e.message || e) });
  }
};
