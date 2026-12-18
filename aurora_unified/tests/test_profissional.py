import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profissional


class Profissional(unittest.TestCase):
    def test_pt_recebe_regra_pt_pt(self):
        b = profissional.enriquecer({"messages": [{"role": "user", "content": "Como se calcula a margem bruta de uma empresa?"}]})
        self.assertEqual(b["messages"][0]["role"], "system"); self.assertIn("português de Portugal", b["messages"][0]["content"])

    def test_ingles_sem_regra_pt(self):
        b = profissional.enriquecer({"messages": [{"role": "user", "content": "What is the gross margin of the company?"}]})
        self.assertNotIn("português de Portugal", b["messages"][0]["content"])

    def test_sistema_do_cliente_fica_primeiro(self):
        b = profissional.enriquecer({"messages": [{"role": "system", "content": "SISTEMA DO CLIENTE"}, {"role": "user", "content": "Olá"}]})
        self.assertEqual(len(b["messages"]), 2); self.assertTrue(b["messages"][0]["content"].startswith("SISTEMA DO CLIENTE"))

    def test_sem_texto_nao_muda(self):
        b = {"messages": [{"role": "assistant", "content": "x"}]}
        self.assertIs(profissional.enriquecer(b), b)

    def test_nunca_levanta(self):
        self.assertEqual(profissional.enriquecer({"messages": "lixo"}), {"messages": "lixo"})


if __name__ == "__main__": unittest.main()
