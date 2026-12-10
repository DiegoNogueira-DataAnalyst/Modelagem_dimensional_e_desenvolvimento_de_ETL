import os
from pathlib import Path
from urllib.parse import quote_plus
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# ==============================================================================
# 1. CONEXÃO COM O POSTGRESQL (VIA VARIÁVEIS DE AMBIENTE .env)
# ==============================================================================
load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = quote_plus(os.getenv("DB_PASSWORD", ""))

url_conexao = f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(url_conexao)

# ==============================================================================
# 2. EXECUÇÃO DO DDL (CRIAÇÃO DAS TABELAS DO STAR SCHEMA)
# ==============================================================================
CAMINHO_SQL = Path("sql") / "criar_banco.sql"
CAMINHO_SILVER = Path("data") / "processed" / "silver_itens_contratados.csv"

print("1. Criando estrutura Star Schema a partir de sql/criar_banco.sql...")
sql_ddl = CAMINHO_SQL.read_text(encoding="utf-8")

with engine.begin() as conn:
    conn.execute(text(sql_ddl))
print("   [OK] Tabelas e índices criados com sucesso no banco pncp_controladoria!")

# ==============================================================================
# 3. LEITURA DA CAMADA SILVER
# ==============================================================================
print("\n2. Lendo dados limpos da Camada Silver...")
df = pd.read_csv(CAMINHO_SILVER, low_memory=False)
# Garante que códigos e identificadores não percam zeros à esquerda
df["cnpj_orgao"] = df["cnpj_orgao"].astype(str).str.strip()
df["ni_fornecedor"] = df["ni_fornecedor"].astype(str).str.strip()
df["cod_ibge"] = df["cod_ibge"].astype(str).str.strip()
print(f"   [OK] {len(df)} registros carregados de {CAMINHO_SILVER}")

# ==============================================================================
# 4. CARGA IDEMPOTENTE DAS DIMENSÕES (UPSERT)
# ==============================================================================
print("\n3. Carregando tabelas Dimensão...")

with engine.begin() as conn:
    # 4.1 DIM_ORGAO
    dim_orgao = (
        df[["cnpj_orgao", "razao_social_orgao", "poder_id", "esfera_id"]]
        .drop_duplicates(subset=["cnpj_orgao"])
        .where(pd.notnull, None)
    )
    sql_orgao = text("""
        INSERT INTO dim_orgao (cnpj_orgao, razao_social_orgao, poder_id, esfera_id)
        VALUES (:cnpj_orgao, :razao_social_orgao, :poder_id, :esfera_id)
        ON CONFLICT (cnpj_orgao) DO UPDATE SET
            razao_social_orgao = EXCLUDED.razao_social_orgao,
            poder_id = EXCLUDED.poder_id,
            esfera_id = EXCLUDED.esfera_id;
    """)
    conn.execute(sql_orgao, dim_orgao.to_dict(orient="records"))

    # 4.2 DIM_FORNECEDOR
    dim_fornecedor = (
        df[["ni_fornecedor", "nome_fornecedor", "tipo_pessoa", "porte"]]
        .drop_duplicates(subset=["ni_fornecedor"])
        .where(pd.notnull, None)
    )
    sql_fornecedor = text("""
        INSERT INTO dim_fornecedor (ni_fornecedor, nome_fornecedor, tipo_pessoa, porte)
        VALUES (:ni_fornecedor, :nome_fornecedor, :tipo_pessoa, :porte)
        ON CONFLICT (ni_fornecedor) DO UPDATE SET
            nome_fornecedor = EXCLUDED.nome_fornecedor,
            tipo_pessoa = EXCLUDED.tipo_pessoa,
            porte = EXCLUDED.porte;
    """)
    conn.execute(sql_fornecedor, dim_fornecedor.to_dict(orient="records"))

    # 4.3 DIM_MODALIDADE
    dim_modalidade = (
        df[["modalidade_id", "modalidade_nome", "modo_disputa", "srp"]]
        .drop_duplicates(subset=["modalidade_id", "modo_disputa", "srp"])
        .where(pd.notnull, None)
    )
    sql_modalidade = text("""
        INSERT INTO dim_modalidade (modalidade_id, modalidade_nome, modo_disputa, srp)
        VALUES (:modalidade_id, :modalidade_nome, :modo_disputa, :srp)
        ON CONFLICT (modalidade_id, modo_disputa, srp) DO UPDATE SET
            modalidade_nome = EXCLUDED.modalidade_nome;
    """)
    conn.execute(sql_modalidade, dim_modalidade.to_dict(orient="records"))

    # 4.4 DIM_LOCALIDADE
    dim_localidade = (
        df[["cod_ibge", "municipio", "uf_sigla", "uf_nome"]]
        .drop_duplicates(subset=["cod_ibge"])
        .where(pd.notnull, None)
    )
    sql_localidade = text("""
        INSERT INTO dim_localidade (cod_ibge, municipio, uf_sigla, uf_nome)
        VALUES (:cod_ibge, :municipio, :uf_sigla, :uf_nome)
        ON CONFLICT (cod_ibge) DO UPDATE SET
            municipio = EXCLUDED.municipio,
            uf_sigla = EXCLUDED.uf_sigla,
            uf_nome = EXCLUDED.uf_nome;
    """)
    conn.execute(sql_localidade, dim_localidade.to_dict(orient="records"))

