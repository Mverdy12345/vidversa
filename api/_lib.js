const OWNER = process.env.GH_OWNER || 'Mverdy12345';
const REPO = process.env.GH_REPO || 'vidversa';
const TOKEN = process.env.GH_TOKEN;
const API = 'https://api.github.com';

async function gh(path, opts = {}) {
  const res = await fetch(API + path, {
    method: opts.method || 'GET',
    headers: {
      Authorization: 'Bearer ' + TOKEN,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'vidversa-app',
      ...(opts.body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }
  if (!res.ok) {
    const err = new Error('github ' + res.status + ': ' + ((data && data.message) || res.statusText));
    err.status = res.status;
    throw err;
  }
  return data;
}

function authed(req) {
  const need = process.env.APP_PASSWORD;
  if (!need) return true;
  return (req.headers['x-pass'] || '') === need;
}

function send(res, code, obj) {
  res.statusCode = code;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.end(JSON.stringify(obj));
}

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    const parts = [];
    let size = 0;
    req.on('data', (c) => {
      size += c.length;
      if (size > limit) { reject(new Error('too_big')); try { req.destroy(); } catch (e) {} return; }
      parts.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(parts)));
    req.on('error', reject);
  });
}

module.exports = { OWNER, REPO, gh, authed, send, readBody };
