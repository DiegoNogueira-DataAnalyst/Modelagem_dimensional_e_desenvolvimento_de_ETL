
from pathlib import Path
import pandas as pd



pasta_raw = Path("data") / "raw"

# Dicionário: Estrutura que guarda pares de "etiquetas" (nome) e valor (caminho)
arquivos = {
    "compras.csv": pasta_raw / "compras.csv",
    "itens.csv": pasta_raw / "itens.csv",
    "resultados.csv": pasta_raw / "resultados.csv",
}


# Laço de repetição que executa a mesma radiografia para cada um dos 3 arquivos

for nome, caminho in arquivos.items():
    print("\n" + "=" * 60)
    print(f"ARQUIVO: {nome} | Encontrado?: {caminho.exists()}")
    df = pd.read_csv(caminho, sep=None, engine="python")
    print(f"Dimensões: {df.shape[0]} linhas x {df.shape[1]} colunas")
    df.info()
    print("\n--- AMOSTRA VERTICAL DAS 2 PRIMEIRAS LINHAS ---")
    print(df.head(2).T)


