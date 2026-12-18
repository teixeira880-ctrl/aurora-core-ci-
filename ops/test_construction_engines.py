"""Construction engines: dimension parser, memory recall and their wiring in /v1/aurora/run.

Unit tests need no services. The end-to-end class starts Core, Gateway and worker in loopback with
temporary state, plus a SIMULATED Ollama on 127.0.0.1:11434 (skipped if that port is taken).
The simulated model never computes: it either repeats the recalled note or invents a reference,
which is exactly what the validation must catch. No real inference is involved.

Run: .venv/bin/python -B -m unittest ops/test_construction_engines.py -v
"""
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aurora_unified"))
import concrete_parse  # noqa: E402

RJUE_NOTE = ("AC-KU-0004 [AURORA CONSTRUCTION | Legislação | Licenciamento urbanístico | Portugal] "
             "Regime Jurídico da Urbanização e Edificação (RJUE): Decreto-Lei n.º 555/99, de 16 de dezembro, "
             "na redação atual (reforma Simplex pelo Decreto-Lei n.º 10/2024, de 8 de janeiro). "
             "Fonte: Ordem dos Engenheiros, lista de diplomas, consulta 2026-12-03. Estado: VALIDADO.")
DOOR_NOTE = ("AC-KU-0001 [AURORA CONSTRUCTION | Legislação | Acessibilidade | Portugal] Vãos de porta do percurso "
             "acessível: largura útil não inferior a 0,77 m (Decreto-Lei n.º 163/2006, de 8 de agosto, Anexo, secção 4.9.1).")


def volume(text):
    p = concrete_parse.parse(text)
    if p is None:
        return None
    base = Decimal(p["area_m2"]) * Decimal(p["thickness_cm"]) / 100
    return concrete_parse.fmt(base * (1 + Decimal(p["extra_percent"]) / 100))


class ParserTests(unittest.TestCase):
    """Acceptance cases T1-T8 of especificacao_motor_concrete_volume_v2 (parser part)."""

    def test_t1_footing_three_dimensions(self):
        self.assertEqual(volume("Calcula o volume de betão de uma sapata isolada de 1,80 m x 1,80 m x 0,50 m."), "1.62")

    def test_t2_count_and_trailing_unit(self):
        self.assertEqual(volume("Volume de betão para 4 sapatas de 1,20 x 1,20 x 0,40 m"), "2.304")

    def test_t3_area_thickness_is_left_to_existing_path(self):
        self.assertIsNone(concrete_parse.parse("Laje de 120 m2 com 20 cm de espessura, 5% de desperdício. Volume de betão?"))

    def test_t4_section_in_cm_and_length_in_m(self):
        self.assertEqual(volume("Volume de betão de uma viga 30 x 50 cm com 6 m"), "0.9")

    def test_t5_missing_third_dimension(self):
        self.assertIsNone(concrete_parse.parse("Volume de betão de uma sapata de 1,80 x 1,80 m"))
        self.assertTrue(concrete_parse.missing_dimension("Volume de betão de uma sapata de 1,80 x 1,80 m"))

    def test_t6_regression_area_and_thickness(self):
        self.assertIsNone(concrete_parse.parse("Laje com área de 3,24 m2 e espessura de 50 cm. Volume de betão?"))
        self.assertFalse(concrete_parse.missing_dimension("Laje com área de 3,24 m2 e espessura de 50 cm. Volume de betão?"))

    def test_t7_millimetres(self):
        self.assertEqual(volume("Volume de betão de um pilar 300 x 400 mm com 3 m"), "0.36")

    def test_t8_no_dimensions(self):
        self.assertIsNone(concrete_parse.parse("Qual o volume de betão de uma sapata grande?"))

    def test_waste_percentage(self):
        self.assertEqual(volume("Volume de betão de 2 sapatas 1 x 1 x 0,5 m com 10% de desperdício"), "1.1")

    def test_unitless_triple_is_rejected(self):
        self.assertIsNone(concrete_parse.parse("Volume de betão de 1,8 x 1,8 x 0,5"))

    def test_ambiguous_two_triples(self):
        self.assertIsNone(concrete_parse.parse("Volume de betão: 1 x 1 x 1 m e 2 x 2 x 2 m"))

    def test_written_values_are_kept(self):
        p = concrete_parse.parse("sapata de 1,80 m x 1,80 m x 0,50 m, volume de betão")
        self.assertEqual([d["written"] for d in p["dimensions"]], ["1,80", "1,80", "0,50"])


class RecallTests(unittest.TestCase):
    def setUp(self):
        import worker
        self.recall = worker.recall
        self.docs = {"ac-ku-0004": RJUE_NOTE, "ac-ku-0001": DOOR_NOTE}

    def test_natural_question_recalls_rjue(self):
        r = self.recall(self.docs, "Que diploma estabelece o regime jurídico da urbanização e edificação em Portugal?")
        self.assertEqual(r["notes"][0]["name"], "ac-ku-0004")

    def test_door_question_recalls_door_note_first(self):
        r = self.recall(self.docs, "Qual a largura útil mínima de uma porta em percurso acessível?")
        self.assertEqual(r["notes"][0]["name"], "ac-ku-0001")

    def test_unrelated_question_abstains(self):
        r = self.recall(self.docs, "Calcula a flecha de uma viga de madeira")
        self.assertEqual(r["status"], "abstained")

    def test_plural_folding_and_numbers_ignored(self):
        import worker
        self.assertEqual(worker._terms("Tensões máximas nas paredes de 120 kN"), worker._terms("tensão máxima na parede"))

    def test_footing_question_prefers_footing_note(self):
        docs = {"vigas": "Viga simplesmente apoiada: reações, momento fletor máximo e flecha; carga uniforme; não inclui peso próprio.",
                "sapata": "Tensões no solo sob sapata com momento (carga excêntrica, tensão máxima e mínima)."}
        r = self.recall(docs, "Sapata de 2,4 m com carga axial de 900 kN e momento de 120 kN·m. Sem peso próprio, quais as tensões máxima e mínima no terreno?")
        self.assertEqual(r["notes"][0]["name"], "sapata")


class PromptRulesTests(unittest.TestCase):
    def test_memory_rules_do_not_force_refusal(self):
        import orchestrator
        self.assertIn("ignora-as", orchestrator.MEMORY_RULES)
        self.assertNotIn("se as notas não responderem, di-lo", orchestrator.MEMORY_RULES)

    def test_concise_rule_ends_with_final_answer(self):
        import orchestrator
        self.assertIn("Resposta final:", orchestrator.CONCISE)

    def test_concise_rule_sets_portuguese_jurisdiction(self):
        import orchestrator
        self.assertIn("Eurocódigos (NP EN)", orchestrator.CONCISE)

    def test_concise_rule_forbids_invented_data(self):
        import orchestrator
        self.assertIn("não inventes valores", orchestrator.CONCISE); self.assertIn("Pressupostos (a confirmar)", orchestrator.CONCISE)


