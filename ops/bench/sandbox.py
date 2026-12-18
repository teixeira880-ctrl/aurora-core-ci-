"""Grader sandbox for the code benchmarks (Linux benchmark host only).

Scope: runs model-generated Python plus the dataset's test code, which are both untrusted. It is the isolation used to GRADE the
benchmarks. It is NOT the product's code-execution feature (mission priority 12), and it does not run on the Windows Acer.

Isolation, all from the kernel, no daemon needed (`setpriv` and `unshare` from util-linux >= 2.38):
- unprivileged uid FIRST: setpriv drops to uid/gid 65534 (nobody) with no groups before any namespace is created. Without this
  step, `unshare -r` run by the container's root maps the sandbox's "root" to kernel uid 0, which kept write access to
  root-owned files such as /proc/sys/kernel/core_pattern (found in review on 2026-12-09, now an escape test);
- user namespace (-r): "root" inside maps to uid 65534 outside; no capabilities in the parent namespace;
- network namespace (-n): only an unconfigured loopback, so no route anywhere;
- mount namespace (-m): tmpfs over /root /home /tmp /var /opt /srv /mnt /run /dev/shm hides the repository, the scratchpad,
  credentials and proxy files; / /dev and /sys/fs/cgroup are remounted read-only;
- PID namespace (-p -f --mount-proc --kill-child): host processes are invisible; killing the namespace's init kills everything;
- `env -i`: no inherited environment (no proxy variables, no tokens);
- rlimits via prlimit: CPU seconds, address space, file size, open files, no core dumps, and a process cap (RLIMIT_NPROC is
  enforced because the real uid is 65534, not 0);
- wall-clock timeout in the caller: the whole process group is killed.
Limitation: no cgroup v2 in this container, so memory is capped per process (RLIMIT_AS), not per sandbox.
"""
import os, signal, subprocess, time

SETUP = r"""
set -e
for d in /root /home /tmp /var /opt /srv /mnt /run /dev/shm; do [ -d $d ] && mount -t tmpfs -o size=64m,nosuid,nodev tmpfs $d; done
mount -o remount,bind,ro /dev
[ -d /sys/fs/cgroup ] && mount -o remount,bind,ro /sys/fs/cgroup || true
mount -o remount,bind,ro /
mkdir /tmp/w; cd /tmp/w
cat > prog.py
exec env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp/w LANG=C.UTF-8 \
  prlimit --cpu=$SBX_CPU --as=$SBX_AS --fsize=$SBX_FSIZE --nofile=64 --core=0 --nproc=$SBX_NPROC \
  python3 -I -B prog.py
"""

MAX_OUT = 64 * 1024


SANDBOX_UID = 65534


def _uid_procs(uid=None):
    uid, n = (os.getuid() if uid is None else uid), 0
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                if os.stat("/proc/" + p).st_uid == uid: n += 1
            except OSError: pass
    return n


def run(code, timeout=10, cpu=None, mem_mb=1024, fsize_mb=16, extra_procs=32):
    """Run `code` (a Python program) in the sandbox. Returns {status, rc, stdout, stderr, seconds}.
    status: ok (rc 0) | error (rc != 0) | timeout."""
    # RLIMIT_NPROC counts every process of the real uid (65534), so the cap is relative to what already runs as that uid.
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "SBX_CPU": str(cpu or int(timeout) + 1), "SBX_AS": str(mem_mb * 2**20),
           "SBX_FSIZE": str(fsize_mb * 2**20), "SBX_NPROC": str(_uid_procs(SANDBOX_UID) + extra_procs)}
    t0 = time.monotonic()
    p = subprocess.Popen(["setpriv", "--reuid", str(SANDBOX_UID), "--regid", str(SANDBOX_UID), "--clear-groups", "unshare", "-r", "-n", "-m", "-p", "-f", "--mount-proc", "--kill-child", "sh", "-c", SETUP],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
    try:
        out, err = p.communicate(code.encode(), timeout=timeout)
        status = "ok" if p.returncode == 0 else "error"
    except subprocess.TimeoutExpired:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        out, err = p.communicate(); status = "timeout"
    return {"status": status, "rc": p.returncode, "stdout": out[:MAX_OUT].decode("utf-8", "replace"),
            "stderr": err[-MAX_OUT:].decode("utf-8", "replace"), "seconds": round(time.monotonic() - t0, 3)}


def available():
    r = run("print(6*7)", timeout=10)
    return r["status"] == "ok" and r["stdout"].strip() == "42"
