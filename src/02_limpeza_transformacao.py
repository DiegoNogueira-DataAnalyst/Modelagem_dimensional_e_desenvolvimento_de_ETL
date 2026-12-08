from pathlib import Path
import re
import pandas as pd


# 1- EXTRAÇÃO DA CAMADA BRONZE (dados brutos)

PASTA_RAW = Path("data") / "raw"

df_compras_raw = pd.read_csv(PASTA_RAW / "compras.csv", low_memory=False)
df_itens_raw = pd.read_csv(PASTA_RAW / "itens.csv", low_memory=False)
df_resultados_raw = pd.read_csv(PASTA_RAW / "resultados.csv", low_memory=False)

print("--- EXTRACAO DA CAMADA BRONZE ---")
print(f"Compras carregadas    : {len(df_compras_raw)} linhas")
print(f"Itens carregados      : {len(df_itens_raw)} linhas")
print(f"Resultados carregados : {len(df_resultados_raw)} linhas")


# Criação de cópias dos arquivos para transformação na camada Silver

df_compras = df_compras_raw.copy()
df_itens = df_itens_raw.copy()
df_resultados = df_resultados_raw.copy()


# 2- FUNÇÃO DE LIMPEZA NUMÉRICA E MONETÁRIA

# Converte textos monetários/numéricos sujos (BR, US ou com 'R$') em float.
def limpar_numero(valor):
    if pd.isna(valor):
        return None

    texto = str(valor).replace("R$", "").strip()
    texto = re.sub(r"[^\d,.-]", "", texto)

    if not texto:
        return None

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")  # Padrão BR R$ 1.250,00
        else:
            texto = texto.replace(",", "")  # Padrão US 1,250.00 -> 1250.00

    elif "," in texto:
        texto = texto.replace(",", ".")  # Apenas vírgula: 1250,00

    try:
        return float(texto)
    except ValueError:
        return None


# 3- APLICAÇÃO DA LIMPEZA NÚMERICA NAS COPIAS SILVER

colunas_num_compras = ["valor_total_estimado", "valor_total_homologado"]
for col in colunas_num_compras:
    df_compras[col] = df_compras[col].apply(limpar_numero)

colunas_num_itens = ["quantidade", "valor_unitario_estimado", "valor_total_estimado"]
for col in colunas_num_itens:
    df_itens[col] = df_itens[col].apply(limpar_numero)

colunas_num_resultados = [
    "quantidade_homologada",
    "valor_unitario_homologado",
    "valor_total_homologado",
]
for col in colunas_num_resultados:
    df_resultados[col] = df_resultados[col].apply(limpar_numero)


# 4- PADRONIZAÇÃO DE DATAS (str -> datetime)

colunas_datas_compras = [
    "data_publicacao",
    "data_abertura_proposta",
    "data_encerramento_proposta",
]

for col in colunas_datas_compras:
    df_compras[col] = pd.to_datetime(
        df_compras[col], format="mixed", dayfirst=True, errors="coerce"
    )

colunas_datas_resultados = [
    "data_resultado",
    "data_cancelamento",
]

for col in colunas_datas_resultados:
    df_resultados[col] = pd.to_datetime(
        df_resultados[col], format="mixed", dayfirst=True, errors="coerce"
    )


# 5- PADRONIZAÇÃO DE IDENTIFICADORES E TEXTOS

# Remove espaços extras nas pontas e no meio preservando nulos.
def limpar_texto(serie: pd.Series, maiusculo: bool = False) -> pd.Series:
    resultado = serie.where(serie.isna(), serie.astype(str).str.strip())
    resultado = resultado.str.replace(r"\s+", " ", regex=True)
    if maiusculo:
        resultado = resultado.str.upper()
    return resultado


# Identificadores (mantidos como str limpa para preservar zeros a esquerda e barras)
for col in ["numero_controle_pncp", "numero_compra", "processo", "cnpj_orgao", "cod_ibge"]:
    df_compras[col] = limpar_texto(df_compras[col])

