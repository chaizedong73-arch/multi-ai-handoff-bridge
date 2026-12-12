#!/usr/bin/env node
// Project C · Item 1: Real MCP stdio trajectory evaluation runner (T37–T40).
// Spawns mcp/handoff-bridge-mcp.mjs over stdio with isolated ledger/tmp dirs,
// records protocol sequence, timings, error contracts, ledger writes, and
// residual /tmp/hb-mcp-* checks. Does NOT modify production state.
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
  const out = { benchmark: path.join(EVAL_DIR, 'benchmark_v1.json'), runDir: '', pyWsl: '$HOME/recallloop-venv/bin/python' };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--benchmark' && argv[i + 1]) out.benchmark = argv[++i];
    else if (argv[i] === '--run-dir' && argv[i + 1]) out.runDir = argv[++i];
    else if (argv[i] === '--py-wsl' && argv[i + 1]) out.pyWsl = argv[++i];
  }
  if (!out.runDir) {
    const ts = new Date().toISOString().replace(/[:.]/g, '-');
    out.runDir = path.join(EVAL_DIR, 'runs', `mcp-${ts}`);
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

function runMcpSession(requests, envExtra, timeoutMs = 120000) {
  return new Promise((resolve) => {
    const startedAt = Date.now();
    const env = {
      ...process.env,
      HB_AGENT: 'eval-harness',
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

    const expectedResponseCount = requests.filter((r) => typeof r === 'object' && r && r.id !== undefined && r.id !== null).length;

    const done = (exitCode) => {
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
      done(-1);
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
          responses.push({ ts: Date.now() - startedAt, msg: JSON.parse(line) });
        } catch (e) {
          parseErrors.push(e.message);
        }
        if (responses.length >= expectedResponseCount) {
          try { child.stdin.end(); } catch {}
        }
      }
    });

    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (d) => { stderr += d; });
    child.on('error', (e) => { stderr += `\nspawn error: ${e.message}`; done(-2); });
    child.on('close', (code) => done(code));

    for (const req of requests) {
      if (typeof req === 'string') {
        child.stdin.write(req + '\n');
      } else {
        child.stdin.write(JSON.stringify(req) + '\n');
      }
    }
    if (expectedResponseCount === 0) {
      child.stdin.end();
    }
  });
}

