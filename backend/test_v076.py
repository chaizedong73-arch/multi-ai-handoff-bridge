"""Portable v0.7.6 contract tests: python -m unittest test_v076.py."""
import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
import shutil
from unittest.mock import patch


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"MULTI_AI_DATA_DIR": self.tmp.name, "HB_REPO_EVIDENCE": "0"})
        self.env.start()
        # No optional model or database packages are needed for these contracts.
        self.modules = patch.dict(sys.modules, {
            "config": types.SimpleNamespace(COLLECTION_NAME="isolated_test"),
            "store": types.SimpleNamespace(list_sessions=lambda: [])})
        self.modules.start()
        spec = importlib.util.spec_from_file_location("brief_test_module", Path(__file__).with_name("handoff_brief.py"))
        self.hb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hb)
        self.now = time.time()

    def tearDown(self):
        self.modules.stop()
        self.env.stop()
        self.tmp.cleanup()

    def event(self, owner, n, role="finished", age=40):
        return {"text": f"ProjectQuartz 已完成 修复 验证 {owner} result {n}",
                "score": 0.9 if owner == "external" else 0.6,
                "meta": {"owner": owner, "kind": "message", "role": role, "sessionKey": owner},
                "citation": {"srcFile": "events.jsonl", "srcLine": n,
                             "at": self.now-age*86400}}

    def render(self, rows):
        def retrieve(q, k, owner=None, after=None):
            return [r for r in rows if (not owner or self.hb._owner(r) == owner)
                    and (not after or r["citation"]["at"] >= after)][:k]
        with patch.object(self.hb, "_retrieve", side_effect=retrieve), \
             patch.object(self.hb, "_corpus_idf", return_value=({"projectquartz": 1}, 3, {}, {"projectquartz"})):
            return self.hb.build_brief("continue", "projectquartz", "source", "destination", repo_evidence=False)

    def test_owner_isolation_and_quota(self):
        rows = [self.event("external", n) for n in range(1, 80)]
        rows += [self.event("source", 100), self.event("source", 101, "summary"),
                 self.event("destination", 102), self.event("external", 103, "failed")]
        md = self.render(rows)
        for num in ("①", "②", "③", "④", "⑧"):
            section = md.split("## "+num)[1].split("\n## ")[0]
            self.assertNotIn("[external/", section)
        self.assertIn("[source/finished", md.split("## ②")[1].split("## ③")[0])
        self.assertIn("[source/summary", md.split("## ③")[1].split("## ④")[0])
        self.assertIn("[external/", md.split("## ⑤")[1].split("## ⑥")[0])

    def test_historical_window_and_invalid_future(self):
        md = self.render([self.event("source", 1, age=50), self.event("source", 2, age=40),
                          self.event("source", 3, age=-4)])
        self.assertIn("项目末段相对窗口", md)
        expected = self.hb._fmt_at(self.now-40*86400)
        self.assertIn(expected, md.split("## ①")[0])
        section = md.split("## ②")[1].split("## ③")[0]
        self.assertIn("events.jsonl:2", section)

    def test_owner_dedup_keeps_identical_results(self):
        d = self.hb._Dedup()
        a,b = self.event("external", 1), self.event("source", 2)
        b["text"] = a["text"]
        d.add(a); d.add(b)
        self.assertEqual(2, len(d.all()))

    def test_results_heading_once_and_no_missing_owner_label(self):
        rows = [self.event("source", n) for n in range(1, 5)]
        md = self.render(rows)
        section = md.split("## ②")[1].split("## ③")[0]
        self.assertEqual(1, section.count("【交出方 source 成果】"))
        with patch.object(self.hb, "_retrieve", return_value=rows), \
             patch.object(self.hb, "_corpus_idf", return_value=({},0,{},set())):
            md = self.hb.build_brief("continue","ProjectQuartz","source",None,repo_evidence=False)
        self.assertNotIn("None", md)

    def test_stale_index_reads_original_results_without_writes(self):
        import json
        file = Path(self.tmp.name)/"events.jsonl"
        event = {"source":"source", "kind":"finished", "sessionId":"demo",
                 "at":"2026-01-01T00:00:00Z", "result":"ProjectQuartz implemented"}
        file.write_text(json.dumps(event)+"\n", encoding="utf-8")
        before = file.read_bytes()
        d = self.hb._Dedup()
        with patch.dict(os.environ, {"MULTI_AI_EVENTS":str(file)}):
            self.hb._read_missing_results(d, {"source"}, ["ProjectQuartz"])
        self.assertEqual(1,len(d.all()))
        self.assertEqual(1,d.all()[0]["citation"]["srcLine"])
        self.assertEqual(before,file.read_bytes())


    def test_latest_timeline_and_future_exclusion(self):
        import re
        rows = [self.event("source",n,age=50-n/24) for n in range(1,26)]
        future = self.event("source",99999,age=-4); future["score"] = 1.0
        md = self.render(rows+[future])
        self.assertNotIn("events.jsonl:99999",md)
        section = md.split("## ⑧")[1].split("## ⑨")[0]
        self.assertEqual(list(range(6,26)),[int(n) for n in re.findall(r"events.jsonl:(\d+)",section)])
        undated = self.event("source",12); undated["citation"]["at"] = 0
        self.assertIn("events.jsonl:12",self.render([undated]))

    def test_malformed_and_oversize_event_lines(self):
        import json
        file = Path(self.tmp.name)/"events.jsonl"
        good = {"source":"source","kind":"finished","at":"2026-01-01T00:00:00Z","result":"ProjectQuartz valid"}
        file.write_text('null\n[]\n123\n{"source": []}\n{"source":"source","kind": []}\n'
                        +'x'*(1024*1024+55)+'\n'+json.dumps(good)+'\n',encoding="utf-8")
        d = self.hb._Dedup()
        with patch.dict(os.environ,{"MULTI_AI_EVENTS":str(file)}):
            self.hb._read_missing_results(d,{"source"},["ProjectQuartz"])
        self.assertEqual([7],[r["citation"]["srcLine"] for r in d.all()])

    def test_future_one_hour_index_and_raw_event(self):
        import datetime, json
        future = self.event("source",88888,age=-1/24)
        future["score"] = 1.0
        self.assertNotIn("events.jsonl:88888",self.render([self.event("source",1),future]))
        file = Path(self.tmp.name)/"events.jsonl"
        file.write_text(json.dumps({"source":"source","kind":"finished",
                        "at":datetime.datetime.fromtimestamp(self.now+3600,datetime.timezone.utc).isoformat(),
                        "result":"ProjectQuartz future result"})+"\n",encoding="utf-8")
        d = self.hb._Dedup()
        with patch.dict(os.environ,{"MULTI_AI_EVENTS":str(file)}):
            self.hb._read_missing_results(d,{"source"},["ProjectQuartz"],now=self.now)
        self.assertEqual([],d.all())


class RepoTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix","POSIX symlink/FIFO contract")
    def test_external_symlink_and_fifo_are_skipped(self):
        from repo_evidence import collect_evidence
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"repo"; root.mkdir(); (root/".git").mkdir()
            secret = Path(tmp)/"secret"; secret.write_text("ProjectQuartz SECRET")
            (root/"维护日志-link.md").symlink_to(secret)
            os.mkfifo(root/"维护日志-fifo.md")
            (root/"DEVLOG.md").write_text("ProjectQuartz safe")
            start = time.monotonic()
            rows = collect_evidence([str(root)],kws=["ProjectQuartz"])
            self.assertLess(time.monotonic()-start,4)
            self.assertNotIn("SECRET","\n".join(rows))
            self.assertIn("safe","\n".join(rows))

    def test_git_output_budget(self):
        from repo_evidence import _git_log
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git","init","-q",tmp],check=True)
            body = Path(tmp)/"message.txt"; body.write_text("x"*200000)
            subprocess.run(["git","-C",tmp,"-c","user.name=Test","-c","user.email=test@example.invalid",
                            "commit","--allow-empty","-q","-F",str(body)],check=True)
            self.assertEqual("",_git_log(Path(tmp),os.environ.copy()))
    def test_git_and_log_read_only(self):
        from repo_evidence import collect_evidence, MAX_LOG_BYTES
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            subprocess.run(["git", "init", "-q", folder], check=True)
            log = p/"维护日志.md"
            log.write_text("ProjectQuartz completed\nsecond line\n", encoding="utf-8")
            subprocess.run(["git", "-C", folder, "add", "."], check=True)
            subprocess.run(["git", "-C", folder, "-c", "user.name=Test",
                            "-c", "user.email=test@example.invalid", "commit", "-qm", "ProjectQuartz evidence"], check=True)
            before = log.read_bytes()
            out = "\n".join(collect_evidence([folder], kws=["ProjectQuartz"]))
            self.assertRegex(out, r"git:[0-9a-f]+")
            self.assertIn("log:维护日志.md:1", out)
            self.assertEqual(before, log.read_bytes())
            log.write_bytes(b"x"*(MAX_LOG_BYTES+1))
            self.assertNotIn("log:", "\n".join(collect_evidence([folder], kws=["ProjectQuartz"])))

    def test_repo_topic_filter_order_and_global_limit(self):
        from repo_evidence import collect_evidence
        with tempfile.TemporaryDirectory() as tmp:
            roots = []
            for i in range(3):
                root = Path(tmp)/str(i); root.mkdir(); roots.append(str(root))
                subprocess.run(["git","init","-q",str(root)],check=True)
                for subject in ("unrelated commit", "ProjectQuartz relevant commit"):
                    subprocess.run(["git","-C",str(root),"-c","user.name=Test",
                                    "-c","user.email=test@example.invalid","commit",
                                    "--allow-empty","-qm",subject],check=True)
                (root/"维护日志.md").write_text("unrelated log\n"+"\n".join(
                    f"ProjectQuartz relevant line {n}" for n in range(30)),encoding="utf-8")
            rows = collect_evidence(roots,kws=["ProjectQuartz"])
            self.assertEqual(24,len(rows))
            self.assertTrue(all("ProjectQuartz" in row for row in rows))
            self.assertFalse(any("unrelated" in row for row in rows))
            log_rows = [row for row in rows if "log:" in row]
            self.assertIn("line 29", log_rows[0])
            fallback = collect_evidence(roots,kws=["no-match-key"])
            self.assertLessEqual(len(fallback),9)
            self.assertTrue(all("无主题关键词命中，仅列最近提交" in row for row in fallback))
            self.assertEqual([],collect_evidence(hints=roots,kws=["no-match-key"]))

    def test_repo_output_is_separate(self):
        # Integration uses fake events; all core citations remain events.jsonl.
        t = BriefTests(); t.setUp()
        try:
            with patch.object(t.hb, "_retrieve", return_value=[t.event("source", 1)]), \
                 patch.object(t.hb, "_corpus_idf", return_value=({},0,{},set())), \
                 patch("repo_evidence.collect_evidence", return_value=["  - git:abc123 · 2026-01-01 · demo"]):
                with patch.dict(os.environ, {"HB_REPO_EVIDENCE":"1"}):
                    md = t.hb.build_brief("continue","ProjectQuartz","source","destination",repo_dirs=[t.tmp.name])
            core, extra = md.split("## ⑩")
            self.assertNotIn("git:abc123", core)
            self.assertIn("events.jsonl:", core)
            self.assertIn("git:abc123", extra)
        finally:
            t.tearDown()


