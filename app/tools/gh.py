from __future__ import annotations

import asyncio
import os
from typing import Optional

from app.config import get_settings


class GhCommandError(RuntimeError):
    def __init__(self, cmd: list[str], code: int, stderr: str) -> None:
        super().__init__(f"gh {' '.join(cmd[1:])} failed (exit {code}): {stderr}")
        self.cmd = cmd
        self.code = code
        self.stderr = stderr


async def _run(cmd: list[str], env: Optional[dict] = None, stdin: Optional[str] = None):
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        env={**os.environ, **(env or {})},
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out_bytes, err_bytes = await proc.communicate(
        input=stdin.encode() if stdin is not None else None
    )
    return proc.returncode, out_bytes.decode(errors="replace"), err_bytes.decode(errors="replace")


def _env() -> dict:
    return {"GH_TOKEN": get_settings().gh_token}


def _check(code: int, cmd: list[str], stdout: str, stderr: str) -> str:
    if code != 0:
        raise GhCommandError(cmd, code, stderr)
    return stdout


async def pr_diff(repo: str, pr_number: int) -> str:
    cmd = ["gh", "pr", "diff", str(pr_number), "--repo", repo]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def pr_comment(repo: str, pr_number: int, *, body: str) -> str:
    cmd = ["gh", "pr", "comment", str(pr_number), "--repo", repo, "--body-file", "-"]
    code, out, err = await _run(cmd, env=_env(), stdin=body)
    return _check(code, cmd, out, err)


async def pr_add_label(repo: str, pr_number: int, label: str) -> str:
    cmd = ["gh", "pr", "edit", str(pr_number), "--repo", repo, "--add-label", label]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def pr_request_review(repo: str, pr_number: int, reviewers: list[str]) -> str:
    cmd = ["gh", "pr", "edit", str(pr_number), "--repo", repo]
    for r in reviewers:
        cmd += ["--add-reviewer", r]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def run_list(repo: str, *, branch: Optional[str] = None, limit: int = 20) -> str:
    cmd = ["gh", "run", "list", "--repo", repo, "--limit", str(limit), "--json",
           "databaseId,name,status,conclusion,headSha,event"]
    if branch:
        cmd += ["--branch", branch]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def run_view_log(repo: str, run_id: int) -> str:
    cmd = ["gh", "run", "view", str(run_id), "--repo", repo, "--log"]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def commit_status_set(
    repo: str, sha: str, *, state: str, description: str, context: str
) -> str:
    cmd = [
        "gh", "api",
        f"repos/{repo}/statuses/{sha}",
        "-X", "POST",
        "-f", f"state={state}",
        "-f", f"description={description[:140]}",
        "-f", f"context={context}",
    ]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)