async function runTask(task, mcpTmpDir, pyWsl) {
  const taskTmp = path.join(mcpTmpDir, task.id);
  fs.mkdirSync(taskTmp, { recursive: true });
  const ledgerPath = path.join(taskTmp, 'call-ledger.jsonl');
  const briefDir = path.join(taskTmp, 'briefs');
  const envExtra = {
    HB_PY_WSL: pyWsl,
    HB_LEDGER: ledgerPath,
    HB_TMP: taskTmp,
    HB_BRIEF_DIR: briefDir,
  };

  let requests = [];
  let sessionTimeoutMs = 30000;
  if (task.mode === 'mcp_handshake') {
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      { jsonrpc: '2.0', method: 'notifications/initialized', params: {} },
      { jsonrpc: '2.0', id: 2, method: 'ping', params: {} },
      { jsonrpc: '2.0', id: 3, method: 'tools/list', params: {} },
    ];
  } else if (task.mode === 'mcp_unknown_tool') {
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: task.params.tool_name, arguments: {} } },
    ];
  } else if (task.mode === 'mcp_missing_arg') {
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: task.params.tool_name, arguments: task.params.arguments } },
    ];
  } else if (task.mode === 'mcp_brief_call') {
    sessionTimeoutMs = 180000;
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} },
      { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: task.params.tool_name, arguments: task.params.arguments } },
    ];
  } else if (task.mode === 'mcp_malformed_json') {
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      String(task.params.raw_bad_line || '{bad'),
      { jsonrpc: '2.0', id: 2, method: 'ping', params: {} },
    ];
  } else if (task.mode === 'mcp_timeout') {
    sessionTimeoutMs = 45000;
    envExtra.HB_TIMEOUT_MS = String(task.params.timeout_ms || 1200);
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: task.params.tool_name, arguments: task.params.arguments } },
    ];
  } else if (task.mode === 'mcp_context_overflow') {
    sessionTimeoutMs = 180000;
    const hugeTopic = String(task.params.topic_repeat_unit || 'seekdb ').repeat(Number(task.params.topic_repeat_count || 1200));
    requests = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'eval', version: '1.0' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: task.params.tool_name, arguments: { ...task.params.arguments, topic: hugeTopic } } },
    ];
  }

  const res = await runMcpSession(requests, envExtra, sessionTimeoutMs);

  let ledgerEntries = [];
  if (fs.existsSync(ledgerPath)) {
    ledgerEntries = fs.readFileSync(ledgerPath, 'utf8')
      .split('\n')
      .filter((l) => l.trim())
      .map((l) => { try { return JSON.parse(l); } catch { return { parseError: true }; } });
  }

  let briefFileWsl = null;
  let briefBytes = 0;
  const byId = Object.fromEntries(res.responses.map((r) => [r.msg.id, r]));
  const callId = task.mode === 'mcp_brief_call' ? 3 : (task.mode === 'mcp_context_overflow' ? 2 : null);
  if (callId !== null && byId[callId]?.msg?.result?.content?.[0]?.text) {
    const briefText = byId[callId].msg.result.content[0].text;
    briefBytes = Buffer.byteLength(briefText, 'utf8');
    const briefOut = path.join(taskTmp, 'returned_brief.md');
    fs.writeFileSync(briefOut, briefText, 'utf8');
    briefFileWsl = winToWsl(briefOut);
  }

  const tmpLeftovers = ['mcp_brief_call', 'mcp_timeout', 'mcp_context_overflow'].includes(task.mode) ? countWslTmpLeftovers() : 0;

  // Strip raw brief text from the serialized JSONL record (kept in local briefFileWsl only)
  const sanitizedResponses = res.responses.map((r) => {
    const copy = structuredClone(r);
    if (copy.msg?.result?.content?.[0]?.text && copy.msg.result.content[0].text.length > 300) {
      copy.msg.result.content[0].text = `<brief_omitted_len=${copy.msg.result.content[0].text.length}>`;
    }
    return copy;
  });

  return {
    task_id: task.id,
    family: task.family,
    mode: task.mode,
    title: task.title,
    sent_methods: requests.map((r) => (typeof r === 'string' ? 'RAW_MALFORMED_JSON' : r.method)),
    exit_code: res.exitCode,
    timed_out: res.timedOut,
    duration_ms: res.durationMs,
    parse_errors: res.parseErrors,
    responses: sanitizedResponses,
    ledger_count: ledgerEntries.length,
    ledger_last_ok: ledgerEntries.length ? !!ledgerEntries[ledgerEntries.length - 1].ok : null,
    ledger_last_duration_ms: ledgerEntries.length ? ledgerEntries[ledgerEntries.length - 1].duration_ms : null,
    brief_file_wsl: briefFileWsl,
    brief_bytes: briefBytes,
    tmp_leftovers: tmpLeftovers,
    stderr_has_host_path: /([A-Za-z]:\\Users\\|\/home\/|\/mnt\/c\/Users\/)/i.test(res.stderr),
  };
}

async function main() {
  const args = parseArgs(process.argv);
  const bench = JSON.parse(fs.readFileSync(args.benchmark, 'utf8'));
  const mcpTasks = bench.tasks.filter((t) => t.family === 'mcp_stdio');
  fs.mkdirSync(args.runDir, { recursive: true });
  const mcpTmpDir = path.join(args.runDir, 'mcp_tmp');
  fs.mkdirSync(mcpTmpDir, { recursive: true });
  const outPath = path.join(args.runDir, 'mcp_raw.jsonl');
  fs.writeFileSync(outPath, '', 'utf8');

  for (const task of mcpTasks) {
    process.stderr.write(`[mcp-eval] running ${task.id} (${task.mode})...\n`);
    const rec = await runTask(task, mcpTmpDir, args.pyWsl);
    fs.appendFileSync(outPath, JSON.stringify(rec) + '\n', 'utf8');
    process.stderr.write(`[mcp-eval] ${task.id} done exit=${rec.exit_code} ms=${rec.duration_ms}\n`);
  }
  process.stdout.write(outPath + '\n');
}

main().catch((e) => {
  process.stderr.write(`[mcp-eval] fatal: ${e.stack || e}\n`);
  process.exit(1);
});
