const { OWNER, REPO, gh, authed, send, readBody } = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'POST') return send(res, 405, { error: 'method' });
  if (!authed(req)) return send(res, 401, { error: 'pass' });

  let body;
  try {
    body = JSON.parse((await readBody(req, 256 * 1024)).toString('utf8'));
  } catch (e) {
    return send(res, 400, { error: 'bad_json' });
  }

  const filename = String(body.filename || 'video.mp4').slice(-120);
  const preset = String(body.preset || 'medium');
  const count = Math.max(1, Math.min(10, parseInt(body.count, 10) || 3));
  const chunks = body.chunks;
  const mode = body.mode === 'split' ? 'split' : 'same';
  const splitBy = body.split_by === 'length' ? 'length' : 'count';
  const splitValue = Math.max(2, Math.min(20, parseFloat(body.split_value) || 3));
  const m = filename.match(/\.[A-Za-z0-9]{2,5}$/);
  const ext = (m ? m[0] : '.mp4').toLowerCase();

  if (!['light', 'medium', 'strong'].includes(preset)) return send(res, 400, { error: 'preset' });
  if (!Array.isArray(chunks) || !chunks.length || chunks.length > 60) return send(res, 400, { error: 'chunks' });
  if (!chunks.every((s) => typeof s === 'string' && /^[0-9a-f]{40}$/.test(s))) return send(res, 400, { error: 'chunk_sha' });

  const base = '/repos/' + OWNER + '/' + REPO;
  const job = Math.random().toString(36).slice(2, 10);

  try {
    const ref = await gh(base + '/git/ref/heads/main');
    const headSha = ref.object.sha;
    const headCommit = await gh(base + '/git/commits/' + headSha);

    const meta = {
      preset, count, filename, ext, mode, splitBy, splitValue,
      createdAt: new Date().toISOString(),
      chunks: chunks.length,
    };
    const metaBlob = await gh(base + '/git/blobs', {
      method: 'POST',
      body: { content: Buffer.from(JSON.stringify(meta)).toString('base64'), encoding: 'base64' },
    });

    const tree = chunks.map((sha, i) => ({
      path: 'jobs/' + job + '/part-' + String(i).padStart(4, '0'),
      mode: '100644',
      type: 'blob',
      sha,
    }));
    tree.push({ path: 'jobs/' + job + '/job.json', mode: '100644', type: 'blob', sha: metaBlob.sha });

    const newTree = await gh(base + '/git/trees', {
      method: 'POST',
      body: { base_tree: headCommit.tree.sha, tree },
    });
    const newCommit = await gh(base + '/git/commits', {
      method: 'POST',
      body: { message: 'job ' + job + ' (' + count + ' copies, ' + preset + ')', tree: newTree.sha, parents: [headSha] },
    });
    await gh(base + '/git/refs', {
      method: 'POST',
      body: { ref: 'refs/heads/job-' + job, sha: newCommit.sha },
    });
    await gh(base + '/actions/workflows/render.yml/dispatches', {
      method: 'POST',
      body: {
        ref: 'job-' + job,
        inputs: {
          job, preset, count: String(count),
          mode, split_by: splitBy, split_value: String(splitValue),
        },
      },
    });

    return send(res, 200, {
      job,
      preset,
      count,
      run_url: 'https://github.com/' + OWNER + '/' + REPO + '/actions/workflows/render.yml',
    });
  } catch (e) {
    return send(res, 502, { error: String(e.message || e) });
  }
};
