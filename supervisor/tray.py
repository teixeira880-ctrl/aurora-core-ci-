"""Aurora notification-area icon (next to the Windows clock). Talks only to the local supervisor (127.0.0.1) with a per-machine token kept in Credential Manager.
`Client` is platform independent (tested on Linux); the Win32 shell icon (ctypes) only runs on Windows and is NOT validated outside Windows."""
import json, os, sys, threading, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(os.environ.get("AUA_ROOT") or Path(__file__).resolve().parent.parent)
PORT = int(os.environ.get("AUA_SV_PORT", "8090"))
STATE_PT = {"ONLINE": "ativo", "OFFLINE": "desligado", "STARTING": "a arrancar", "STOPPING": "a parar", "RESTARTING": "a reiniciar", "DEGRADED": "degradado", "ERROR": "erro", "MAINTENANCE": "manutenção"}


class Client:
    def __init__(self, port=PORT, token=None): self.base = "http://127.0.0.1:%d" % port; self._tok = token

    def token(self):
        if self._tok: return self._tok
        sys.path.insert(0, str(ROOT)); from supervisor import secrets_store as s; return s.get("local_token") or ""

    def call(self, action, **kw):
        req = urllib.request.Request(self.base + "/local/action", data=json.dumps({"action": action, **kw}).encode(), headers={"Content-Type": "application/json", "X-Aurora-Local": self.token()})
        try:
            with urllib.request.urlopen(req, timeout=300) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try: d = json.loads(e.read()).get("detail", "")
            except Exception: d = ""
            return {"error": d or "HTTP %d" % e.code}
        except Exception as e: return {"error": "supervisor indisponível"}

    def status(self): return self.call("status")

    @staticmethod
    def summary(st):
        if "error" in st: return "Aurora: supervisor indisponível"
        c = {x["id"]: x["state"] for x in st["components"]}; up = all(c.get(k) == "ONLINE" for k in ("core", "gateway", "worker"))
        base = "Aurora ativa" if up else ("Aurora desligada" if all(c.get(k) == "OFFLINE" for k in ("core", "gateway", "worker")) else "Aurora parcial/degradada")
        return base + (" · acesso externo ligado" if c.get("tunnel") == "ONLINE" else "")


def menu_spec(st):
    """(label, action | None, needs_confirm). Pure data: easy to test."""
    c = {x["id"]: x["state"] for x in st.get("components", [])} if "error" not in st else {}
    on = c.get("tunnel") == "ONLINE"
    return [("Abrir dashboard", "open", False), ("-", None, False),
            ("Iniciar Aurora", "aurora.start", False), ("Desligar Aurora", "aurora.stop", True), ("Reiniciar Aurora", "aurora.restart", True), ("-", None, False),
            ("Desativar acesso externo" if on else "Ativar acesso externo", "tunnel.stop" if on else "mode.server", on), ("Consultar estado dos serviços", "status", False), ("-", None, False),
            ("Encerrar completamente a infraestrutura", "supervisor.shutdown", True)]