class MemoryCapacityTests(unittest.TestCase):
    def setUp(self):
        import worker
        self.w = worker; self.tmp = tempfile.TemporaryDirectory(); self.saved = (worker.DATA, worker.MEM_MAX_NOTES, worker.MEM_MAX_BYTES)
        worker.DATA = Path(self.tmp.name)

    def tearDown(self):
        self.w.DATA, self.w.MEM_MAX_NOTES, self.w.MEM_MAX_BYTES = self.saved; self.tmp.cleanup()

    def put(self, name, text="nota"):
        return self.w.op_memory({"owner": "0123456789ab", "action": "put", "name": name, "text": text})

    def test_default_capacity_holds_a_knowledge_base_beyond_32_notes(self):
        self.assertGreaterEqual(self.w.MEM_MAX_NOTES, 64)
        for i in range(40): self.put("ac-ku-%04d" % i)
        self.assertEqual(len(self.w.op_memory({"owner": "0123456789ab", "action": "list"})["notes"]), 40)

    def test_note_limit_and_overwrite(self):
        self.w.MEM_MAX_NOTES = 2
        self.put("a"); self.put("b"); self.put("a", "nova versão")   # substituir não conta como nova nota
        with self.assertRaisesRegex(ValueError, "memory is full"): self.put("c")

    def test_byte_limit(self):
        self.w.MEM_MAX_BYTES = 100
        self.put("a", "x" * 60)
        with self.assertRaisesRegex(ValueError, "bytes"): self.put("b", "y" * 60)


class CpEnginesTests(unittest.TestCase):
    """Motores integrados do ConstruPilot (cp_engines): valores de referência calculados à mão."""
    def setUp(self):
        import cp_engines
        self.run = cp_engines.run

    def test_catalog_matches_engines(self):
        import cp_engines, cp_engines_catalog
        self.assertEqual(set(cp_engines.ENGINES), cp_engines_catalog.NAMES)

    def test_ec2_rebar_area(self):   # AC-DIAG-03 P05: C25/30, A500, b=0,30, d=0,55, M=200 kN·m → As ≈ 9,0 cm²
        r = self.run("armadura_flexao_ec2", {"m_ed_knm": 200, "b_m": 0.3, "d_m": 0.55, "betao": "C25/30", "aco": "A500"})
        self.assertAlmostEqual(r["flexure"]["as_cm2"], 9.0, delta=0.06)

    def test_a500_fyd(self):         # AC-DIAG-04 P06: o modelo respondeu 313 MPa (f_yk=360 inventado)
        self.assertAlmostEqual(self.run("materiais", {"aco": "A500"})["fyd_MPa"], 434.78, places=2)

    def test_beam_statics(self):
        r = self.run("viga_simplesmente_apoiada", {"span_m": 8, "point_loads": [[40, 2]]})
        self.assertEqual((r["R_A_kN"], r["R_B_kN"], r["M_max_kNm"]), (30.0, 10.0, 60.0))
        r = self.run("viga_simplesmente_apoiada", {"span_m": 5, "udl_kn_m": 10, "e_gpa": 210, "i_cm4": 8356})
        self.assertAlmostEqual(r["flecha_max_mm"], 4.638, places=2)

    def test_walls_and_rebar_weight(self):   # AC-DIAG-04 P20 (modelo: 34,11 m²) e P19
        r = self.run("paredes_compartimento", {"comprimento_m": 5, "largura_m": 4, "pe_direito_m": 2.7, "vaos": [[0.9, 2.1, 1], [1.5, 1.2, 1]]})
        self.assertAlmostEqual(r["area_liquida_paredes_m2"], 44.91, places=2)
        self.assertAlmostEqual(self.run("peso_varoes", {"quantidade": 50, "diametro_mm": 12, "comprimento_m": 6})["peso_total_kg"], 266.34, places=2)

    def test_walls_accept_named_openings(self):   # AC-DIAG-05 P10 (motor não usado na 1.ª medição)
        r = self.run("paredes_compartimento", {"comprimento_m": 4, "largura_m": 3.5, "pe_direito_m": 2.6,
                     "vaos": [{"largura_m": 0.8, "altura_m": 2.0, "quantidade": 1}, {"largura": 1.2, "altura": 1.0, "quantidade": 2}]})
        self.assertAlmostEqual(r["area_liquida_paredes_m2"], 35.0, places=6)

    def test_summary_reaches_nested_results(self):   # AC-DIAG-05 P08: M_c,Rd ficou fora do resumo
        import orchestrator as o
        r = self.run("perfil_aco_ec3", {"perfil": "IPE240", "aco": "S275"})
        self.assertTrue(any(x.startswith("mc_rd_knm = 100,9") for x in o._calc_summary("perfil_aco_ec3", r)), o._calc_summary("perfil_aco_ec3", r))
        self.assertTrue(o._grounded_param({"largura_m": 0.8, "quantidade": 2}, "porta de 0,80 m e duas janelas"))

    def test_extra_parameters_are_ignored_and_reported(self):   # AC-DIAG-06: gamma_m0 extra fez recusar o pedido
        r = self.run("tracao_aco", {"area_cm2": 15, "aco": "S355", "classe": 1})
        self.assertEqual(r["N_pl_Rd_kN"], 532.5); self.assertEqual(r["parametros_ignorados"], ["classe"])
        r = self.run("perfil_aco_ec3", {"perfil": "IPE240", "aco": "S275", "gamma_m0": 1.0})
        self.assertAlmostEqual(r["verificacao"]["bending"]["mc_rd_knm"], 100.86, places=1)

    def test_rule_hints_pick_the_engine(self):   # AC-DIAG-06: o modelo não escolheu motor para P10
        import cp_engines_catalog as cat, orchestrator as o
        cases = {"Quarto de 4 m x 3,5 m com pé-direito de 2,60 m. Área líquida de paredes descontando uma porta": "paredes_compartimento",
                 "Peso de 40 varões de 16 mm com 12 m cada": "peso_varoes",
                 "Consola de 2,5 m com carga concentrada de 20 kN": "consola",
                 "Perfil IPE 240 em aço S275. M_pl,Rd?": "perfil_aco_ec3",
                 "Aço A400 com gama_s = 1,15. f_yd?": "materiais",
                 "Viga simplesmente apoiada de 7 m": "viga_simplesmente_apoiada",
                 "Escavação de 15 m x 8 m x 2 m": "escavacao",
                 "Viga IPE 270 (I = 5790 cm4, E = 210 GPa) simplesmente apoiada com 6 m de vão. Flecha máxima?": "viga_simplesmente_apoiada",
                 "Viga C30/37 com aço A500, b = 0,25 m, d = 0,45 m e M_Ed = 150 kN·m. Área de armadura de tração?": "armadura_flexao_ec2"}
        for q, e in cases.items(): self.assertEqual(cat.hint(o.norm(q)), e, q)
        self.assertIsNone(cat.hint(o.norm("Que portaria aprovou o RTSCIE?")))

    def test_openings_are_read_without_the_model(self):   # AC-DIAG-06: o modelo omitiu os vãos
        import orchestrator as o
        self.assertEqual(o.parse_openings("Quarto de 4 m x 3,5 m com pé-direito de 2,60 m. Área líquida de paredes descontando uma porta de "
                                          "0,80 m x 2,00 m e duas janelas de 1,20 m x 1,00 m?"), [[0.8, 2.0, 1], [1.2, 1.0, 2]])
        self.assertEqual(o.parse_openings("3 janelas de 120 x 100 cm"), [[1.2, 1.0, 3]])
        self.assertEqual(o.parse_openings("Sala de 5 m x 4 m sem aberturas"), [])

    def test_classes_are_read_and_never_defaulted(self):   # comparação 2026-12-05: S355 omitido → motor usou S275
        import orchestrator as o
        self.assertEqual(o.parse_classes("Barra tracionada em aço S355 com 15 cm2"), {"aco": "S355"})
        self.assertEqual(o.parse_classes("Viga C30/37 com aço A500 e perfil IPE 240"), {"aco": "A500", "betao": "C30/37", "perfil": "IPE240"})
        self.assertEqual(o.parse_classes("aço S275 ou S355?"), {})          # ambíguo → nada
        with self.assertRaises(TypeError): self.run("tracao_aco", {"area_cm2": 15})   # sem aço: o motor não assume

    def test_steel_tension_and_profile(self):
        self.assertEqual(self.run("tracao_aco", {"area_cm2": 30, "aco": "S275"})["N_pl_Rd_kN"], 825.0)
        r = self.run("perfil_aco_ec3", {"perfil": "IPE 300", "aco": "S275", "m_ed_knm": 100})
        self.assertAlmostEqual(r["verificacao"]["bending"]["mc_rd_knm"], 172.84, places=1)

    def test_grounding_accepts_unit_conversion_and_number_words(self):
        import orchestrator as o
        t = "Sala de 5 m x 4 m com pé-direito de 270 cm e duas portas de 0,90 m"
        self.assertTrue(o._grounded_param(2.7, t)); self.assertTrue(o._grounded_param(2, t)); self.assertTrue(o._grounded_param([0.9, 2], t))
        self.assertFalse(o._grounded_param(25, t)); self.assertFalse(o._grounded_param("A500", t))

    def test_calc_plan(self):
        import orchestrator as o
        self.assertEqual(o.plan("Viga simplesmente apoiada de 6 m com 15 kN/m. Momento máximo?", [], {}), ["calc", "chat"])
        self.assertEqual(o.plan("Que portaria aprovou o RTSCIE?", [], {}), ["chat"])
        self.assertEqual(o.plan("Viga de 6 m com 15 kN/m", [], {"calc": False}), ["chat"])