class McpTests(unittest.TestCase):
    def test_generated_shell_failure_and_fallback(self):
        # Evaluate the actual generated shell without launching stdio or WSL.
        script = Path(__file__).resolve().parents[1]/"mcp"/"handoff-bridge-mcp.mjs"
        source = script.read_text(encoding="utf-8")
        self.assertIn("version: '0.7.6'", source)
        self.assertNotIn("'if [ $rc -ne 0 ];", source)
        self.assertIn("HB_REGISTRY", source)
        for name in ("HB_BACKEND_DIR","hb-backend","HB_VENV_PY","recallloop-venv","command -v python3"):
            self.assertIn(name, source)
        if os.name == "nt":
            self.skipTest("Shell execution requires bash; run under WSL")
        node = shutil.which("node") or shutil.which("node.exe")
        if not node and Path("/mnt/c/Program Files/nodejs/node.exe").exists():
            node = "/mnt/c/Program Files/nodejs/node.exe"
        self.assertIsNotNone(node, "Node.js required for MCP contract")
        windows_node = str(node).endswith(".exe")
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent if windows_node else None) as tmp:
            home = Path(tmp)
            backend = home/"hb-backend"; backend.mkdir()
            (backend/"handoff_brief.py").write_text("import sys\nprint('precise-worker-failure',file=sys.stderr)\nsys.exit(19)\n")
            (home/"handoff-bridge.env").write_text('HB_VENV_PY="'+sys.executable+'"\n')
            # Extract the script builder's actual output through a temporary Node module.
            prefix = source.split("// ---------- stdio 循环")[0]
            prefix = prefix.replace("const scriptWsl = winToWsl(scriptWin);", "const scriptWsl = winToWsl(scriptWin);")
            prefix = prefix.replace("    fs.writeFileSync(scriptWin, script,", "    process.stdout.write(script); return;\n    fs.writeFileSync(scriptWin, script,")
            prefix += "\nrunBrief({src:'source',dst:'destination',topic:'ProjectQuartz',intent:'continue'});\n"
            module = home/"builder.mjs"; module.write_text(prefix)
            env = dict(os.environ, HOME=tmp, HB_TOOL_DIR=tmp, HB_TMP=tmp,
                       HB_BACKEND_WSL="", HB_PY_WSL="/nonexistent-python", HB_CATCHUP="0")
            module_arg = str(module)
            if windows_node:
                module_arg = subprocess.check_output(["wslpath","-w",module_arg],text=True).strip()
                win_tmp = subprocess.check_output(["wslpath","-w",tmp],text=True).strip()
                env.update(HB_TOOL_DIR=win_tmp, HB_TMP=win_tmp)
                env["WSLENV"] = ":".join([env.get("WSLENV",""), "HB_TOOL_DIR","HB_TMP","HB_BACKEND_WSL","HB_PY_WSL","HB_CATCHUP"])
            generated = subprocess.check_output([node,module_arg], env=env, text=True)
            self.assertNotIn("${errWsl}", generated)
            shell = home/"run.sh"; shell.write_text(generated)
            result = subprocess.run(["bash",str(shell)],env=env,capture_output=True,text=True)
            self.assertEqual(19,result.returncode)
            self.assertIn("precise-worker-failure",result.stderr)
            import re
            for metadata in re.findall(r"/tmp/hb-mcp-[^\s\"']+\.pid",generated):
                Path(metadata).unlink(missing_ok=True)
            # Neither standard backend paths nor .env Python can mask failures:
            # only the explicit HOME-prefixed candidates are valid here.
            backend.rename(home/"custom-backend")
            (home/"handoff-bridge.env").write_text('HB_VENV_PY="/invalid-python"\n')
            (home/"python-link").symlink_to(sys.executable)
            env.update(HB_BACKEND_WSL="~/custom-backend",HB_PY_WSL="$HOME/python-link")
            generated = subprocess.check_output([node,module_arg],env=env,text=True)
            shell.write_text(generated)
            result = subprocess.run(["bash",str(shell)],env=env,capture_output=True,text=True)
            self.assertEqual(19,result.returncode,result.stderr)
            self.assertIn("precise-worker-failure",result.stderr)
            import re
            for path in re.findall(r"/tmp/hb-mcp-[^\s\"']+",generated):
                if path.endswith(".pid"):
                    # Publication intentionally survives launcher exit until
                    # the Node host acknowledges close and removes metadata.
                    Path(path).unlink(missing_ok=True)
                self.assertFalse(Path(path).exists())


