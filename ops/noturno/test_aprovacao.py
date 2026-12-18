"""Decisão 7 do CEO (Genesis fase II): o ciclo noturno não troca o modelo de produção sem aprovação humana.
Corre decisao.sh, promover.sh e o início do ciclo com um `ollama` falso (regista os comandos; `show` devolve uma impressão
por nome; OLLAMA_FALHA=<subcomando> faz esse subcomando falhar). Nenhum modelo é tocado.
Inclui os achados D2-D4 da revisão independente da fase II (falha aberta, promoção sem leitura, aprovação não ligada).
Correr: cd ops/noturno && python3 -m unittest test_aprovacao"""
import hashlib, os, pathlib, shutil, subprocess, tempfile, unittest

AQUI = pathlib.Path(__file__).resolve().parent
FAKE = r'''#!/bin/sh
echo "$*" >> "%(log)s"
[ -n "$OLLAMA_FALHA" ] && [ "$1" = "$OLLAMA_FALHA" ] && exit 1
if [ "$1" = show ]; then
  m="$2"; [ "$m" = aurora-4b ] && m=$(cat "%(cur)s" 2>/dev/null)
  [ -n "$m" ] && echo "FROM /m/blobs/sha256-$(printf %%s "$m" | sha256sum | cut -c1-64)"; exit 0
fi
[ "$1" = cp ] && [ "$3" = aurora-4b ] && echo "$2" > "%(cur)s"
exit 0
'''


def imp(name): return hashlib.sha256(name.encode()).hexdigest()[:12]