class SpecialistEngineTests(unittest.TestCase):
    """Motores de nível de projeto; referências = soluções de AC-EXP-01 calculadas à parte (nunca AC-EXP-02, held-out)."""
    def setUp(self):
        import cp_engines
        self.run = cp_engines.run

    def test_punching(self):
        r = self.run("puncoamento_ec2", dict(v_ed_kn=650, d_m=0.21, fck_mpa=30, rho_l=0.8, pilar_a_m=0.4, beta=1.15))
        self.assertAlmostEqual(r["v_Rd_c_MPa"], 0.684, places=3); self.assertAlmostEqual(r["u1_mm"], 4238.9, places=0)
        self.assertAlmostEqual(r["v_Ed_u1_MPa"], 0.840, places=3); self.assertEqual(r["armadura_de_puncoamento"], "necessária")

    def test_slenderness(self):
        r = self.run("esbelteza_ec2", dict(l0_m=6, b_m=0.3, h_m=0.3, n_ed_kn=800, fck_mpa=25))
        self.assertAlmostEqual(r["lambda"], 69.28, places=2); self.assertAlmostEqual(r["lambda_lim"], 14.76, places=2)

    def test_lateral_torsional_buckling(self):
        r = self.run("encurvadura_lateral_ec3", dict(perfil="IPE300", aco="S275", vao_m=6))
        self.assertAlmostEqual(r["Mcr_kNm"], 90.2, places=1); self.assertAlmostEqual(r["M_b_Rd_kNm"], 73.58, places=1)
        self.assertEqual(r["curva"], "a")

    def test_bearing_capacity(self):
        r = self.run("capacidade_carga_ec7", dict(b_m=2, l_m=2, profundidade_m=1, phi_graus=32, gamma_kn_m3=19))
        self.assertAlmostEqual(r["Nq"], 23.18, places=2); self.assertAlmostEqual(r["q_ult_kPa"], 1042.3, places=0)

    def test_seismic_lateral_forces(self):
        r = self.run("forcas_laterais_ec8", dict(f_b_kn=900, cotas_m=[3, 6, 9], massas_t=[300, 300, 300], altura_total_m=24, ct=0.075))
        self.assertEqual(r["forcas_kN"], [150.0, 300.0, 450.0]); self.assertAlmostEqual(r["T1_s"], 0.813, places=3)

    def test_acoustics_timber_thermal_hydraulics_fire(self):
        self.assertAlmostEqual(self.run("sabine", dict(comprimento_m=10, largura_m=8, altura_m=3, alpha_piso=0.05, alpha_teto=0.3, alpha_paredes=0.1))["T_s"], 0.996, places=3)
        self.assertAlmostEqual(self.run("madeira_flexao_ec5", dict(b_m=0.1, h_m=0.22, k_mod=0.8))["M_Rd_kNm"], 11.91, places=2)
        self.assertAlmostEqual(self.run("perdas_termicas", dict(u_w_m2k=0.4, area_m2=85, delta_t_k=13, psi_w_mk=0.55, comprimento_ponte_m=42))["Q_total_W"], 742.3, places=1)
        self.assertAlmostEqual(self.run("perda_carga_darcy", dict(caudal_l_s=3, diametro_m=0.032, comprimento_m=40, f=0.025))["queda_pressao_kPa"], 217.4, places=1)
        r = self.run("categoria_risco_ut1", dict(altura_m=32, pisos_abaixo=2))
        self.assertEqual((r["categoria"], r["fator_determinante"]), ("3.ª", "altura"))
        self.assertEqual(self.run("categoria_risco_ut1", dict(altura_m=9, pisos_abaixo=1))["categoria"], "1.ª")

    def test_ramp_with_interpolation(self):   # AC-EXP-01 P12: referência corrigida (interpolação admitida em 2.5.1)
        r = self.run("rampa_acessivel", {"desnivel_m": 0.5})
        self.assertAlmostEqual(r["inclinacao_max_pct"], 7.0, places=6); self.assertAlmostEqual(r["projecao_horizontal_min_m"], 7.143, places=3)
        self.assertEqual(self.run("rampa_acessivel", {"desnivel_m": 0.4})["inclinacao_max_pct"], 8.0)
        self.assertIsNone(self.run("rampa_acessivel", {"desnivel_m": 0.75})["inclinacao_max_pct"])

    def test_model_final_answer_contradicting_engine_is_flagged(self):   # AC-EXP-02 P07 (madeira): motor 3,336; modelo 0,00415
        import orchestrator as o
        res = {"k_h": 1.046, "f_m_d_MPa": 17.37, "M_Rd_kNm": 3.336}
        self.assertTrue(o._contradictions(res, "Resposta final: k_h = 1,3; f_m,d = 21,6 MPa; M_Rd = 0,00415 kNm", "viga 0,08 x 0,12"))
        self.assertEqual(o._contradictions(res, "Resposta final: k_h = 1,046; f_m,d = 17,37 MPa; M_Rd = 3,336 kN·m", "viga"), [])

    def test_parameter_synonyms(self):   # medição AC-EXP-02: motor recusou por nomes diferentes
        r = self.run("puncoamento_ec2", dict(v_ed_kn=650, d_m=0.21, fck_mpa=30, rho=0.8, pilar_a_m=0.4, beta=1.15))
        self.assertAlmostEqual(r["v_Rd_c_MPa"], 0.684, places=3)
        r = self.run("encurvadura_lateral_ec3", dict(perfil="IPE300", aco="S275", l_m=6))
        self.assertAlmostEqual(r["Mcr_kNm"], 90.2, places=1)
        r = self.run("capacidade_carga_ec7", dict(b_m=2, l_m=2, d_m=1, phi=32, gamma=19))   # d_m → profundidade
        self.assertAlmostEqual(r["q_ult_kPa"], 1042.3, places=0)

    def test_hints_do_not_capture_concrete_beams_as_timber(self):
        import cp_engines_catalog as cat, orchestrator as o
        self.assertNotEqual(cat.hint(o.norm("Viga C30/37 com aço A500, b = 0,25 m, d = 0,45 m e M_Ed = 150 kN·m. Área de armadura?")), "madeira_flexao_ec5")
        self.assertEqual(o.plan("Sapata de 2 m fundada a 1 m em areia: capacidade de carga pelo Anexo D da NP EN 1997-1?", [], {}), ["calc", "chat"])


