import httpx
import numpy as np
import time

tools = [
    ("volume_betao", "Calcular volume de betao de lajes, pilares e fundacoes. Calcul du volume de beton."),
    ("area_parede", "Calcular area de paredes e superficies verticais. Surface des murs."),
    ("revestimento", "Calcular quantidade de ceramica, azulejos e pavimentos. Carrelage et revetements."),
    ("armaduras", "Calcular quantidade de aco e varoes de armadura. Ferraillage et armatures."),
    ("cobertura", "Calcular superficies de telhados e coberturas. Toiture et couverture."),
    ("pintura", "Calcular quantidade de tinta. Peinture des murs."),
    ("orcamento", "Criar estimativas de custos e orcamentos. Devis et estimation des prix."),
    ("isolamento", "Calcular materiais de isolamento termico. Isolation thermique."),
    ("aberturas", "Calcular areas de portas e janelas. Portes et fenetres."),
    ("escadas", "Calcular dimensoes e geometria de escadas. Escaliers.")
]

client = httpx.Client(timeout=120, trust_env=False)

def embed(texts):
    response = client.post(
        "http://127.0.0.1:11434/api/embed",
        json={"model": "bge-m3", "input": texts}
    )
    response.raise_for_status()
    vectors = np.array(response.json()["embeddings"])
    return vectors / np.maximum(
        np.linalg.norm(vectors, axis=1, keepdims=True),
        1e-12
    )

print("A indexar ferramentas...")
vectors = embed([description for name, description in tools])

print("")
print("=== AURORA SMART SELECTOR ===")
print("10 ferramentas indexadas.")
print("Escreve sair para terminar.")

while True:
    question = input("\nPedido: ").strip()

    if question.lower() == "sair":
        break

    if not question:
        continue

    start = time.perf_counter()
    query = embed([question])[0]
    scores = vectors @ query
    ranking = np.argsort(scores)[::-1]

    print("\nFerramentas mais relevantes:")

    for i in ranking[:3]:
        print(f"{tools[i][0]} | Similaridade: {scores[i]:.4f}")

    print(f"Tempo: {time.perf_counter()-start:.3f} segundos")

client.close()