class Aprovacao(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()); self.bin = self.tmp / "bin"; self.bin.mkdir()
        self.log = self.tmp / "ollama.log"; self.cur = self.tmp / "cur"; self.O = self.tmp / "noturno"; self.O.mkdir(); self.A = self.tmp / "aprov"
        (self.bin / "ollama").write_text(FAKE % {"log": self.log, "cur": self.cur}); (self.bin / "ollama").chmod(0o755)
        self.env = {**os.environ, "PATH": "%s:%s" % (self.bin, os.environ["PATH"]), "NOTURNO_DIR": str(self.O), "NOTURNO_APROV_DIR": str(self.A)}
        self.env.pop("OLLAMA_FALHA", None)
        (self.O / "relatorio_20261211.txt").write_text("Noite 20261211\n")

    def ollama_log(self): return self.log.read_text() if self.log.exists() else ""

    def decide(self, decisao):
        (self.O / "decisao_20261211.txt").write_text(decisao)
        sh = 'recarregar(){ echo recarregar >> %s; }; . %s/decisao.sh; decisao_final 20261211 %s' % (self.log, AQUI, self.O)
        subprocess.run(["bash", "-c", sh], env=self.env, check=True, capture_output=True)
        return (self.O / "decisao_20261211.txt").read_text().strip(), self.ollama_log()

    def promover(self, *args, **env):
        return subprocess.run([str(AQUI / "promover.sh"), *args], env={**self.env, **env}, capture_output=True, text=True)

    def test_passing_candidate_is_reverted_and_pending_with_its_fingerprint(self):
        d, log = self.decide("FICA")
        self.assertEqual(d, "PENDENTE_APROVACAO")
        self.assertIn("cp aurora-4b-antes-n20261211 aurora-4b", log)
        rel = (self.O / "relatorio_20261211.txt").read_text()
        self.assertIn("PENDENTE_APROVACAO", rel); self.assertIn("impressão " + imp("aurora-4b-n20261211"), rel)

    def test_failing_candidate_is_reverted(self):
        d, log = self.decide("VOLTA")
        self.assertEqual(d, "VOLTA"); self.assertIn("cp aurora-4b-antes-n20261211 aurora-4b", log)

    def test_missing_decision_is_reverted(self):
        (self.O / "decisao_20261211.txt").unlink(missing_ok=True)
        sh = '. %s/decisao.sh; decisao_final 20261211 %s' % (AQUI, self.O)
        subprocess.run(["bash", "-c", sh], env=self.env, check=True, capture_output=True)
        self.assertIn("cp aurora-4b-antes-n20261211 aurora-4b", self.ollama_log())
        self.assertEqual((self.O / "decisao_20261211.txt").read_text().strip(), "ERRO_SEM_DECISAO")

    def test_a_preexisting_approval_file_does_not_keep_the_candidate(self):   # D4
        self.A.mkdir(); (self.A / "aprovar_20261211").write_text("pessoa")
        d, log = self.decide("FICA")
        self.assertEqual(d, "PENDENTE_APROVACAO"); self.assertIn("cp aurora-4b-antes-n20261211 aurora-4b", log)

    def test_promover_needs_a_pending_night_and_the_fingerprint_from_the_report(self):   # D3
        (self.O / "decisao_20261211.txt").write_text("VOLTA")
        self.assertNotEqual(self.promover("20261211", imp("aurora-4b-n20261211")).returncode, 0)
        self.decide("FICA"); self.log.unlink()
        for args in (("20261211",), ("20261211", "000000000000")):
            r = self.promover(*args); self.assertNotEqual(r.returncode, 0, args)
        self.assertNotIn("cp aurora-4b-n20261211 aurora-4b", self.ollama_log())
        r = self.promover("20261211", imp("aurora-4b-n20261211"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = self.ollama_log()
        self.assertLess(log.index("cp aurora-4b aurora-4b-antes-promocao-20261211"), log.index("cp aurora-4b-n20261211 aurora-4b"))
        self.assertIn("aurora-4b-n20261211", (self.A / "aprovacoes.log").read_text())
        self.assertEqual((self.O / "decisao_20261211.txt").read_text().strip(), "FICA")

    def test_promover_failures_do_not_record_approval(self):   # D3
        self.decide("FICA")
        for falha in ("rm", "cp"):
            r = self.promover("20261211", imp("aurora-4b-n20261211"), OLLAMA_FALHA=falha)
            self.assertNotEqual(r.returncode, 0, falha)
            self.assertFalse((self.A / "aprovacoes.log").exists(), falha)
            self.assertEqual((self.O / "decisao_20261211.txt").read_text().strip(), "PENDENTE_APROVACAO")

    def test_cycle_stops_before_any_swap_without_decisao_sh(self):   # D2
        d = self.tmp / "src"; d.mkdir(); shutil.copy(AQUI / "ciclo_noturno.sh", d)
        s = (d / "ciclo_noturno.sh").read_text().replace("O=/root/noturno; W=/scratch/noturno; S=/root/noturno_src",
                                                         "O=%s; W=%s; S=%s" % (self.O, self.tmp / "w", d))
        s = s.replace("exec > $O/log_$DATA.txt 2>&1", "")
        (d / "ciclo_noturno.sh").write_text(s)
        r = subprocess.run(["bash", str(d / "ciclo_noturno.sh")], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0); self.assertIn("decisao.sh em falta", r.stdout + r.stderr)
        self.assertEqual(self.ollama_log(), "")

    def test_trocar_r3_never_keeps_the_candidate(self):   # R19
        s = (AQUI.parent / "regressao" / "trocar_r3.sh").read_text()
        self.assertIn("decisao_final", s); self.assertIn("decisao.sh", s)
        self.assertNotIn("a aurora-4b-r3 fica em produção", s)
        self.assertLess(s.index('cp aurora-4b "aurora-4b-antes-n$DATA"'), s.index("ollama cp aurora-4b-r3 aurora-4b"))
        self.assertIn("reverter_noturno", s)

    def test_cycle_reverts_on_exit_after_the_swap(self):   # D2: the exit routine, not only the final decision
        s = (AQUI / "ciclo_noturno.sh").read_text()
        self.assertLess(s.index('decisao.sh"'), s.index("TROCADO=1"))
        self.assertIn('[ -n "$TROCADO" ] && [ -z "$DECIDIDO" ] && reverter_noturno "$DATA"', s)
        self.assertIn("trap 'exit 143' TERM", s)
        self.assertNotIn("aprovar_", (AQUI / "decisao.sh").read_text())


if __name__ == "__main__": unittest.main()