class BoundaryTests(unittest.TestCase):
    def test_eval_only_counts_structured_citations(self):
        spec = importlib.util.spec_from_file_location("eval_test",Path(__file__).with_name("eval_multi_agent.py"))
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{"handoff_brief":types.SimpleNamespace()}):
            spec.loader.exec_module(module)
        self.assertEqual(["Real-2"],module.section_owners(
            "  - text [fake/role]\n    ← events.jsonl:1 · date  [Real-2/finished score=1]\n","②"))
        self.assertEqual(["Real_3"],module.section_owners(
            "  - 2026-01-01 12:00  [Real_3/finished] [fake/role] text\n","⑧"))
        self.assertEqual(1,module.repo_item_count(
            "## ②\ntext git:deadbeef log:x:1\n## ⑩ evidence\ntext git:deadbeef\n  - log:real.md:2 — text\n"))

    @unittest.skipUnless(os.name == "posix","bash candidate contract")
    def test_serve_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            current = home/"source"; current.mkdir()
            backend = current/"backend"; backend.mkdir(); (backend/"main.py").touch()
            fake = home/"fake"; fake.mkdir(); (fake/"handoff_brief.py").touch()
            legacy = home/"handoff-bridge/backend"; legacy.mkdir(parents=True); (legacy/"main.py").touch()
            binary = home/"bin/python"; binary.parent.mkdir()
            binary.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD"\n'); binary.chmod(0o755)
            script = current/"serve-bridge.sh"
            shutil.copyfile(Path(__file__).resolve().parents[1]/"serve-bridge.sh",script)
            env = dict(os.environ,HOME=tmp,HB_BACKEND_WSL="$HOME/fake",HB_BACKEND_DIR="",
                       HB_PY_WSL="$HOME/bin/python",HB_VENV_PY="")
            self.assertEqual(str(backend),subprocess.check_output(["bash",str(script)],env=env,text=True).strip())
            env["HB_BACKEND_WSL"] = "~/handoff-bridge/backend"
            self.assertEqual(str(legacy),subprocess.check_output(["bash",str(script)],env=env,text=True).strip())

    @unittest.skipUnless(os.name == "posix","Linux process-group timeout contract")
    def test_node_short_timeout_kills_parent_and_child(self):
        self._run_timeout_contract(False)

    @unittest.skipUnless(os.name == "posix","Linux launch/cancel handshake")
    def test_timeout_before_pgid_publication_cancels_exec(self):
        self._run_timeout_contract(True)

    @unittest.skipUnless(os.name == "posix", "Linux ps failure contract")
    def test_ps_exit_two_retains_cancel_and_registry(self):
        self._run_timeout_contract(False, ps_failure=True)

    def _run_timeout_contract(self, delayed, ps_failure=False):
        import json
        node = shutil.which("node") or shutil.which("node.exe")
        if not node and Path("/mnt/c/Program Files/nodejs/node.exe").exists():
            node = "/mnt/c/Program Files/nodejs/node.exe"
        self.assertIsNotNone(node)
        windows_node = str(node).endswith(".exe")
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent if windows_node else None) as tmp:
            home = Path(tmp); backend = home/"backend"; backend.mkdir()
            marker = home/"processes.json"
            worker = ("import os,sys,time,signal,subprocess,json\n"
                      "signal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
                      "child=subprocess.Popen([sys.executable,'-c','import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(600)'])\n"
                      f"open({str(marker)!r},'w').write(json.dumps([os.getpid(),child.pid,os.getpgrp()]))\n"
                      "time.sleep(600)\n")
            (backend/"handoff_brief.py").write_text(worker)
            source = Path(__file__).resolve().parents[1]/"mcp/handoff-bridge-mcp.mjs"
            launcher_marker = home/"launcher.pid"
            if delayed:
                # Delay before the child's atomic publication, inside its new
                # process group. The cancellation must precede any Python exec.
                modified = source.read_text(encoding="utf-8").replace(
                    "      '#!/usr/bin/env bash',",
                    "      '#!/usr/bin/env bash',\n"+
                    "      "+json.dumps(f"echo $$ > '{launcher_marker}'; sleep 2")+" ,")
                source = home/"delayed.mjs"; source.write_text(modified)
            if ps_failure:
                modified = source.read_text(encoding="utf-8").replace(
                    "  alive() { members=", "  ps() { return 2; }; alive() { members=")
                modified = modified.replace("cleanupConfirmed = stopped.status === 0;",
                    "fs.writeFileSync(path.join(CFG.tmpDir, 'stop-status'), String(stopped.status)); cleanupConfirmed = stopped.status === 0;")
                source = home/"ps-failure.mjs"; source.write_text(modified)
            def node_path(path):
                return subprocess.check_output(["wslpath","-w",str(path)],text=True).strip() if windows_node else str(path)
            wrapper = home/"wsl-wrapper"; wrapper.write_text('#!/bin/sh\nexec "$@"\n'); wrapper.chmod(0o755)
            env = dict(os.environ,HB_TOOL_DIR=node_path(home),HB_TMP=node_path(home/"tmp"),
                       HB_BACKEND_WSL=str(backend),HB_PY_WSL=sys.executable,
                       HB_TIMEOUT_MS="1200",HB_CATCHUP="0",HB_REGISTRY="",
                       HB_WSL="wsl.exe" if windows_node else str(wrapper))
            if ps_failure:
                registry = home/"registry.mjs"
                registry.write_text("import fs from 'node:fs'; fs.appendFileSync(new URL('./registry-calls',import.meta.url),process.argv.slice(2).join(' ')+'\\n'); console.log('test-reg-id');")
                env["HB_REGISTRY"] = node_path(registry)
            env["WSLENV"] = ":".join([env.get("WSLENV","")]+[k for k in env if k.startswith("HB_")])
            driver = home/"driver.mjs"
            driver.write_text(
                "import {spawn} from 'node:child_process';\n"
                f"const c=spawn(process.execPath,[{json.dumps(node_path(source))}],{{env:process.env,windowsHide:true}});\n"
                "let b=''; c.stderr.resume(); const timer=setTimeout(()=>{c.kill();process.exit(2)},20000);\n"
                "c.stdout.on('data',d=>{b+=d;let n;while((n=b.indexOf('\\n'))>=0){let m=JSON.parse(b.slice(0,n));b=b.slice(n+1);if(m.id===1){console.log(JSON.stringify(m.result));clearTimeout(timer);c.stdin.end();}}});\n"
                "c.stdin.write(JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name:'get_handoff_brief',arguments:{src:'source',dst:'destination',topic:'ProjectQuartz',intent:'continue'}}})+'\\n');\n")
            result = subprocess.check_output([node,node_path(driver)],env=env,text=True,timeout=25)
            if marker.exists():
                pgid = json.loads(marker.read_text())[2]
                def cleanup_group():
                    import signal
                    try:
                        os.killpg(pgid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                self.addCleanup(cleanup_group)
            payload = json.loads(result)
            self.assertTrue(payload["isError"])
            self.assertIn("timeout",payload["content"][0]["text"])
            if ps_failure:
                self.assertIn("unconfirmed",payload["content"][0]["text"])
                self.assertEqual("8", (home/"tmp/stop-status").read_text())
                calls = (home/"registry-calls").read_text()
                self.assertIn("register", calls)
                self.assertNotIn("unregister", calls)
                import re
                run_script = next((home/"tmp").glob("run-*.sh")).read_text()
                paths = set(re.findall(r"/tmp/hb-mcp-[^\s\"']+", run_script))
                cancels = [Path(p) for p in paths if p.endswith(".cancel")]
                self.assertTrue(cancels)
                self.assertTrue(all(p.exists() for p in cancels))
                self.assertTrue(marker.exists())
                for pid in json.loads(marker.read_text())[:2]:
                    status = Path(f"/proc/{pid}/stat")
                    self.assertTrue(not status.exists() or status.read_text().split(')')[1].split()[0] == "Z")
                for p in paths:
                    Path(p).unlink(missing_ok=True)
                return
            self.assertNotIn("unconfirmed",payload["content"][0]["text"])
            if delayed:
                self.assertFalse(marker.exists(),"cancel must prevent Python worker exec")
                self.assertTrue(launcher_marker.exists())
                pid = int(launcher_marker.read_text())
                pids = [pid,pid,pid]
            else:
                self.assertTrue(marker.exists(),"stub worker must actually run before timeout")
                pids = json.loads(marker.read_text())
            for pid in pids[:2]:
                status = Path(f"/proc/{pid}/stat")
                self.assertTrue(not status.exists() or status.read_text().split(')')[1].split()[0] == "Z")
            # Check exactly this call's temporary names using the persisted shell.
            self.assertEqual([],list((home/"tmp").glob("run-*.sh")))
            import re
            ledger = [json.loads(line) for line in (home/"call-ledger.jsonl").read_text().splitlines()]
            self.assertFalse(ledger[-1]["ok"])
            self.assertFalse(list(Path("/tmp").glob("hb-mcp-*")))
            print("timeout-evidence="+json.dumps({"timeout_ms":1200,"parent_pid":pids[0],
                  "child_pid":pids[1],"pgid":pids[2],"running_members":0,
                  "tmp_remaining":0,"mcp_is_error":payload["isError"],
                  "prepublication":delayed,"python_started":marker.exists()}),file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