class Cycle2EngineTests(unittest.TestCase):
    """Motores do ciclo 2; referências = soluções de AC-EXP-03 (nunca AC-EXP-04, held-out)."""
    def setUp(self):
        import cp_engines
        self.run = cp_engines.run

    def test_combinations_shear_bolts(self):
        r = self.run("combinacoes_ec0", dict(g=5, q=2, categoria="A"))
        self.assertEqual((r["ELU_fundamental"], r["ELS_frequente"], r["ELS_quase_permanente"]), (9.75, 6.0, 5.6))
        r = self.run("esforco_transverso_ec2", dict(bw_m=0.3, d_m=0.5, fck_mpa=25, as_cm2=12.57))
        self.assertAlmostEqual(r["V_Rd_c_kN"], 81.0, places=1); self.assertAlmostEqual(r["V_Rd_c_min_kN"], 54.75, places=2)
        r = self.run("esforco_transverso_ec2", dict(bw_m=0.3, d_m=0.5, fck_mpa=25, v_ed_kn=300))
        self.assertAlmostEqual(r["Asw_s_cm2_m"], 6.133, places=3); self.assertAlmostEqual(r["V_Rd_max_kN"], 418.97, places=1)
        self.assertAlmostEqual(self.run("ligacao_aparafusada_ec3", dict(diametro_mm=16, classe="8.8", n_parafusos=4))["Fv_Rd_ligacao_kN"], 241.15, places=2)
        self.assertEqual(self.run("ligacao_aparafusada_ec3", dict(diametro_mm=20, classe="10.9"))["alpha_v"], 0.5)

    def test_wind_acoustics_stairs(self):
        r = self.run("pressao_vento", dict(qp_kpa=0.95, cpe=-1.2, cpi=0.2, vb_m_s=27))
        self.assertAlmostEqual(r["qb_Pa"], 455.6, places=1); self.assertAlmostEqual(r["w_resultante_kPa"], -1.33, places=3)
        self.assertAlmostEqual(self.run("lei_da_massa", dict(massa_kg_m2=300, frequencia_hz=500))["R_dB"], 56.52, places=2)
        r = self.run("escada", dict(altura_piso_m=2.88))
        self.assertEqual((r["n_espelhos"], r["cobertor_m"]), (16, 0.28)); self.assertAlmostEqual(r["projecao_horizontal_m"], 4.2, places=6)

    def test_slab_column_earth_pressure_rgeu(self):
        r = self.run("laje_uma_direcao", dict(vao_m=4.5, p_ed_kn_m2=12, d_m=0.15, betao="C25/30", aco="A500"))
        self.assertAlmostEqual(r["M_Ed_kNm_m"], 30.375, places=3); self.assertAlmostEqual(r["As_cm2_m"], 4.86, places=2)
        self.assertAlmostEqual(self.run("pilar_curto_ec2", dict(b_m=0.3, h_m=0.3, betao="C30/37", aco="A500", as_cm2=8.04))["N_Rd_kN"], 2149.6, places=1)
        r = self.run("impulso_rankine", dict(altura_m=4, gamma_kn_m3=18, phi_graus=30, sobrecarga_kpa=10))
        self.assertAlmostEqual(r["P_total_kN_m"], 61.33, places=2); self.assertAlmostEqual(r["M_derrubador_base_kNm_m"], 90.67, places=2)
        self.assertEqual(self.run("rgeu_area_bruta", dict(tipologia="T2"))["area_bruta_min_m2"], 72)

    def test_negative_values_with_typographic_minus_are_grounded(self):
        import orchestrator as o
        self.assertTrue(o._grounded_param(-0.3, "qp(ze) = 1,10 kPa, cpe = +0,8 e cpi = −0,3"))

    def test_hints_keep_cycle1_routes(self):
        import cp_engines_catalog as cat, orchestrator as o
        self.assertEqual(cat.hint(o.norm("Consola de 2,5 m com 20 kN na extremidade. Esforço transverso e momento no encastramento?")), "consola")
        self.assertEqual(cat.hint(o.norm("Laje fungiforme, pilar 0,40 x 0,40, d = 0,21 m, V_Ed = 650 kN: v_Rd,c e u1?")), "puncoamento_ec2")
        self.assertIsNone(cat.hint(o.norm("Pilar curto 0,30 x 0,30 com 900 kN centrado. Tensão normal?")))


class ForeignNormTests(unittest.TestCase):
    def test_detects_foreign_norms(self):
        import orchestrator
        f = orchestrator.FOREIGN_NORM.findall("Segundo a NBR 9050, a ABNT e as ADA Standards; ver ACI 318 e ASCE 7.")
        self.assertEqual(set(f), {"NBR 9050", "ABNT", "ADA Standards", "ACI 318", "ASCE 7"})

    def test_ignores_portuguese_and_european_references(self):
        import orchestrator
        txt = "Decreto-Lei n.º 163/2006, NP EN 1992-1-1, NF DTU 20.1, Portaria 1532/2008; nada a acrescentar no Canadá."
        self.assertEqual(orchestrator.FOREIGN_NORM.findall(txt), [])


