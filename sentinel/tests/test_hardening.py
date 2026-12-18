from sentinel.config import Config
from sentinel.repair import Repairer
from sentinel.web import PAINEL
from sentinel.memory import Memory

def test_manual_merge_only(tmp_path):
    cfg = Config(data_dir=tmp_path)
    assert all(not repo.auto_merge for repo in cfg.repos().values())

def test_repair_container_network_and_privileges(tmp_path):
    cfg = Config(data_dir=tmp_path)
    repair = Repairer(cfg, Memory(tmp_path / "test.sqlite"), None, None, None)
    for key, repo in cfg.repos().items():
        cmd = repair.test_command(key, repo)
        assert "--network none" in cmd
        assert "--cap-drop ALL" in cmd
        assert "--security-opt no-new-privileges" in cmd
        assert "pip install" not in cmd

def test_dashboard_escapes_untrusted_fields():
    assert "localStorage" not in PAINEL
    for field in ("i.summary", "i.family", "f.summary", "f.family"):
        assert "${esc(" + field + ")}" in PAINEL
    assert "${esc(e.diario.map(" in PAINEL


def test_strict_final_numeric_answer():
    from sentinel.dev_aurora import resposta_final_correta as check
    assert check("FINAL: 12,50", 12.5)
    assert not check("12.5 is wrong; final answer 90", 12.5)
    assert not check("FINAL: 12.5 or 90", 12.5)
    assert not check("FINAL: -12.5", 12.5)
    assert not check("FINAL: 12.55", 12.5)


def test_traceback_cannot_escape_repository(tmp_path):
    from sentinel.repair import files_from_traceback
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "outside.py").write_text("private")
    assert files_from_traceback('File "../outside.py", line 1', root) == []

def test_repair_serializes_same_repository(tmp_path):
    import asyncio
    cfg = Config(data_dir=tmp_path)
    repair = Repairer(cfg, Memory(tmp_path / "test.sqlite"), None, None, None)
    active = 0
    peak = 0
    async def fake(*args):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0)
        active -= 1
        return "pr", "ok"
    repair._attempt_locked = fake
    async def run():
        await asyncio.gather(repair.attempt(1, None, "cp-pt"), repair.attempt(2, None, "cp-pt"))
    asyncio.run(run())
    assert peak == 1
