import unittest
from factos import numeros, resposta_certa, resposta_fiel, equivalentes

E = {"definicao": "Os vãos de porta devem ter largura útil não inferior a 0,77 m.", "fonte": "DL 163/2006, secção 4.9.1",
     "exemplos": ["Porta: largura ≥ 0,77 m"], "limitacoes": "ombreiras > 0,6 m: 1,2 m"}


class T(unittest.TestCase):
    def test_numeros(self): self.assertEqual(numeros("0,77 m e 1.2 m; 18 cm"), {0.77, 1.2, 18.0})
    def test_equivalentes(self): self.assertIn(77.0, equivalentes("0,77", "m")); self.assertIn(770.0, equivalentes("0,77", "m"))
    def test_certa(self):
        self.assertTrue(resposta_certa("A largura mínima é 77 cm.", "0,77", "m"))
        self.assertTrue(resposta_certa("Deve ter pelo menos 0.77 m", "0,77", "m"))
        self.assertFalse(resposta_certa("A largura é 0,90 m", "0,77", "m"))
        self.assertFalse(resposta_certa("", "0,77", "m"))
    def test_fiel(self):
        self.assertTrue(resposta_fiel("Mínimo 0,77 m (DL 163/2006, secção 4.9.1).", E))
        self.assertFalse(resposta_fiel("Mínimo 0,90 m.", E))           # número inventado e sem o valor da definição
        self.assertFalse(resposta_fiel("Mínimo 0,77 m, ou 0,85 m em hospitais.", E))   # acrescenta número que não está na ficha


if __name__ == "__main__": unittest.main()