class ConstruPilotLote2Tests(unittest.TestCase):
    """Lote 2 do ConstruPilot: valores de referência dos testes do próprio ConstruPilot e casos clássicos."""
    def setUp(self):
        import cp_engines, cp_engines_catalog, orchestrator
        self.run, self.cat, self.o = cp_engines.run, cp_engines_catalog, orchestrator

    def test_anchorage_reference(self):      # ConstruPilot tests/test_structuro_anchorage.py
        r = self.run("amarracao_ec2", {"diametro_mm": 16, "fck": 25, "fyk": 500})
        self.assertAlmostEqual(r["fbd_mpa"], 2.69, delta=0.1); self.assertAlmostEqual(r["lb_rqd_mm"], 647, delta=20)
        self.assertGreaterEqual(r["l0_mm"], r["lbd_mm"])
        self.assertGreater(self.run("amarracao_ec2", {"diametro_mm": 16, "aderencia": "má"})["lbd_mm"], r["lbd_mm"])

    def test_slab2way_matches_bet(self):     # ConstruPilot tests/test_slab2way_bet_reference.py (D3)
        r = self.run("laje_duas_direcoes", {"lx": 6.119, "ly": 9.35, "espessura": 0.20, "g2_kn_m2": 1.0, "q_kn_m2": 1.5, "d_m": 0.175})
        self.assertAlmostEqual(r["M_vao_x_knm_m"], 36.1069, delta=0.37); self.assertEqual(r["malha_x"], "ST50")
        self.assertAlmostEqual(r["As_min_cm2_m"], 2.33, delta=0.02)
        for v in r["M_apoios_knm_m"].values(): self.assertAlmostEqual(v, -4.3443, delta=0.05)

    def test_continuous_two_equal_spans(self):   # clássico: M apoio = −wL²/8; R central = 1,25·wL
        r = self.run("viga_continua", {"vaos": [5, 5], "cargas_kn_m": 10})
        self.assertAlmostEqual(r["M_apoios_knm"][1], -31.25); self.assertAlmostEqual(r["reacoes_kn"][1], 62.5)
        self.assertAlmostEqual(r["M_vao_max_knm"][0], 9 / 128 * 10 * 25, places=2)
        r3 = self.run("viga_continua", {"vaos": [4, 4, 4], "cargas_kn_m": 10})   # 3 vãos iguais: M apoio = −0,1·wL²
        self.assertAlmostEqual(r3["M_apoios_knm"][1], -16.0, places=2)

    def test_quantities(self):
        a = self.run("alvenaria", {"comprimento_m": 8, "altura_m": 2.7, "vaos": [[1.2, 2.1, 1]], "perdas_pct": 0})
        self.assertAlmostEqual(a["area_liquida_m2"], 19.08); self.assertEqual(a["blocos_a_encomendar"], 191)
        t = self.run("ladrilho", {"area_m2": 15})
        self.assertEqual([x["quantidade"] for x in t["resultados"] if x["designacao"] == "Número de azulejos"], [45])
        c = self.run("cobertura_inclinada", {"area_projetada_m2": 100, "inclinacao_pct": 35})
        self.assertAlmostEqual(c["area_inclinada_m2"], 105.9, delta=0.1); self.assertAlmostEqual(c["angulo_graus"], 19.3, delta=0.05)
        b = self.run("betao_volume", {"comprimento_m": 5, "largura_m": 4, "espessura_cm": 15})
        self.assertEqual(b["resultados"][0]["quantidade"], 3.0)
        self.assertFalse(any("€" in str(x) or "preço" in str(x).lower() for x in (a, t, c, b)))   # sem preços

    def _calc(self, text, params):
        import asyncio, cp_engines
        class Run:
            async def llm_json(self, *a): return {"engine": "x", "params": dict(params)}
            async def worker(self, name, op, engine, params): return {"result": cp_engines.run(engine, params)}
        run = Run(); run.limits = []; out = {}
        asyncio.run(self.o.s_calc(run, text, out))
        return out, run.limits

    def test_rule_params_and_summary(self):   # AC-EXP-08/09: parâmetros categóricos por regra; resumo das medições não vazio
        out, lim = self._calc("Comprimento de amarração lb,rqd de um varão de 12 mm em C25/30, aço A500, boa aderência?",
                              {"diametro_mm": 12, "betao_fck": 30, "aco_fyk": 500})
        self.assertEqual(out["calc"]["params"]["betao_fck"], 25.0, lim); self.assertAlmostEqual(out["calc"]["result"]["lb_rqd_mm"], 484.3, delta=1)
        out, lim = self._calc("Laje quadrada de 5 m x 5 m armada em duas direções, apoiada nos quatro bordos, 0,20 m de espessura, revestimentos "
                              "2,0 kN/m2, sobrecarga 3,0 kN/m2. Momento de cálculo a meio vão?",
                              {"lx": 5, "ly": 5, "espessura": 0.20, "g2_kn_m2": 2.0, "q_kn_m2": 3.0, "apoios": "simplesmente apoiada nos 4 bordos"})
        self.assertAlmostEqual(out["calc"]["result"]["M_vao_x_knm_m"], 16.043, places=2)
        out, lim = self._calc("Revestimento de 25 m2 com mosaico de 45 x 45 cm assente na diagonal. Quantas peças?",
                              {"area_m2": 25, "comprimento_cm": 45, "largura_cm": 45, "assentamento": "diagonal"})
        self.assertIn("Número de azulejos = 137", out["answer"])
        out, lim = self._calc("Em França, segundo o DTU 60.11, que diâmetro de coletor PVC para uma banheira, uma sanita, dois lavatórios e uma "
                              "máquina de lavar roupa, pendente 2 %?", {"aparelhos": ["bath"], "pente": 0.02})
        self.assertEqual(out["calc"]["params"]["aparelhos"], ["baignoire", "wc", "lavabo", "lavabo", "lave_linge"], lim)
        self.assertEqual(out["calc"]["result"]["coletor"]["diametro_pvc_ext_mm"], 90)
        out, lim = self._calc("Telhado com 150 m2 de área em planta e inclinação de 30 %, em telha cerâmica. Área inclinada e número de telhas?",
                              {"area_projetada_m2": 150, "inclinacao_pct": 30, "material": "telhas ceramicas"})
        self.assertIn("encomendar 1776", out["answer"], lim)

    def test_rule_params_paint_slope_membrane(self):   # confirmação AC-EXP-09 P09/P10/P11
        out, lim = self._calc("Litros de tinta para as paredes (sem teto) de uma sala de 6 m x 5 m com pé-direito de 2,8 m, duas portas e duas "
                              "janelas, duas demãos?", {"comprimento_m": 6, "largura_m": 5, "pe_direito_m": 2.8, "portas": 2, "janelas": 2, "demaos": 2})
        self.assertIs(out["calc"]["params"]["incluir_teto"], False); self.assertIn("= 11,7 L", out["answer"])
        out, lim = self._calc("Em França, segundo o DTU 60.11, que diâmetro de coletor PVC para uma banheira, uma sanita, dois lavatórios e uma "
                              "máquina de lavar roupa, pendente 2 %?", {"aparelhos": ["x"]})
        self.assertAlmostEqual(out["calc"]["params"]["pente"], 0.02); self.assertEqual(out["calc"]["result"]["coletor"]["diametro_pvc_ext_mm"], 90)
        self.assertEqual(self.cat.hint(self.o.norm("Terraço de 100 m2 com 40 m de perímetro e remates de 0,20 m. Área de membrana betuminosa por camada?")),
                         "impermeabilizacao_terraco")

    def test_routing(self):
        n, h = self.o.norm, self.cat.hint
        cases = {"Comprimento de amarração de um varão de 20 mm em C30/37": "amarracao_ec2",
                 "Laje armada em duas direções de 4 x 5 m com 0,16 m": "laje_duas_direcoes",
                 "Viga contínua de dois vãos de 6 m com 15 kN/m": "viga_continua",
                 "Quantos azulejos 30x60 para 12 m2?": "ladrilho", "Telhado de 120 m2 com inclinação de 30 %": "cobertura_inclinada",
                 "Impermeabilização de um terraço de 80 m2": "impermeabilizacao_terraco", "Quantos litros de tinta para um quarto de 4 x 3 m?": "pintura",
                 "Quantos sacos de cimento para uma laje de 3 x 4 m?": "betao_volume",
                 "Parede de 8 m x 2,7 m. Blocos de 50 x 20 cm. Quantos blocos?": "alvenaria"}
        for t, e in cases.items(): self.assertEqual(h(n(t)), e, t)
        self.assertEqual(h(n("Viga simplesmente apoiada de 6 m com 10 kN/m: reações?")), "viga_simplesmente_apoiada")


