
-- MODELO DIMENSIONAL (STAR SCHEMA) - BANCO: pncp_controladoria


-- Remove as tabelas existentes na ordem inversa de independência para permitir reexecução limpa


DROP TABLE IF EXISTS fato_item_contratado CASCADE;
DROP TABLE IF EXISTS dim_orgao CASCADE;
DROP TABLE IF EXISTS dim_fornecedor CASCADE;
DROP TABLE IF EXISTS dim_modalidade CASCADE;
DROP TABLE IF EXISTS dim_localidade CASCADE;


-- 1- DIMENSÃO ORGÃO

CREATE TABLE dim_orgao (
    sk_orgao SERIAL PRIMARY KEY,
    cnpj_orgao VARCHAR (20) NOT NULL UNIQUE,
    razao_social_orgao VARCHAR (255) NOT NULL,
    poder_id VARCHAR(10),
    esfera_id VARCHAR(10)
);



-- 2- DIMENSÃO FORNECEDOR

CREATE TABLE dim_fornecedor (
    sk_fornecedor SERIAL PRIMARY KEY,
    ni_fornecedor VARCHAR(25) NOT NULL UNIQUE,
    nome_fornecedor VARCHAR (255) NOT NULL,
    tipo_pessoa VARCHAR (10),
    porte VARCHAR (50) NOT NULL
);


-- 3. DIMENSÃO MODALIDADE

CREATE TABLE dim_modalidade (
    sk_modalidade SERIAL PRIMARY KEY,
    modalidade_id INTEGER NOT NULL,
    modalidade_nome VARCHAR (120) NOT NULL,
    modo_disputa VARCHAR (60) NOT NULL,
    srp BOOLEAN NOT NULL,
    CONSTRAINT uq_modalidade_disputa_srp UNIQUE ( modalidade_id, modo_disputa, srp)
);



-- 4. DIMENSÃO LOCALIDADE

CREATE TABLE dim_localidade (
    sk_localidade SERIAL PRIMARY KEY,
    cod_ibge VARCHAR (15) NOT NULL UNIQUE,
    municipio VARCHAR (150) NOT NULL,
    uf_sigla CHAR(2) NOT NULL,
    uf_nome VARCHAR(50) NOT NULL
);


-- 5. TABELA FATO: ITEM CONTRATADO

CREATE TABLE fato_item_contratado (
    sk_fato SERIAL PRIMARY KEY,
    -- chaves estrangeiras para as dimensões
    sk_orgao INTEGER NOT NULL REFERENCES dim_orgao(sk_orgao),
    sk_fornecedor INTEGER NOT NULL REFERENCES dim_fornecedor(sk_fornecedor),
    sk_modalidade INTEGER NOT NULL REFERENCES dim_modalidade(sk_modalidade),
    sk_localidade INTEGER NOT NULL REFERENCES dim_localidade(sk_localidade),


    -- Chaves naturais / degeneradas rastreabilidade e unicidade do grão.
    numero_controle_pncp VARCHAR(50) NOT NULL,
    numero_item INTEGER NOT NULL,
    sequencial_resultado INTEGER NOT NULL,
    ano_compra INTEGER NOT NULL,


    -- Atributos descritivos e classificações do item/compra
    descricao_item TEXT NOT NULL,
    material_ou_servico VARCHAR (30),
    categoria_item VARCHAR(100),
    unidade_medida VARCHAR(60),
    criterio_julgamento VARCHAR(100),
    situacao_compra VARCHAR(80),
    perfil_gasto VARCHAR(20) NOT NULL,
    is_item_comparavel BOOLEAN NOT NULL,


    -- Datas do processo
    data_publicacao TIMESTAMP,
    data_resultado TIMESTAMP,



    -- Métricas quantitativas e financeiras
    quantidade_homologada NUMERIC(18,4) NOT NULL,
    valor_unitario_estimado NUMERIC(18,4),
    valor_total_estimado NUMERIC(18, 2),
    valor_unitario_homologado NUMERIC(18, 4) NOT NULL,
    valor_total_homologado NUMERIC(18, 2) NOT NULL,
    valor_economia NUMERIC(18, 2),
    percentual_economia NUMERIC(18, 2),




    -- Garante unicidade do grão ( 1 resultado homologado por item de compra)
    CONSTRAINT uq_grao_item_contratado UNIQUE (numero_controle_pncp, numero_item, sequencial_resultado)
);



-- Indices nas chaves estrangeiras e colunas de filtros para acelerar consultas analíticas

CREATE INDEX idx_fato_orgao ON fato_item_contratado(sk_orgao);
CREATE INDEX idx_fato_fornecedor ON fato_item_contratado(sk_fornecedor);
CREATE INDEX idx_fato_modalidade ON fato_item_contratado(sk_modalidade);
CREATE INDEX idx_fato_localidade ON fato_item_contratado(sk_localidade);
CREATE INDEX idx_fato_perfil_gasto ON fato_item_contratado(perfil_gasto);