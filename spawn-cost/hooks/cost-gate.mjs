#!/usr/bin/env node
// cost-gate.mjs — PreToolUse(Bash|Read|Edit|Write|MultiEdit): deny tool calls once the armed
// session budget is exceeded. Opt-in: inactive unless <data>/budget.json exists (budget.py --set).
// Counts only telemetry appended after arming (offsets seeded by --set; an unseen file counts from
// byte 0). Understands ZCode rollout JSONL (response.usage, camelCase) and Claude Code transcripts
// (message.usage, snake_case). Tokens = input + output. Deny = stderr + exit 2. Fail-open on errors.
import { closeSync, fstatSync, openSync, readdirSync, readFileSync, readSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const fmtT = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + 'M' : n >= 1000 ? Math.round(n / 1000) + 'k' : String(n));
const DENY = (msg) => { process.stderr.write(`cost-gate: ${msg}\n`); process.exit(2); };
const key = (p) => p.split('\\').join('/');
const norm = (u = {}) => ({
  in: u.inputTokens || u.input_tokens || 0,
  out: u.outputTokens || u.output_tokens || 0,
  cr: u.cacheReadTokens || u.cache_read_input_tokens || 0,
  cw: u.cacheWriteTokens || u.cache_creation_input_tokens || 0,
});

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (d) => { raw += d; });
process.stdin.on('end', () => {
  try {
    const dataDir = process.env.SPAWN_COST_DATA || join(homedir(), '.spawn-cost');
    let budget;
    try {
      budget = JSON.parse(readFileSync(join(dataDir, 'budget.json'), 'utf8'));
    } catch {
      process.exit(0); // not armed -> silent, free
    }
    const limitTok = Number(budget.limitTok) || 0;
    if (!limitTok) process.exit(0);

    const stPath = join(dataDir, 'cost-gate-state.json');
    let state = { offsets: {}, remainders: {}, spent: {} };
    try {
      const s = JSON.parse(readFileSync(stPath, 'utf8'));
      if (s && typeof s === 'object') state = { ...state, ...s };
    } catch {}

    // telemetry roots: ZCode rollout + Claude Code project transcripts (env override for tests)
    const files = [];
    const telOverride = process.env.SPAWN_COST_TELEMETRY_DIR;
    if (telOverride) {
      try {
        for (const f of readdirSync(telOverride)) {
          if (f.endsWith('.jsonl')) files.push(join(telOverride, f));
        }
      } catch {}
    } else {
      const rollDir = join(homedir(), '.zcode', 'cli', 'rollout');
      try {
        for (const f of readdirSync(rollDir)) {
          if (/^model-io-.*\.jsonl$/.test(f)) files.push(join(rollDir, f));
        }
      } catch {}
      const projDir = join(homedir(), '.claude', 'projects');
      let subs = [];
      try { subs = readdirSync(projDir); } catch {}
      for (const sub of subs) {
        const dp = join(projDir, sub);
        try {
          for (const f of readdirSync(dp)) {
            if (f.endsWith('.jsonl')) files.push(join(dp, f));
          }
        } catch {}
      }
    }

    for (const full of files) {
      let fh, size;
      try {
        fh = openSync(full, 'r');
        size = fstatSync(fh).size;
      } catch {
        continue;
      }
      const k = key(full);
      const off = Object.prototype.hasOwnProperty.call(state.offsets, k) ? state.offsets[k] : 0;
      if (off >= size) { closeSync(fh); continue; }
      const buf = Buffer.alloc(size - off);
      readSync(fh, buf, 0, size - off, off);
      closeSync(fh);
      const chunk = (state.remainders[k] || '') + buf.toString('utf8');
      const lines = chunk.split('\n');
      state.remainders[k] = lines.pop() || '';
      for (const ln of lines) {
        let rec;
        try { rec = JSON.parse(ln); } catch { continue; }
        const resp = rec.response || {};
        const u = norm(resp.usage || (resp.body || {}).usage || (rec.message || {}).usage || rec.usage);
        if (!u.in) continue;
        const model = (rec.model || {}).modelId || (rec.message || {}).model || 'unknown';
        const s = state.spent[model] || (state.spent[model] = { in: 0, out: 0, cr: 0, cw: 0 });
        s.in += u.in;
        s.out += u.out;
        s.cr += u.cr;
        s.cw += u.cw;
      }
      state.offsets[k] = size;
    }

    let tok = 0;
    for (const m of Object.values(state.spent)) tok += (m.in || 0) + (m.out || 0);

    // USD is display-only (limits are enforced in tokens; prices may be UNKNOWN)
    let usd = null;
    try {
      const cal = JSON.parse(readFileSync(join(dataDir, 'calibration.json'), 'utf8'));
      if (cal && cal.usdPerMTok) {
        usd = 0;
        for (const [model, s] of Object.entries(state.spent)) {
          const p = cal.usdPerMTok[model];
          if (!p) { usd = null; break; }
          const fresh = Math.max(0, s.in - s.cr - s.cw);
          usd += (fresh * p.input + s.cr * p.cacheRead + s.cw * p.input + s.out * p.output) / 1e6;
        }
      }
    } catch {}

    const tmp = stPath + '.tmp';
    writeFileSync(tmp, JSON.stringify(state));
    renameSync(tmp, stPath);

    if (tok >= limitTok) {
      const usdTxt = usd == null ? '' : ` (~$${usd.toFixed(4)})`;
      DENY(`${fmtT(tok)} tok${usdTxt} spent since arm >= limit ${fmtT(limitTok)} tok. Stop: write findings/state to your task file and end your turn. Adjust: budget.py --set / --clear.`);
    }
    process.exit(0);
  } catch {
    process.exit(0); // never block work on gate failure
  }
});