class JurisdictionTests(unittest.TestCase):
    """Ciclo 3: país do pedido, fatores verificados por país, conversões e modo de suposições."""
    def setUp(self):
        from cp_engines import jurisdicao as J
        import orchestrator
        self.J, self.o = J, orchestrator

    def test_detect(self):
        n = self.o.norm
        cases = {"Laje em Dubai com ASCE 7": "AE", "Edifício em São Paulo, NBR 6118": "BR", "office in Toronto": "CA",
                 "viga em Lisboa": "PT", "projeto em Joanesburgo": "ZA", "bâtiment à Casablanca": "MA", "obra em Maputo": "MZ",
                 "load combination for a building in Texas": "US", "edificio en Bogotá": "CO", "sem país": None}
        for t, c in cases.items(): self.assertEqual(self.J.detect(n(t)), c, t)

    def test_no_false_country_from_common_words(self):
        n = self.o.norm
        for t in ("uma lima para metal", "casa na praia", "o porto de abrigo"): self.assertIn(self.J.detect(n(t)), (None, "PT"), t)

    def test_country_combinations(self):
        c = self.J.combinacoes_pais
        self.assertAlmostEqual(c(5, 3, "US")["ELU_condicionante"], 10.8)          # 1,2·5+1,6·3
        self.assertAlmostEqual(c(10, 1, "US")["ELU_condicionante"], 14.0)         # 1,4D governa
        self.assertAlmostEqual(c(5, 3, "CA")["ELU_condicionante"], 10.75)         # 1,25·5+1,5·3
        self.assertAlmostEqual(c(5, 3, "ZA")["ELU_condicionante"], 10.8)          # 1,2G+1,6Q
        self.assertAlmostEqual(c(5, 3, "PT")["ELU_condicionante"], 11.25)         # 1,35G+1,5Q
        uk = c(5, 3, "UK")                                                         # máx(1,35·5+1,5·0,7·3 ; 0,925·1,35·5+1,5·3)
        self.assertAlmostEqual(uk["ELU_condicionante"], max(6.75 + 3.15, 6.24375 + 4.5))
        with self.assertRaises(ValueError): c(5, 3, "MX")                          # fatores variáveis, não verificados
        with self.assertRaises(ValueError): c(5, 3, "BR")

    def test_unit_conversion_exact(self):
        u = self.J.conversao_unidades
        self.assertAlmostEqual(u(50, "psf", "kN/m2")["valor"], 2.394, places=3)
        self.assertAlmostEqual(u(4000, "psi", "MPa")["valor"], 27.579, places=3)
        self.assertAlmostEqual(u(60, "ksi", "MPa")["valor"], 413.69, places=2)
        self.assertAlmostEqual(u(10, "ft", "m")["valor"], 3.048)
        self.assertAlmostEqual(u(2.394, "kN/m2", "psf")["valor"], 50.0, places=1)
        self.assertAlmostEqual(u(212, "°F", "°C")["valor"], 100.0)
        with self.assertRaises(ValueError): u(1, "psf", "m")

    def test_prompt_per_country(self):
        self.assertIn("legislação portuguesa", self.o.concise_for("PT"))
        us = self.o.concise_for("US")
        self.assertIn("Estados Unidos", us); self.assertIn("ASCE 7-22", us); self.assertNotIn("não uses normas brasileiras", us)
        self.assertIn("NÃO verificado", self.o.concise_for("FR"))   # entradas não verificadas são ditas como tal

    def test_design_moment_with_characteristic_loads_is_flagged(self):
        n, o = self.o.norm, self.o
        t = n("Viga simplesmente apoiada de 6 m, carga permanente 8 kN/m. Momento fletor de cálculo?")
        self.assertTrue(o.DESIGN_ASK.search(t) and not o.FACTORED_GIVEN.search(t))
        t = n("Viga simplesmente apoiada de 6 m com carga de cálculo p_Ed = 20 kN/m. Momento fletor de cálculo?")
        self.assertTrue(o.FACTORED_GIVEN.search(t))
        self.assertIsNone(o.DESIGN_ASK.search(n("Viga simplesmente apoiada de 5 m com 10 kN/m: reações e momento máximo?")))

    def _calc(self, text, params):
        import asyncio, cp_engines
        class Run:
            limits = []
            async def llm_json(self, *a): return {"engine": "x", "params": dict(params)}
            async def worker(self, name, op, engine, params): return {"result": cp_engines.run(engine, params)}
        run = Run(); run.limits = []; out = {}
        asyncio.run(self.o.s_calc(run, text, out))
        return out, run.limits

    def test_design_moment_engine_with_assumed_live_load(self):
        out, lim = self._calc("Viga simplesmente apoiada de 6 m numa habitação em Portugal. Carga permanente total na viga 8 kN/m e "
                              "largura de influência 4 m. A sobrecarga não foi indicada. Momento fletor de cálculo?",
                              {"vao": 6, "g": 8, "q": None, "largura_influencia": 4})
        self.assertEqual(out["calc"]["engine"], "viga_calculo", lim)
        self.assertAlmostEqual(out["calc"]["result"]["M_calculo"], 102.6)
        self.assertIn("sobrecarga", out["assumptions"]); self.assertIn("Pressupostos (a confirmar)", out["answer"])

    def test_design_moment_us_office_imperial(self):
        out, lim = self._calc("Simply supported beam in a Florida office building, span 24 ft, tributary width 8 ft, superimposed dead "
                              "load 60 psf including self-weight. The live load is not specified. Factored design moment?",
                              {"span_ft": 24, "g": 60, "q": None, "tributary_width": 8})
        self.assertEqual(out["calc"]["engine"], "viga_calculo", lim)
        self.assertAlmostEqual(out["calc"]["result"]["M_calculo"], 87.552)

    def test_slab_self_weight_assumed(self):
        out, lim = self._calc("Laje maciça de habitação em Portugal, simplesmente apoiada, vão 4,5 m e espessura 0,18 m. "
                              "Calcula o momento fletor de cálculo por metro de largura.", {"vao": 4.5, "g": 0.18, "q": None})
        self.assertEqual(out["calc"]["engine"], "viga_calculo", lim)
        self.assertAlmostEqual(out["calc"]["result"]["M_calculo"], (1.35 * 4.5 + 1.5 * 2.0) * 4.5 ** 2 / 8, places=5)
        self.assertIn("peso_proprio", out["assumptions"])

    def test_slab_finishes_plus_self_weight(self):
        out, lim = self._calc("Laje maciça de escritórios em Portugal, simplesmente apoiada, vão 5,0 m, espessura 0,20 m, revestimentos 1,5 kN/m2. "
                              "Momento fletor de cálculo por metro de largura?", {"vao": 5.0, "g": 1.5, "q": None})
        self.assertAlmostEqual(out["calc"]["result"]["M_calculo"], (1.35 * 6.5 + 1.5 * 3.0) * 25 / 8, places=4)

    def test_house_and_design_bending_moment(self):
        out, lim = self._calc("Simply supported floor beam in a single-family house in Texas, span 16 ft, tributary width 6 ft, dead load 15 psf. "
                              "The live load was not given. Factored design moment?", {"span_ft": 16, "g": 15, "q": None, "tributary_width": 6})
        self.assertAlmostEqual(out["calc"]["result"]["M_calculo"], 15.744, places=4)
        out, lim = self._calc("Simply supported beam in Manchester (UK National Annex), span 6 m, G = 15 kN/m, Q = 10 kN/m, ψ0 = 0,7. "
                              "Design bending moment using 6.10a/6.10b?", {"span_m": 6, "g": 15, "q": 10})
        self.assertAlmostEqual(out["calc"]["result"]["M_calculo"], 151.790625, places=4)

    def test_all_null_params_no_engine(self):
        out, lim = self._calc("O que diz a NSR-30 da Colômbia sobre ações do vento?", {"qp_kpa": None, "cpe": None})
        self.assertNotIn("calc", out)

    def test_no_loads_no_engine(self):
        out, lim = self._calc("Viga simplesmente apoiada de 5 m. Reações?", {"span_m": 5, "udl_kn_m": None})
        self.assertNotIn("calc", out); self.assertTrue(any("não indica cargas" in x for x in lim))

    def test_country_combination_with_dl_names(self):
        out, lim = self._calc("Edifício em Bogotá, Colômbia (NSR-10). D = 7,0 kN/m2 e L = 2,0 kN/m2. Carga última condicionante?", {"D": 7.0, "L": 2.0})
        self.assertEqual(out["calc"]["engine"], "combinacoes_pais", lim)
        self.assertAlmostEqual(out["calc"]["result"]["ELU_condicionante"], 11.6)

    def test_plan_includes_calc_for_foreign_combination(self):
        self.assertEqual(self.o.plan("Edifício em Bogotá, Colômbia (NSR-10). D = 7,0 kN/m2 e L = 2,0 kN/m2. Carga última condicionante?", [], {}), ["calc", "chat"])
        self.assertEqual(self.o.plan("Escritório em Montreal, Canadá (NBC 2020). D = 3,0 kN/m2 e L = 4,8 kN/m2. Carga ELU condicionante?", [], {}), ["calc", "chat"])
        self.assertEqual(self.o.plan("Qual a história do RSA em Portugal desde 1983?", [], {}), ["chat"])

    def test_catalog_routes_conversion(self):
        import cp_engines_catalog as cat
        self.assertEqual(cat.hint(self.o.norm("Converte 50 psf em kN/m2")), "conversao_unidades")
        self.assertIsNone(cat.hint(self.o.norm("psi0 da categoria A")))


