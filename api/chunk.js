const { OWNER, REPO, gh, authed, send, readBody } = require('./_lib');

module.exports.config = { api: { bodyParser: false } };

module.exports = async (req, res) => {
  if (req.method !== 'POST') return send(res, 405, { error: 'method' });
  if (!authed(req)) return send(res, 401, { error: 'pass' });
  let buf;
  try {
    buf = await readBody(req, 4 * 1024 * 1024);
  } catch (e) {
    return send(res, 413, { error: 'chunk_too_big' });
  }
  if (!buf || !buf.length) return send(res, 400, { error: 'empty' });
  try {
    const blob = await gh('/repos/' + OWNER + '/' + REPO + '/git/blobs', {
      method: 'POST',
      body: { content: buf.toString('base64'), encoding: 'base64' },
    });
    return send(res, 200, { sha: blob.sha, size: buf.length });
  } catch (e) {
    return send(res, 502, { error: String(e.message || e) });
  }
};
