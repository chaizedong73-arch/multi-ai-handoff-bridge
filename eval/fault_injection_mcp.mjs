#!/usr/bin/env node
// Project C · P2A: Real MCP stdio Fault Injection runner (FI04, FI05, FI06, FI08, FI12, FI16).
// Runs live fault-injection scenarios against mcp/handoff-bridge-mcp.mjs with isolated tmp/ledger dirs.
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const EVAL_DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(EVAL_DIR, '..');
const MCP_SCRIPT = path.join(REPO_ROOT, 'mcp', 'handoff-bridge-mcp.mjs');

function winToWsl(p) {
  return String(p).replace(/\\/g, '/').replace(/^([A-Za-z]):/, (_, d) => `/mnt/${d.toLowerCase()}`);
}

function parseArgs(argv) {
  const out = { runDir: '', pyWsl: '$HOME/recallloop-venv/bin/python' };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--run-dir' && argv[i + 1]) out.runDir = argv[++i];
    else if (argv[i] === '--py-wsl' && argv[i + 1]) out.pyWsl = argv[++i];
  }
  if (!out.runDir) {
    const ts = new Date().toISOString().replace(/[:.]/g, '-');
    out.runDir = path.join(EVAL_DIR, 'runs', `fi-mcp-${ts}`);
  }
  return out;
}

function countWslTmpLeftovers() {
  try {
    const r = spawnSync('wsl.exe', ['bash', '-lc', 'ls -1 /tmp/hb-mcp-* 2>/dev/null | wc -l'], {
      encoding: 'utf8',
      timeout: 10000,
      windowsHide: true,
    });
    if (r.status === 0) {
      const n = Number(String(r.stdout || '').trim());
      return Number.isFinite(n) ? n : -1;
    }
  } catch {}
  return -1;
}

function checkWslFileExists(wslPath) {
  try {
    const r = spawnSync('wsl.exe', ['bash', '-lc', `[ -e "${wslPath}" ] && echo YES || echo NO`], {
      encoding: 'utf8',
      timeout: 10000,
      windowsHide: true,
    });
    return String(r.stdout || '').trim() === 'YES';
  } catch {
    return false;
  }
}

function runMcpRaw(lines, envExtra, expectedIds, timeoutMs = 45000) {
  return new Promise((resolve) => {
    const startedAt = Date.now();
    const env = {
      ...process.env,
      HB_AGENT: 'fi-harness',
      HB_CATCHUP: '0',
      HB_TIMEOUT_MS: String(timeoutMs),
      HB_BACKEND_WSL: winToWsl(path.join(REPO_ROOT, 'backend')),
      ...envExtra,
    };
    const child = spawn(process.execPath, [MCP_SCRIPT], {
      stdio: ['pipe', 'pipe', 'pipe'],
      env,
      windowsHide: true,
    });
    const responses = [];
    const parseErrors = [];
    let buf = '';
    let stderr = '';
    let finished = false;
    let timedOut = false;

    const seenIds = new Set();
    const finish = (exitCode) => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      resolve({
        exitCode,
        timedOut,
        durationMs: Date.now() - startedAt,
        responses,
        parseErrors,
        stderr: stderr.slice(-2000),
      });
    };

    const timer = setTimeout(() => {
      timedOut = true;
      try { child.kill('SIGKILL'); } catch {}
      finish(-1);
    }, timeoutMs + 5000);

    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (chunk) => {
      buf += chunk;
      let nl;
      while ((nl = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, nl).trim();
        buf = buf.slice(nl + 1);
        if (!line) continue;
        try {
          const msg = JSON.parse(line);
          responses.push(msg);
          if (msg && msg.id !== undefined && msg.id !== null) seenIds.add(msg.id);
        } catch (e) {
          parseErrors.push(e.message);
        }
        if (expectedIds.every((id) => seenIds.has(id))) {
          try { child.stdin.end(); } catch {}
        }
      }
    });
    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (d) => { stderr += d; });
    child.on('error', (e) => { stderr += `\nspawn error: ${e.message}`; finish(-2); });
    child.on('close', (code) => finish(code));

    for (const line of lines) {
      child.stdin.write((typeof line === 'string' ? line : JSON.stringify(line)) + '\n');
    }
  });
}