for col in ["numero_controle_pncp"]:
    df_itens[col] = limpar_texto(df_itens[col])

for col in ["numero_controle_pncp", "ni_fornecedor"]:
    df_resultados[col] = limpar_texto(df_resultados[col])

# Textos descritivos (maiusculo=False)
for col in ["objeto_compra", "razao_social_orgao", "municipio", "nome_unidade", "modalidade_nome"]:
    df_compras[col] = limpar_texto(df_compras[col])

df_itens["descricao"] = limpar_texto(df_itens["descricao"])
df_resultados["nome_fornecedor"] = limpar_texto(df_resultados["nome_fornecedor"])

# Textos categóricos (maiusculo=True)
for col in ["uf_sigla", "situacao_compra", "modo_disputa", "poder_id", "esfera_id"]:
    df_compras[col] = limpar_texto(df_compras[col], maiusculo=True)

for col in ["material_ou_servico", "categoria_item", "unidade_medida", "situacao_item", "criterio_julgamento"]:
    df_itens[col] = limpar_texto(df_itens[col], maiusculo=True)

for col in ["tipo_pessoa", "porte"]:
    df_resultados[col] = limpar_texto(df_resultados[col], maiusculo=True)


# 5.5- GARANTIA DE UNICIDADE (REMOÇÃO DEFENSIVA DE DUPLICIDADES)

# Garante que não existam registros duplicados nas chaves naturais antes do cruzamento
qtd_compras_antes = len(df_compras)
df_compras = df_compras.drop_duplicates(subset=["numero_controle_pncp"], keep="first")

qtd_itens_antes = len(df_itens)
df_itens = df_itens.drop_duplicates(subset=["numero_controle_pncp", "numero_item"], keep="first")

qtd_res_antes = len(df_resultados)
df_resultados = df_resultados.drop_duplicates(
    subset=["numero_controle_pncp", "numero_item", "sequencial_resultado"],
    keep="first",
)

print("\n--- CONTROLE DEFENSIVO DE DUPLICIDADES ---")
print(f"Compras removidas por duplicidade    : {qtd_compras_antes - len(df_compras)}")
print(f"Itens removidos por duplicidade      : {qtd_itens_antes - len(df_itens)}")
print(f"Resultados removidos por duplicidade : {qtd_res_antes - len(df_resultados)}")


# 6- TRATAMENTO DE VALORES AUSENTES E REGRAS DE NEGÓCIOS (PARTE A: RESULTADOS VÁLIDOS)

# 1- Imputação de nulos categóricos (evita perder compras válidas por falta de cadastro)
df_resultados["porte"] = df_resultados["porte"].fillna("NÃO INFORMADO")
df_compras["modo_disputa"] = df_compras["modo_disputa"].fillna("NÃO INFORMADO")
df_itens["categoria_item"] = df_itens["categoria_item"].fillna("NÃO INFORMADO")
df_itens["situacao_item"] = df_itens["situacao_item"].fillna("NÃO INFORMADO")
df_itens["criterio_julgamento"] = df_itens["criterio_julgamento"].fillna("NÃO INFORMADO")

# 2- Seleção de resultados válidos:
#    - data_cancelamento nula (não cancelado)
#    - ordem_classificacao_srp nula (compra tradicional) ou 1.0 (1º colocado SRP)
#    - valor_total_homologado maior que zero
condicao_nao_cancelado = df_resultados["data_cancelamento"].isna()
condicao_vencedor = df_resultados["ordem_classificacao_srp"].isna() | (
    df_resultados["ordem_classificacao_srp"] == 1.0
)
condicao_valor_positivo = df_resultados["valor_total_homologado"].fillna(0) > 0

df_resultados["is_resultado_valido"] = (
    condicao_nao_cancelado & condicao_vencedor & condicao_valor_positivo
)

# Separa válidos (fluxo principal) de inválidos (preservados para auditoria)
df_resultados_validos = df_resultados[df_resultados["is_resultado_valido"]].copy()
df_resultados_invalidos = df_resultados[~df_resultados["is_resultado_valido"]].copy()

