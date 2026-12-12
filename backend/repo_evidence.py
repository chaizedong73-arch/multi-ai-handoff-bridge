"""Bounded offline repository evidence. No index writes, network, or LLM calls."""
from pathlib import Path
import os
import re
import subprocess
import stat
import threading

MAX_REPOS = 3
MAX_COMMITS = 120
MAX_LOGS = 3
MAX_LOG_BYTES = 128 * 1024


def _root(value):
    if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", str(value)):
        value = "/mnt/" + str(value)[0].lower() + "/" + str(value)[3:].replace("\\", "/")
    p = Path(value).expanduser()
    if not p.exists():
        return None
    p = p.resolve()
    if p.is_file():
        p = p.parent
    for parent in (p, *p.parents):
        if (parent / ".git").exists():
            return parent
    return p if any(p.glob("维护日志*.md")) or (p / "DEVLOG.md").is_file() else None


def _git_log(root, env):
    """Drain at most 128 KiB, kill on overflow or 3s wall time, always reap."""
    with subprocess.Popen(
        ["git", "--no-pager", "-C", str(root), "log", f"-{MAX_COMMITS}",
         "--format=%h%x09%as%x09%s", "--no-show-signature"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env) as proc:
        timer = threading.Timer(3, proc.kill)
        timer.start()
        try:
            data = bytearray()
            while len(data) <= MAX_LOG_BYTES:
                chunk = proc.stdout.read(min(8192, MAX_LOG_BYTES + 1-len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) > MAX_LOG_BYTES:
                proc.kill()
                proc.wait()
                return ""
            return data.decode("utf-8", errors="replace") if proc.wait() == 0 else ""
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def _read_log(file, root):
    """Reject symlinks/special files before open, then verify the opened inode."""
    before = os.lstat(file)
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_LOG_BYTES:
        return None
    resolved = file.resolve()
    if not resolved.is_relative_to(root.resolve()):
        return None
    flags = os.O_RDONLY
    if os.name == "posix":
        flags |= os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(file, flags)
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        if (not stat.S_ISREG(actual.st_mode) or actual.st_size > MAX_LOG_BYTES
                or (actual.st_dev, actual.st_ino) != (before.st_dev, before.st_ino)):
            return None
        data = stream.read(MAX_LOG_BYTES+1)
        return (data, actual.st_mtime) if len(data) <= MAX_LOG_BYTES else None


def collect_evidence(repo_dirs=(), hints=(), kws=()):
    """Explicit roots first; hints are existing paths only. Never recurse."""
    roots, lines, explicit = [], [], set()
    words = {str(k).lower() for k in kws if str(k).strip()}
    def hits(text):
        return sum(word in text.lower() for word in words)
    for value in list(repo_dirs) + list(hints)[:24]:
        try:
            root = _root(value)
        except (OSError, ValueError):
            continue
        if root and value in repo_dirs:
            explicit.add(root)
        if root and root not in roots:
            roots.append(root)
        if len(roots) == MAX_REPOS:
            break
    for root in roots:
        commits, log_rows = [], []
        env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
        try:
            output = _git_log(root, env)
            for row in output.splitlines()[:MAX_COMMITS]:
                parts = row.split("\t", 2)
                if len(parts) == 3:
                    sha, date, subject = parts
                    commits.append((hits(subject), date, -len(commits), f"  - git:{sha} · {date} · {root.name} — {subject[:240]}"))
        except (OSError, subprocess.TimeoutExpired):
            pass
        logs = sorted(root.glob("维护日志*.md"))
        if (root / "DEVLOG.md").is_file():
            logs.append(root / "DEVLOG.md")
        for file in logs[:MAX_LOGS]:
            try:
                read = _read_log(file, root)
                if read is None:
                    continue
                data, mtime = read
                for n, row in enumerate(data.decode("utf-8-sig", errors="replace").splitlines(), 1):
                    if row.strip() and hits(row):
                        log_rows.append((hits(row), mtime, n, f"  - log:{file.name}:{n} · {root.name} — {row.strip()[:240]}"))
            except OSError:
                continue
        matched = sorted((row for row in commits if row[0]), reverse=True)[:8]
        logs_matched = sorted(log_rows, reverse=True)[:8]
        selected = [row[3] for row in matched + logs_matched]
        if not selected and root in explicit:
            selected = [row[3] + "（无主题关键词命中，仅列最近提交）" for row in commits[:3]]
        lines.extend(selected[:max(0, 24-len(lines))])
    return lines