class CompositePlanTests(unittest.TestCase):
    def test_volume_plus_formwork_goes_to_engine_then_model(self):
        import orchestrator
        q = "Laje de 6 m x 4 m com 0,18 m de espessura: volume de betão e área de cofragem do fundo?"
        self.assertEqual(orchestrator.plan(q, [], {}), ["concrete", "chat"])

    def test_volume_only_stays_deterministic(self):
        import orchestrator
        q = "Calcula o volume de betão de uma sapata isolada de 1,80 m x 1,80 m x 0,50 m."
        self.assertEqual(orchestrator.plan(q, [], {}), ["concrete"])


def _free(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port)); return True
        except OSError:
            return False


STUB = r'''
import json, re, sys
from fastapi import FastAPI, Request
import uvicorn
app = FastAPI(); LOG = sys.argv[1]
@app.get("/api/tags")
async def tags(): return {"models": [{"name": "qwen3:4b-instruct-2507-q4_K_M"}]}
@app.post("/v1/chat/completions")
async def chat(r: Request):
    b = await r.json(); open(LOG, "a", encoding="utf-8").write(json.dumps(b) + "\n")
    sysm = b["messages"][0]["content"] if b["messages"][0]["role"] == "system" else ""
    m = re.search(r"Decreto-Lei n\.º 555/99[^.]*", sysm)
    user = b["messages"][-1]["content"]
    out = ("SIMULADO: " + m.group(0)) if m else "SIMULADO: Decreto-Lei n.º 134/2014, de 28 de agosto."
    if "rampa" in user: out = "SIMULADO: inclinação máxima 1:12 segundo ADA Standards e NBR 9050."
    if "Resultado já calculado" in sysm: out = "SIMULADO: área de cofragem do fundo = 24 m2."
    if "Resultado já calculado" in sysm and "madeira_flexao_ec5" in sysm: out = "SIMULADO: explicação. Resposta final: k_h = 1,3; M_Rd = 0,00415 kNm"
    if "Choose ONE calculation engine" in sysm or "Copy the parameters of the engine" in sysm:
        if "Sala" in user:
            out = json.dumps({"engine": "paredes_compartimento", "params": {"comprimento_m": 5, "largura_m": 4, "pe_direito_m": "2,70",
                              "vaos": None}})   # como o modelo real: omite os vãos; o orquestrador lê-os do texto
        elif "madeira" in user:
            out = json.dumps({"engine": "madeira_flexao_ec5", "params": {"b_m": 0.08, "h_m": 0.12, "k_mod": 0.9}})
        elif "A500" in user:
            out = json.dumps({"engine": "materiais", "params": {"aco": "A500", "gamma_s": 1.15}})
        elif "inventada" in user:
            out = json.dumps({"engine": "viga_simplesmente_apoiada", "params": {"span_m": 6, "udl_kn_m": 25}})
        else:
            out = json.dumps({"engine": None, "params": {}})
    return {"id": "x", "model": b["model"], "choices": [{"index": 0, "message": {"role": "assistant", "content": out}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}}
uvicorn.run(app, host="127.0.0.1", port=11434, log_level="warning")
'''


