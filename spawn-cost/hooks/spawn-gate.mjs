#!/usr/bin/env node
// spawn-gate.mjs — PreToolUse(Agent|Task): inject the user's measured spawn-cost constants
// before any subagent dispatch. Reads ~/.spawn-cost/calibration.json (no plugin-path
// dependency). House pattern: JSON-only stdout, silent on error, never blocks.
import { readFileSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (d) => { raw += d; });
process.stdin.on('end', () => {
  try {
    const payload = JSON.parse(raw || '{}');
    const agentType = payload?.tool_input?.subagent_type || payload?.tool_input?.agent || 'subagent';
    let ctx = `SPAWN COST (${agentType}): run "python <plugin>/skills/spawn-cost/scripts/decide.py --tools '<mix>'" and cite the verdict (exit 0=spawn, 1=inline).`;

    let cal = null;
    let calPath = '';
    const p = join(homedir(), '.spawn-cost', 'calibration.json');
    try {
      cal = JSON.parse(readFileSync(p, 'utf8'));
      calPath = p;
    } catch {}

    if (cal && cal.perModel && Object.keys(cal.perModel).length) {
      const model = Object.keys(cal.perModel)[0];
      const sub = cal.perModel[model]?.subagent || {};
      const main = cal.perModel[model]?.main || {};
      const step = (cal.stepCosts || {})._perStep || {};
      const S = sub.setupTokens || main.setupTokens;
      const B = step.p50 || sub.bloatPerStep || 900;
      const c =
        (cal.cachePriceRatioByModel || {})[model] || cal.cachePriceRatio || 0.19;
      const k = S && B ? Math.round(Math.sqrt((2 * S) / (c * B))) : '?';
      let be = '?';
      if (S && B) {
        const c1 = (T) => S + B * T + c * (T * S + (B * T * (T - 1)) / 2);
        const cn = (T, N) => N * (S + B * (T / N) + c * ((T / N) * S + (B * (T / N) * (T / N - 1)) / 2)) + 1000 * N;
        for (let T = 2; T <= 400; T++) {
          let best = Infinity;
          for (let N = 2; N <= T; N++) if (cn(T, N) < best) best = cn(T, N);
          if (best < c1(T)) { be = T; break; }
        }
      }
      ctx += ` Now: 1 step ~ ${step.p50 ?? '?'} tok (p90 ${step.p90 ?? '?'}); breakeven T>=${be}; k*=${k}; tiering beats step math.`;
      const ageDays = (Date.now() - statSync(calPath).mtimeMs) / 86400000;
      if (ageDays > 7) ctx += ` Calibration ${Math.round(ageDays)}d stale — rerun setup.py.`;
    } else {
      ctx += ' No calibration yet — run setup.py once.';
    }

    process.stdout.write(
      JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: ctx } })
    );
  } catch {
    process.exit(0);
  }
});