print("\n--- RESUMO DE RESULTADOS VÁLIDOS ---")
print(f"Total bruto em resultados : {len(df_resultados)}")
print(f"Resultados válidos        : {len(df_resultados_validos)}")
print(f"Resultados inválidos/canc.: {len(df_resultados_invalidos)}")


# 7- CRUZAMENTO DA TABELAS (MERGE) E REGRAS DE NEGOCIOS (B, C, D)

# 1- Preenche nulos de unidade_medida antes da regra de itens comparáveis
df_itens["unidade_medida"] = df_itens["unidade_medida"].fillna("NÃO INFORMADO")

# 2- Renomeia colunas de valor estimado para evitar conflito entre itens e compras
df_itens_merge = df_itens.rename(
    columns={"valor_total_estimado": "valor_total_estimado_item"}
)

df_compras_merge = df_compras.rename(
    columns={
        "valor_total_estimado": "valor_total_estimado_compra",
        "valor_total_homologado": "valor_total_homologado_compra",
    }
)

# 3- Cruzamento: resultados_validos + itens (chave composta) + compras (chave simples)
df_silver = pd.merge(
    df_resultados_validos,
    df_itens_merge,
    on=["numero_controle_pncp", "numero_item"],
    how="inner",
)

df_silver = pd.merge(
    df_silver,
    df_compras_merge,
    on=["numero_controle_pncp"],
    how="inner",
)

# 4- Regras de negócios 2: Calcular valores (Economia absoluta e percentual)
df_silver["valor_economia"] = (
    df_silver["valor_total_estimado_item"] - df_silver["valor_total_homologado"]
)

df_silver["percentual_economia"] = (
    (df_silver["valor_economia"] / df_silver["valor_total_estimado_item"]) * 100
).where(df_silver["valor_total_estimado_item"] > 0, 0.0).round(2)

# 5- Regra de negócio 3: Identificar itens comparáveis
df_silver["is_item_comparavel"] = (
    df_silver["descricao"].notna()
    & (df_silver["unidade_medida"] != "NÃO INFORMADO")
    & (df_silver["valor_unitario_homologado"].fillna(0) > 0)
)

# 6- Regra de negócio 4: Classificar o perfil de gastos
def classificar_perfil_gasto(valor: float) -> str:
    if pd.isna(valor) or valor <= 10_000:
        return "BAIXO VALOR"
    elif valor <= 100_000:
        return "MÉDIO VALOR"
    return "ALTO VALOR"


df_silver["perfil_gasto"] = df_silver["valor_total_homologado"].apply(classificar_perfil_gasto)

print("\n--- VALIDAÇÃO DA TABELA CONSOLIDADA SILVER ---")
print(f"Total de linhas consolidadas: {len(df_silver)}")
print("\nDistribuição por Perfil de Gasto R$: Baixo < 10.000 / Médio 10.001 a 100.000 / Alto > 100.001")
print(df_silver["perfil_gasto"].value_counts())
print("\nItens Comparáveis:")
print(df_silver["is_item_comparavel"].value_counts())


# 8- EXPORTAÇÃO DA CAMADA SILVER (DADOS LIMPOS E CONSOLIDADOS)

PASTA_SILVER = Path("data") / "processed"
PASTA_SILVER.mkdir(parents=True, exist_ok=True)

df_silver.to_csv(PASTA_SILVER / "silver_itens_contratados.csv", index=False)
df_resultados_invalidos.to_csv(PASTA_SILVER / "silver_resultados_invalidos.csv", index=False)

print("\n--- EXPORTAÇÃO DA CAMADA SILVER CONCLUÍDA ---")
print(f"Arquivo principal salvo em: {PASTA_SILVER / 'silver_itens_contratados.csv'}")
print(f"Arquivo auditoria salvo em: {PASTA_SILVER / 'silver_resultados_invalidos.csv'}")