print("   [OK] Dimensões carregadas com sucesso!")

# ==============================================================================
# 5. RESOLUÇÃO DAS CHAVES SUBSTITUTAS (SKs) E CARGA DA TABELA FATO
# ==============================================================================
print("\n4. Mapeando Surrogate Keys e carregando fato_item_contratado...")

map_orgao = pd.read_sql("SELECT sk_orgao, cnpj_orgao FROM dim_orgao", engine)
map_fornecedor = pd.read_sql("SELECT sk_fornecedor, ni_fornecedor FROM dim_fornecedor", engine)
map_modalidade = pd.read_sql(
    "SELECT sk_modalidade, modalidade_id, modo_disputa, srp FROM dim_modalidade", engine
)
map_localidade = pd.read_sql("SELECT sk_localidade, cod_ibge FROM dim_localidade", engine)

df_fato = (
    df.merge(map_orgao, on="cnpj_orgao", how="inner")
    .merge(map_fornecedor, on="ni_fornecedor", how="inner")
    .merge(map_modalidade, on=["modalidade_id", "modo_disputa", "srp"], how="inner")
    .merge(map_localidade, on="cod_ibge", how="inner")
)

# Ajusta nomes das colunas para baterem 100% com fato_item_contratado
df_fato = df_fato.rename(
    columns={
        "descricao": "descricao_item",
        "valor_total_estimado_item": "valor_total_estimado",
    }
)

colunas_fato = [
    "sk_orgao",
    "sk_fornecedor",
    "sk_modalidade",
    "sk_localidade",
    "numero_controle_pncp",
    "numero_item",
    "sequencial_resultado",
    "ano_compra",
    "descricao_item",
    "material_ou_servico",
    "categoria_item",
    "unidade_medida",
    "criterio_julgamento",
    "situacao_compra",
    "perfil_gasto",
    "is_item_comparavel",
    "data_publicacao",
    "data_resultado",
    "quantidade_homologada",
    "valor_unitario_estimado",
    "valor_total_estimado",
    "valor_unitario_homologado",
    "valor_total_homologado",
    "valor_economia",
    "percentual_economia",
]

# Converte NaN/NaT do Pandas para None (NULL no PostgreSQL)
df_fato_limpo = df_fato[colunas_fato].astype(object).where(pd.notnull(df_fato[colunas_fato]), None)

sql_fato = text("""
    INSERT INTO fato_item_contratado (
        sk_orgao, sk_fornecedor, sk_modalidade, sk_localidade,
        numero_controle_pncp, numero_item, sequencial_resultado, ano_compra,
        descricao_item, material_ou_servico, categoria_item, unidade_medida,
        criterio_julgamento, situacao_compra, perfil_gasto, is_item_comparavel,
        data_publicacao, data_resultado,
        quantidade_homologada, valor_unitario_estimado, valor_total_estimado,
        valor_unitario_homologado, valor_total_homologado, valor_economia, percentual_economia
    )
    VALUES (
        :sk_orgao, :sk_fornecedor, :sk_modalidade, :sk_localidade,
        :numero_controle_pncp, :numero_item, :sequencial_resultado, :ano_compra,
        :descricao_item, :material_ou_servico, :categoria_item, :unidade_medida,
        :criterio_julgamento, :situacao_compra, :perfil_gasto, :is_item_comparavel,
        :data_publicacao, :data_resultado,
        :quantidade_homologada, :valor_unitario_estimado, :valor_total_estimado,
        :valor_unitario_homologado, :valor_total_homologado, :valor_economia, :percentual_economia
    )
    ON CONFLICT (numero_controle_pncp, numero_item, sequencial_resultado) DO UPDATE SET
        valor_total_homologado = EXCLUDED.valor_total_homologado,
        valor_economia = EXCLUDED.valor_economia,
        percentual_economia = EXCLUDED.percentual_economia;
""")

with engine.begin() as conn:
    conn.execute(sql_fato, df_fato_limpo.to_dict(orient="records"))

# ==============================================================================
# 6. AUDITORIA FINAL DA CARGA (OBSERVABILIDADE)
# ==============================================================================
print("\n" + "=" * 60)
print("RELATÓRIO DE AUDITORIA DA CAMADA GOLD (POSTGRESQL)")
print("=" * 60)
tabelas = [
    "dim_orgao",
    "dim_fornecedor",
    "dim_modalidade",
    "dim_localidade",
    "fato_item_contratado",
]

with engine.connect() as conn:
    for tabela in tabelas:
        qtd = conn.execute(text(f"SELECT COUNT(*) FROM {tabela};")).scalar()
        print(f" - {tabela:<25}: {qtd:>8} registros")