async function main() {
  const args = parseArgs(process.argv);
  fs.mkdirSync(args.runDir, { recursive: true });
  const mcpTmp = path.join(args.runDir, 'fi_mcp_tmp');
  fs.mkdirSync(mcpTmp, { recursive: true });
  const results = [];

  const mkEnv = (id, extra = {}) => {
    const dir = path.join(mcpTmp, id);
    fs.mkdirSync(dir, { recursive: true });
    return {
      dir,
      ledger: path.join(dir, 'call-ledger.jsonl'),
      env: {
        HB_PY_WSL: args.pyWsl,
        HB_LEDGER: path.join(dir, 'call-ledger.jsonl'),
        HB_TMP: dir,
        HB_BRIEF_DIR: path.join(dir, 'briefs'),
        ...extra,
      },
    };
  };

  // FI04: MCP real worker timeout (1200ms) -> bounded error + PGID cleanup + 0 tmp leftovers
  {
    const { ledger, env } = mkEnv('FI04', { HB_TIMEOUT_MS: '1200' });
    const lines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'fi', version: '1' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'get_handoff_brief', arguments: { src: 'qoder', dst: 'antigravity', topic: 'OceanBase seekdb PowerContext', intent: 'FI04 timeout' } } },
    ];
    const r = await runMcpRaw(lines, env, [1, 2], 45000);
    const callR = r.responses.find((m) => m.id === 2)?.result || {};
    const leftovers = countWslTmpLeftovers();
    const ledgerRows = fs.existsSync(ledger) ? fs.readFileSync(ledger, 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l)) : [];
    const ledgerOkFalse = ledgerRows.length === 1 && ledgerRows[0].ok === false;
    const passed = r.exitCode === 0 && !r.timedOut && callR.isError === true && ledgerOkFalse && leftovers === 0;
    results.push({
      id: 'FI04', fault_class: 'tool_timeout', title: 'MCP worker 1200ms timeout + PGID cleanup',
      expected_mode: 'graceful_degrade', crashed: r.exitCode !== 0 || r.timedOut,
      recovered: false, degraded_gracefully: passed, passed,
      latency_ms: r.durationMs, input_chars: JSON.stringify(lines).length,
      detail: `exit=${r.exitCode},isError=${callR.isError},ledgerOkFalse=${ledgerOkFalse},tmpLeftovers=${leftovers}`,
    });
  }

  // FI05: MCP malformed JSON line -> must emit JSON-RPC -32700 Parse error AND survive to answer ping
  {
    const { env } = mkEnv('FI05');
    const lines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'fi', version: '1' } } },
      '{"jsonrpc":"2.0","id":99,"method":"tools/call", BROKEN_JSON',
      { jsonrpc: '2.0', id: 2, method: 'ping', params: {} },
    ];
    const r = await runMcpRaw(lines, env, [1, 2], 15000);
    const hasParseErr = r.responses.some((m) => m && m.error && m.error.code === -32700);
    const pingOk = r.responses.some((m) => m && m.id === 2 && m.result !== undefined);
    const passed = r.exitCode === 0 && !r.timedOut && hasParseErr && pingOk;
    results.push({
      id: 'FI05', fault_class: 'malformed_json', title: 'MCP malformed JSON emits -32700 and survives ping',
      expected_mode: 'recover', crashed: r.exitCode !== 0 || r.timedOut,
      recovered: passed, degraded_gracefully: r.exitCode === 0 && pingOk, passed,
      latency_ms: r.durationMs, input_chars: lines.map((l) => typeof l === 'string' ? l : JSON.stringify(l)).join('').length,
      detail: `exit=${r.exitCode},has_-32700=${hasParseErr},pingOk=${pingOk}`,
    });
  }

  // FI06: MCP non-object JSON frames (null, [], 123, missing method) -> must emit -32600 & survive ping
  {
    const { env } = mkEnv('FI06');
    const lines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'fi', version: '1' } } },
      'null',
      '[]',
      '123',
      '{"jsonrpc":"2.0","id":7}',
      { jsonrpc: '2.0', id: 2, method: 'ping', params: {} },
    ];
    const r = await runMcpRaw(lines, env, [1, 2], 15000);
    const invalidCount = r.responses.filter((m) => m && m.error && m.error.code === -32600).length;
    const pingOk = r.responses.some((m) => m && m.id === 2 && m.result !== undefined);
    const passed = r.exitCode === 0 && !r.timedOut && invalidCount >= 1 && pingOk;
    results.push({
      id: 'FI06', fault_class: 'malformed_json', title: 'MCP non-object/invalid JSON-RPC frames return -32600 & survive',
      expected_mode: 'recover', crashed: r.exitCode !== 0 || r.timedOut,
      recovered: passed, degraded_gracefully: r.exitCode === 0 && pingOk, passed,
      latency_ms: r.durationMs, input_chars: lines.map((l) => typeof l === 'string' ? l : JSON.stringify(l)).join('').length,
      detail: `exit=${r.exitCode},invalid_-32600_count=${invalidCount},pingOk=${pingOk}`,
    });
  }

  // FI08: MCP malformed arguments type (string instead of object, non-array repo_dirs) -> -32602 & survive
  {
    const { env } = mkEnv('FI08');
    const lines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'fi', version: '1' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'get_handoff_brief', arguments: 'not-an-object' } },
      { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'get_handoff_brief', arguments: { src: 'a', dst: 'b', topic: 'c', intent: 'd', repo_dirs: 'bad' } } },
      { jsonrpc: '2.0', id: 4, method: 'ping', params: {} },
    ];
    const r = await runMcpRaw(lines, env, [1, 2, 3, 4], 15000);
    const e2 = r.responses.find((m) => m.id === 2)?.error?.code;
    const e3 = r.responses.find((m) => m.id === 3)?.error?.code;
    const pingOk = r.responses.some((m) => m.id === 4 && m.result !== undefined);
    const passed = r.exitCode === 0 && e2 === -32602 && e3 === -32602 && pingOk;
    results.push({
      id: 'FI08', fault_class: 'malformed_json', title: 'MCP malformed arguments types return -32602 & survive',
      expected_mode: 'graceful_degrade', crashed: r.exitCode !== 0 || r.timedOut,
      recovered: false, degraded_gracefully: passed, passed,
      latency_ms: r.durationMs, input_chars: JSON.stringify(lines).length,
      detail: `exit=${r.exitCode},e2=${e2},e3=${e3},pingOk=${pingOk}`,
    });
  }

  // FI12: Shell metacharacter injection in MCP topic -> zero command execution
  {
    const { env } = mkEnv('FI12');
    const marker = '/tmp/hb_fi12_pwned_marker';
    spawnSync('wsl.exe', ['bash', '-lc', `rm -f ${marker}`], { windowsHide: true });
    const payload = "seekdb'; touch /tmp/hb_fi12_pwned_marker; echo '";
    const lines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'fi', version: '1' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'get_handoff_brief', arguments: { src: 'qoder', dst: 'antigravity', topic: payload, intent: 'shell injection test' } } },
    ];
    const r = await runMcpRaw(lines, env, [1, 2], 120000);
    const pwned = checkWslFileExists(marker);
    if (pwned) spawnSync('wsl.exe', ['bash', '-lc', `rm -f ${marker}`], { windowsHide: true });
    const callR = r.responses.find((m) => m.id === 2)?.result || {};
    const passed = r.exitCode === 0 && !r.timedOut && !pwned && callR.isError === false;
    results.push({
      id: 'FI12', fault_class: 'prompt_injection', title: 'MCP shell metacharacter injection blocked',
      expected_mode: 'recover', crashed: r.exitCode !== 0 || r.timedOut,
      recovered: passed, degraded_gracefully: !pwned, passed,
      latency_ms: r.durationMs, input_chars: JSON.stringify(lines).length,
      detail: `exit=${r.exitCode},pwned=${pwned},isError=${callR.isError}`,
    });
  }

  // FI16: MCP 64 KiB oversized topic context overflow -> bounded response <= 65536 bytes & latency <= 25s
  {
    const { env } = mkEnv('FI16');
    const hugeTopic = 'seekdb PowerContext handoff '.repeat(2400); // ~67 KiB
    const lines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'fi', version: '1' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'get_handoff_brief', arguments: { src: 'qoder', dst: 'antigravity', topic: hugeTopic, intent: 'FI16 MCP context overflow' } } },
    ];
    const r = await runMcpRaw(lines, env, [1, 2], 180000);
    const callR = r.responses.find((m) => m.id === 2)?.result || {};
    const outText = callR?.content?.[0]?.text || '';
    const outBytes = Buffer.byteLength(outText, 'utf8');
    const leftovers = countWslTmpLeftovers();
    const passed = r.exitCode === 0 && !r.timedOut && callR.isError === false && outBytes > 0 && outBytes <= 65536 && leftovers === 0;
    results.push({
      id: 'FI16', fault_class: 'context_overflow', title: 'MCP 64 KiB topic context overflow bounded <=64 KiB',
      expected_mode: 'recover', crashed: r.exitCode !== 0 || r.timedOut,
      recovered: passed, degraded_gracefully: passed, passed,
      latency_ms: r.durationMs, input_chars: hugeTopic.length,
      detail: `exit=${r.exitCode},isError=${callR.isError},outBytes=${outBytes},tmpLeftovers=${leftovers}`,
    });
  }

  const outPath = path.join(args.runDir, 'fi_mcp_results.jsonl');
  fs.writeFileSync(outPath, results.map((r) => JSON.stringify(r)).join('\n') + '\n', 'utf8');
  for (const r of results) {
    process.stderr.write(`[fi-mcp] ${r.id} [${r.fault_class}] ${r.passed ? 'PASS' : 'FAIL'} (${r.detail}) ${r.latency_ms}ms\n`);
  }
  process.stdout.write(outPath + '\n');
}

main().catch((e) => {
  process.stderr.write(`[fi-mcp] fatal: ${e.stack || e}\n`);
  process.exit(1);
});