@unittest.skipUnless(_free(11434), "port 11434 in use (real Ollama?) - end-to-end test needs the SIMULATED stub")
class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import httpx
        cls.httpx = httpx
        cls.tmp = tempfile.TemporaryDirectory(prefix="aurora-construction-")
        root = Path(cls.tmp.name)
        socks = [socket.socket() for _ in range(3)]
        for s in socks: s.bind(("127.0.0.1", 0))
        cls.ports = dict(zip(("core", "gateway", "worker"), (s.getsockname()[1] for s in socks)))
        for s in socks: s.close()
        data = root / "data"; data.mkdir()
        core_key, worker_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
        env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(data), AUA_LOGS=str(root / "logs"), AUA_SECRET_DIR=str(root / "secrets"),
                   AUA_SECRET_BACKEND="testfile", AURORA_API_KEY=core_key, AUA_CORE_KEY=core_key, AUA_WORKER_TOKEN=worker_token,
                   AUA_CORE_URL="http://127.0.0.1:%d" % cls.ports["core"], AUA_WORKER_URL="http://127.0.0.1:%d" % cls.ports["worker"],
                   AUA_GATEWAY_PORT=str(cls.ports["gateway"]), AUA_WORKER_PORT=str(cls.ports["worker"]))
        cls.llm_log = root / "llm.jsonl"
        (root / "stub.py").write_text(STUB, encoding="utf-8")
        key = subprocess.check_output([sys.executable, "-B", "-c",
            "import sys; sys.path.insert(0,'aurora_unified'); import keystore; print(keystore.create('e2e',scopes=sys.argv[1:],rate_chat=60)[0])",
            "calc", "chat", "orchestrate", "memory"], env=env, cwd=ROOT, text=True, timeout=12).strip()
        cls.h = {"Authorization": "Bearer " + key}
        cmds = {"stub": [str(root / "stub.py"), str(cls.llm_log)],
                "core": ["-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(cls.ports["core"])],
                "gateway": ["aurora_unified/run_gateway.py"], "worker": ["aurora_unified/worker.py"]}
        cls.procs = {n: subprocess.Popen([sys.executable, "-B", *c], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                         stdout=open(root / (n + ".log"), "wb"), stderr=subprocess.STDOUT) for n, c in cmds.items()}
        cls.c = httpx.Client(timeout=30, trust_env=False)
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            try:
                if cls.c.get("http://127.0.0.1:%d/health" % cls.ports["gateway"], headers=cls.h).status_code == 200 and \
                        cls.c.get("http://127.0.0.1:%d/live" % cls.ports["core"]).status_code == 200:
                    break
            except httpx.RequestError:
                pass
            time.sleep(.3)
        else:
            raise RuntimeError("services did not start")

    @classmethod
    def tearDownClass(cls):
        cls.c.close()
        for p in cls.procs.values(): p.terminate()
        for p in cls.procs.values():
            try: p.wait(timeout=6)
            except subprocess.TimeoutExpired: p.kill()
        cls.tmp.cleanup()

    def post(self, path, body):
        return self.c.post("http://127.0.0.1:%d%s" % (self.ports["gateway"], path), headers=self.h, json=body)

    def test_footing_run_is_deterministic_without_llm(self):
        before = self.llm_log.read_text().count("\n") if self.llm_log.exists() else 0
        r = self.post("/v1/aurora/run", {"input": "Calcula o volume de betão de uma sapata isolada de 1,80 m x 1,80 m x 0,50 m."}).json()
        self.assertEqual(r["status"], "completed", r)
        self.assertTrue(r["deterministic"])
        self.assertEqual(Decimal(r["result"]["total_volume_m3"]), Decimal("1.62"))
        after = self.llm_log.read_text().count("\n") if self.llm_log.exists() else 0
        self.assertEqual(before, after, "the language model must not be called for written dimensions")

    def test_missing_dimension_abstains(self):
        r = self.post("/v1/aurora/run", {"input": "Volume de betão de uma sapata de 1,80 x 1,80 m"}).json()
        self.assertEqual(r["status"], "abstained")

    def test_memory_persists_and_grounds_the_answer(self):
        self.assertEqual(self.post("/v1/aurora/memory", {"action": "put", "name": "ac-ku-0004", "text": RJUE_NOTE}).status_code, 200)
        q = "Que diploma estabelece o regime jurídico da urbanização e edificação em Portugal?"
        recall = self.post("/v1/aurora/memory", {"action": "recall", "query": q}).json()
        self.assertEqual(recall["notes"][0]["name"], "ac-ku-0004")
        r = self.post("/v1/aurora/run", {"input": q}).json()
        self.assertEqual(r["memory_used"][0]["name"], "ac-ku-0004")
        self.assertIn("555/99", r["answer"])
        self.assertTrue(r["validation"]["references_grounded"], r)
        sent = json.loads(self.llm_log.read_text().splitlines()[-1])
        self.assertIn("CONHECIMENTO VALIDADO", sent["messages"][0]["content"])

    def test_invented_reference_is_flagged_without_memory(self):
        r = self.post("/v1/aurora/run", {"input": "Que diploma regula o licenciamento urbanístico?", "options": {"memory": False}}).json()
        self.assertNotIn("memory_used", r)
        self.assertFalse(r["validation"]["references_grounded"])
        self.assertIn("134/2014", r["validation"]["ungrounded_references"])


    def test_composite_request_keeps_exact_volume_and_answers_the_rest(self):
        q = "Laje de 6 m x 4 m com 0,18 m de espessura: volume de betão e área de cofragem do fundo?"
        r = self.post("/v1/aurora/run", {"input": q, "options": {"memory": False}}).json()
        self.assertEqual(r["plan"], ["concrete", "chat"])
        self.assertEqual(Decimal(r["result"]["total_volume_m3"]), Decimal("4.32"))
        self.assertIn("4.32 m³", r["answer"]); self.assertIn("cofragem do fundo = 24", r["answer"])
        self.assertFalse(r["deterministic"]); self.assertEqual(r["deterministic_parts"], ["concrete-volume"])
        sent = json.loads(self.llm_log.read_text().splitlines()[-1])
        self.assertIn("Resultado já calculado", sent["messages"][0]["content"])

    def test_composite_request_with_missing_dimension_abstains_without_llm(self):
        before = self.llm_log.read_text().count("\n") if self.llm_log.exists() else 0
        r = self.post("/v1/aurora/run", {"input": "Volume de betão e cofragem de uma sapata de 1,80 x 1,80 m"}).json()
        self.assertEqual(r["status"], "abstained")
        after = self.llm_log.read_text().count("\n") if self.llm_log.exists() else 0
        self.assertEqual(before, after)

    def test_calc_engine_gives_exact_wall_area(self):
        q = "Sala de 5 m x 4 m com pé-direito de 2,70 m. Área de paredes a pintar descontando uma porta de 0,90 m x 2,10 m e uma janela de 1,50 m x 1,20 m?"
        r = self.post("/v1/aurora/run", {"input": q, "options": {"memory": False}}).json()
        self.assertEqual(r["plan"], ["calc", "chat"], r)
        self.assertEqual(r["calc"]["engine"], "paredes_compartimento")
        self.assertAlmostEqual(r["calc"]["result"]["area_liquida_paredes_m2"], 44.91, places=2)
        self.assertIn("44,91", r["answer"]); self.assertEqual(r["deterministic_parts"], ["paredes_compartimento"])
        sent = json.loads(self.llm_log.read_text().splitlines()[-1])
        self.assertIn("Resultado já calculado", sent["messages"][0]["content"])

    def test_calc_engine_material_values(self):
        r = self.post("/v1/aurora/run", {"input": "Aço A500 com gama_s = 1,15. Valor de f_yd?", "options": {"memory": False}}).json()
        self.assertEqual(r["calc"]["result"]["fyd_MPa"], 434.782609)

    def test_contradicting_model_final_answer_is_removed(self):
        r = self.post("/v1/aurora/run", {"input": "Viga de madeira C24 de 0,08 m x 0,12 m, k_mod = 0,9: momento resistente M_Rd?", "options": {"memory": False}}).json()
        self.assertIn("contradiz_motor", r["validation"], r)
        self.assertNotIn("0,00415", r["answer"]); self.assertIn("M_Rd_kNm = 3,336", r["answer"])

    def test_calc_rejects_invented_parameters(self):
        r = self.post("/v1/aurora/run", {"input": "Viga inventada de 6 m: momento máximo para 15 kN/m?", "options": {"memory": False}}).json()
        self.assertNotIn("calc", r)
        self.assertTrue(any("não constam do pedido" in x for x in r["limitations"]), r["limitations"])

    def test_foreign_norm_is_flagged(self):
        r = self.post("/v1/aurora/run", {"input": "Inclinação máxima de uma rampa acessível em Portugal?", "options": {"memory": False}}).json()
        self.assertFalse(r["validation"]["references_grounded"])
        self.assertIn("NBR 9050", r["validation"]["foreign_norms"])
        self.assertTrue(any("outra jurisdição" in x for x in r["limitations"]), r["limitations"])


if __name__ == "__main__":
    unittest.main()