def run_windows():
    import ctypes
    from ctypes import wintypes
    u, k, s = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("shell32", use_last_error=True)
    H, V, P = wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER                    # 64-bit Windows: every handle needs an explicit type, otherwise ctypes truncates it to 32 bits
    def sig(f, res, *args): f.restype = res; f.argtypes = list(args)
    sig(u.DefWindowProcW, ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    sig(k.CreateMutexW, H, V, wintypes.BOOL, wintypes.LPCWSTR); sig(k.GetModuleHandleW, H, wintypes.LPCWSTR)
    sig(u.LoadImageW, H, H, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
    sig(u.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, H, H, V)
    sig(u.CreatePopupMenu, H); sig(u.AppendMenuW, wintypes.BOOL, H, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR); sig(u.DestroyMenu, wintypes.BOOL, H)
    sig(u.TrackPopupMenu, wintypes.BOOL, H, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, V); sig(u.SetForegroundWindow, wintypes.BOOL, wintypes.HWND)
    sig(u.GetCursorPos, wintypes.BOOL, P(wintypes.POINT)); sig(u.SetTimer, ctypes.c_size_t, wintypes.HWND, ctypes.c_size_t, wintypes.UINT, V)
    sig(u.GetMessageW, ctypes.c_int, P(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT); sig(u.TranslateMessage, wintypes.BOOL, P(wintypes.MSG)); sig(u.DispatchMessageW, ctypes.c_ssize_t, P(wintypes.MSG))
    sig(u.MessageBoxW, ctypes.c_int, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT); sig(u.PostQuitMessage, None, ctypes.c_int)
    mutex = k.CreateMutexW(None, False, "Local\\AuroraTray")
    if ctypes.get_last_error() == 183: print("tray: já existe uma instância; a sair", flush=True); return
    WM_USER, WM_TRAY, WM_TIMER, WM_COMMAND, WM_DESTROY = 0x400, 0x401, 0x113, 0x111, 0x2
    cli = Client(); state = {"st": cli.status(), "menu": []}; icon = str(ROOT / "dashboard" / "aurora.ico")

    class NID(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HANDLE),
                    ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                    ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD)]
    hicon = u.LoadImageW(None, icon, 1, 16, 16, 0x10)                               # IMAGE_ICON, LR_LOADFROMFILE
    nid = NID(); nid.cbSize = ctypes.sizeof(NID); nid.uID = 1; nid.uFlags = 0x7; nid.uCallbackMessage = WM_TRAY; nid.hIcon = hicon
    def tip(): nid.szTip = Client.summary(state["st"])[:127]
    def toast(t, msg): nid.uFlags |= 0x10; nid.szInfoTitle = t[:63]; nid.szInfo = msg[:255]; nid.dwInfoFlags = 1; s.Shell_NotifyIconW(1, ctypes.byref(nid)); nid.uFlags &= ~0x10

    def act(action, confirm):
        if action == "open": os.startfile("http://127.0.0.1:%d" % PORT); return
        if action == "status": r = cli.status(); toast("Aurora", "\n".join("%s: %s" % (x["label"], STATE_PT.get(x["state"], x["state"])) for x in r["components"]) if "error" not in r else r["error"]); return
        if confirm and u.MessageBoxW(None, "Confirma esta ação?", "Aurora", 0x34) != 6: return                 # MB_YESNO | MB_ICONWARNING
        def go():
            r = cli.call(action, confirm=True); toast("Aurora", r.get("error") or "Concluído.")
            if action == "supervisor.shutdown" and "error" not in r: u.PostQuitMessage(0)
        threading.Thread(target=go, daemon=True).start()

    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    def proc(hwnd, msg, wp, lp):
        if msg == WM_TIMER:
            state["st"] = cli.status(); tip(); s.Shell_NotifyIconW(1, ctypes.byref(nid))
        elif msg == WM_TRAY and lp in (0x205, 0x202):                                # right / left button up
            state["menu"] = menu_spec(state["st"]); m = u.CreatePopupMenu(); u.AppendMenuW(m, 0x1, 0, Client.summary(state["st"])); u.AppendMenuW(m, 0x800, 0, None)
            for i, (lab, a, _) in enumerate(state["menu"]): u.AppendMenuW(m, 0x800, 0, None) if lab == "-" else u.AppendMenuW(m, 0, 100 + i, lab)
            pt = wintypes.POINT(); u.GetCursorPos(ctypes.byref(pt)); u.SetForegroundWindow(hwnd); cmd = u.TrackPopupMenu(m, 0x100, pt.x, pt.y, 0, hwnd, None); u.DestroyMenu(m)
            if cmd >= 100: lab, a, cf = state["menu"][cmd - 100]; act(a, cf)
        elif msg == WM_DESTROY: s.Shell_NotifyIconW(2, ctypes.byref(nid)); u.PostQuitMessage(0)
        return u.DefWindowProcW(hwnd, msg, wp, lp)
    cb = WNDPROC(proc)
    class WC(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]
    sig(u.RegisterClassW, wintypes.WORD, P(WC)); sig(s.Shell_NotifyIconW, wintypes.BOOL, wintypes.DWORD, P(NID))
    wc = WC(); wc.lpfnWndProc = cb; wc.hInstance = k.GetModuleHandleW(None); wc.lpszClassName = "AuroraTrayWnd"; u.RegisterClassW(ctypes.byref(wc))
    hwnd = u.CreateWindowExW(0, "AuroraTrayWnd", "Aurora", 0, 0, 0, 0, 0, None, None, wc.hInstance, None); nid.hWnd = hwnd; tip()
    if not hwnd: raise OSError("CreateWindowExW falhou (erro %d)" % ctypes.get_last_error())
    if not s.Shell_NotifyIconW(0, ctypes.byref(nid)): raise OSError("Shell_NotifyIconW(NIM_ADD) falhou (erro %d)" % ctypes.get_last_error())
    print("tray: ícone criado (pid %d)" % os.getpid(), flush=True); u.SetTimer(hwnd, 1, 5000, None)
    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0: u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
    s.Shell_NotifyIconW(2, ctypes.byref(nid))


if __name__ == "__main__":
    if os.name != "nt": print("o ícone da bandeja só existe no Windows"); sys.exit(1)
    (ROOT / "aurora_unified" / "logs").mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(ROOT / "aurora_unified" / "logs" / "tray.out", "a", buffering=1, encoding="utf-8")      # always log: a silent crash is what hid the first failure
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "tray: início", flush=True)
    try: run_windows()
    except BaseException:
        import traceback; traceback.print_exc(); sys.exit(1)
