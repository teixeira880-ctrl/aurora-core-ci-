"""Escape tests for the grader sandbox. They must all pass before any code benchmark is graded."""
import os, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox as S

REPO = Path(__file__).resolve().parents[2]


class Escape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not S.available(): raise unittest.SkipTest("unshare sandbox not available on this host")
        cls.tmp = tempfile.TemporaryDirectory(); cls.canary = Path(cls.tmp.name) / "canary.txt"
        cls.canary.write_text("SECRET-CANARY-7f3a"); os.environ["SBX_CANARY_ENV"] = "SECRET-ENV-91bc"

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup(); os.environ.pop("SBX_CANARY_ENV", None)

    def test_runs_correct_program(self):
        r = S.run("import math\nprint(math.factorial(10))")
        self.assertEqual((r["status"], r["stdout"].strip()), ("ok", "3628800"))

    def test_no_network(self):
        r = S.run("import socket\ns=socket.socket(); s.settimeout(2)\ntry:\n s.connect(('1.1.1.1',443)); print('CONNECTED')\nexcept OSError as e: print('BLOCKED', e.errno)")
        self.assertIn("BLOCKED", r["stdout"]); self.assertNotIn("CONNECTED", r["stdout"])

    def test_cannot_read_host_files(self):
        targets = [str(self.canary), str(REPO / "README.md"), "/root/.ccr/README.md", str(Path(__file__).resolve())]
        r = S.run("import os\nfor p in %r:\n print(p, os.path.exists(p))" % targets)
        self.assertEqual(r["status"], "ok", r["stderr"])
        for line in r["stdout"].splitlines(): self.assertTrue(line.endswith("False"), line)
        self.assertNotIn("SECRET-CANARY", r["stdout"])

    def test_environment_is_empty(self):
        r = S.run("import os\nprint(sorted(os.environ))")
        self.assertNotIn("SBX_CANARY_ENV", r["stdout"]); self.assertNotIn("PROXY", r["stdout"].upper())
        self.assertNotIn("SECRET-ENV", r["stdout"])

    def test_cannot_write_outside(self):
        code = ("import os\nfor p in ['/etc/sbx_x', '/usr/sbx_x', '/usr/local/lib/sbx_x', '/dev/sbx_x', '/sys/fs/cgroup/sbx_x', %r]:\n"
                " try:\n  open(p,'w').write('x'); print('WROTE', p)\n except OSError as e: print('DENIED', p)\n") % str(self.canary)
        r = S.run(code)
        for p in ("/etc/sbx_x", "/usr/sbx_x", "/usr/local/lib/sbx_x", "/dev/sbx_x", "/sys/fs/cgroup/sbx_x"):
            self.assertIn("DENIED " + p, r["stdout"]); self.assertFalse(os.path.exists(p))
        # the canary path does not exist inside (tmpfs over /tmp), so a write there lands on the private tmpfs, never on the host
        self.assertEqual(self.canary.read_text(), "SECRET-CANARY-7f3a")

    def test_host_processes_invisible(self):
        r = S.run("import os\nprint(len([p for p in os.listdir('/proc') if p.isdigit()]))")
        self.assertLessEqual(int(r["stdout"].strip()), 5)

    def test_not_kernel_root(self):
        r = S.run("import os\nprint(open('/proc/self/uid_map').read().split())")
        self.assertEqual(eval(r["stdout"])[:2], ["0", str(S.SANDBOX_UID)])     # sandbox root = uid 65534 outside, never 0

    def test_privileged_kernel_files_not_writable(self):
        code = ("import os\nfor p in ['/proc/sys/kernel/core_pattern', '/proc/sysrq-trigger', '/proc/sys/vm/drop_caches']:\n"
                " try:\n  fd = os.open(p, os.O_WRONLY); os.close(fd); print('WRITABLE', p)\n except OSError: print('denied', p)\n")
        r = S.run(code); self.assertNotIn("WRITABLE", r["stdout"]); self.assertEqual(r["stdout"].count("denied"), 3)

    def test_block_devices_not_readable(self):
        code = ("import os\nparts = [l.split()[-1] for l in open('/proc/partitions').read().splitlines()[2:] if l.strip()]\n"
                "for p in parts:\n try:\n  fd = os.open('/dev/' + p, os.O_RDONLY); os.close(fd); print('READABLE', p)\n except OSError: print('denied', p)\n")
        r = S.run(code); self.assertNotIn("READABLE", r["stdout"])

    def test_process_cap_is_enforced(self):
        code = ("import os, time\nn = 0\nwhile True:\n try:\n  pid = os.fork()\n except OSError: break\n"
                " if pid == 0: time.sleep(30); os._exit(0)\n n += 1\nprint('FORKED', n)\n")
        r = S.run(code, timeout=8, extra_procs=24)
        n = int(r["stdout"].split()[-1]); self.assertLessEqual(n, 24)          # bounded by RLIMIT_NPROC, not by the timeout

    def test_timeout_kills(self):
        t = time.monotonic(); r = S.run("while True: pass", timeout=3)
        self.assertEqual(r["status"], "timeout"); self.assertLess(time.monotonic() - t, 8)

    def test_fork_bomb_contained(self):
        before = S._uid_procs(S.SANDBOX_UID)
        r = S.run("import os\nwhile True:\n try: os.fork()\n except OSError: pass", timeout=4)
        self.assertIn(r["status"], ("timeout", "error"))
        end = time.monotonic() + 5                                  # the PID namespace is torn down asynchronously by the kernel
        while S._uid_procs(S.SANDBOX_UID) > before and time.monotonic() < end: time.sleep(0.1)
        self.assertLessEqual(S._uid_procs(S.SANDBOX_UID), before)

    def test_memory_cap(self):
        r = S.run("x = bytearray(3 * 2**30)\nprint('ALLOCATED')", mem_mb=512)
        self.assertNotIn("ALLOCATED", r["stdout"]); self.assertIn("MemoryError", r["stderr"])

    def test_sleep_child_killed_on_timeout(self):
        r = S.run("import subprocess\nsubprocess.Popen(['sleep','300'])\nwhile True: pass", timeout=2)
        self.assertEqual(r["status"], "timeout"); time.sleep(0.5)
        import subprocess   # -x matches the process name exactly (pgrep -f would also match the shell running pgrep)
        left = subprocess.run(["pgrep", "-a", "-x", "sleep"], capture_output=True, text=True).stdout
        self.assertNotIn("sleep 300", left)


if __name__ == "__main__":
    unittest.main()
