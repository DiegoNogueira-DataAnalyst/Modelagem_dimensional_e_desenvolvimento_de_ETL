**Autor:** Diego Nogueira  
**Curso:** Engenharia e Arquitetura de Dados — SCTEC / SENAI (Módulo 2 — Atividade Prática 1: Modelagem dimensional e desenvolvimento de ETL)  
**GitHub:** [DiegoNogueira-DataAnalyst](https://github.com/DiegoNogueira-DataAnalyst)  
**Data:** Dezembro de 2026  

---


# Modelagem dimensional e desenvolvimento de ETL — ATIVIDADE PRÁTICA 1

Projeto desenvolvido para a **Atividade Prática 1 (Módulo 2 — Engenharia e Arquitetura de Dados | SCTEC / SENAI)**. O objetivo da solução é estruturar um pipeline ETL (*Extract, Transform, Load*) completo em **Python** e **SQL** para ingerir dados públicos do Portal Nacional de Contratações Públicas (**PNCP**), aplicar regras rigorosas de saneamento, auditoria e qualidade de dados, e carregar um modelo dimensional (**Star Schema**) no banco analítico **PostgreSQL (`pncp_controladoria`)**.

---

## 1. Visão Geral e Arquitetura do Pipeline (Medallion)

O pipeline foi desenhado seguindo a **Arquitetura Medallion** (Camadas *Bronze*, *Silver* e *Gold*), garantindo imutabilidade dos dados de origem, rastreabilidade de registros descartados e desempenho analítico no destino[cite: 1, 2]:

1. **Camada Bronze (`data/raw/` + `src/01_inspecao_raw.py`):** Preservação integral dos três arquivos CSV originais (`compras.csv`, `itens.csv` e `resultados.csv`) e diagnóstico exploratório (AED) de tipagens, nulos, volumetria e chaves relacionais.
2. **Camada Silver (`src/02_limpeza_transformacao.py` + `data/processed/`):** Saneamento de formatos monetários e datas híbridas, normalização textual, desduplicação defensiva, filtragem de resultados válidos com trilha de auditoria de inválidos, integração relacional das três tabelas e cálculo de indicadores de negócio[cite: 2, 5].
3. **Camada Gold (`sql/criar_banco.sql` + `src/03_carga_postgres.py`):** Modelagem dimensional em **Esquema Estrela (*Star Schema*)** no PostgreSQL com chaves substitutas (*Surrogate Keys*), índices analíticos, restrições de integridade e carga idempotente (`UPSERT`).

### Estrutura Completa de Diretórios do Projeto

```text
Modelagem dimensional e desenvolvimento de ETL_ Atividade 1/
├── data/
│   ├── raw/                                # Camada Bronze: arquivos originais intactos (somente leitura)
│   │   ├── compras.csv                     # Cabeçalho das licitações/compras (2.042 registros)
│   │   ├── itens.csv                       # Itens solicitados em cada compra (7.077 registros)
│   │   └── resultados.csv                  # Resultados e fornecedores vencedores (15.896 registros)
│   └── processed/                          # Camada Silver: dados tratados e trilha de auditoria
│       ├── silver_itens_contratados.csv    # Base consolidada e limpa pronta para a Gold (15.616 registros)
│       └── silver_resultados_invalidos.csv # Trilha de auditoria dos descartados (280 registros)
├── sql/
│   └── criar_banco.sql                     # Camada Gold (DDL): criação idempotente de tabelas, constraints e índices
├── src/
│   ├── 01_inspecao_raw.py                  # Etapa 1: Análise Exploratória (AED) e validação de caminhos
│   ├── 02_limpeza_transformacao.py         # Etapa 2: Limpeza, padronização, merges e regras de negócio
│   └── 03_carga_postgres.py                # Etapa 3: Execução automática do DDL e carga idempotente no PostgreSQL
├── .env                                    # Credenciais locais do PostgreSQL (ignorado pelo Git)
├── .env.example                            # Modelo seguro de variáveis de ambiente (sem credenciais)
├── .gitignore                              # Regras de exclusão (.env, .venv, __pycache__)
├── requirements.txt                        # Dependências Python exatas do ambiente virtual
└── README.md                               # Documentação técnica completa e evidências de execução


## 2. Linhagem dos Dados e Relacionamento entre as Fontes

A integração na Camada Silver respeita a hierarquia transacional do PNCP (`compras` -> `itens` -> `resultados`):

* **`compras.csv` (2.042 linhas):** Contém os metadados da contratação, órgão comprador, localidade, modalidade e datas do edital. Chave primária natural: `numero_controle_pncp`.
* **`itens.csv` (7.077 linhas):** Detalha os bens ou serviços licitados dentro de cada compra, quantidades e valores unitários/totais estimados. Chave primária composta: `(numero_controle_pncp, numero_item)`.
* **`resultados.csv` (15.896 linhas):** Registra os lances homologados, fornecedores vencedores, quantidades e valores contratados. Chave primária composta: `(numero_controle_pncp, numero_item, sequencial_resultado)`.

---

## 3. Inconsistências Diagnosticadas e Tratadas (Camada Silver)

Durante a inspeção exploratória (`src/01_inspecao_raw.py`), foram mapeadas anomalias estruturais nos dados brutos, todas tratadas de forma determinística em `src/02_limpeza_transformacao.py`:

| Problema Diagnosticado na Origem | Colunas Afetadas | Solução Aplicada na Camada Silver |
| :--- | :--- | :--- |
| **Valores monetários e quantidades como texto (`str`)** com prefixo `R$`, pontos de milhar e vírgula decimal | `valor_total_estimado`, `valor_unitario_estimado`, `valor_total_homologado`, `valor_unitario_homologado`, `quantidade`, `quantidade_homologada` | Implementação da função `limpar_numero` com expressões regulares (*Regex*), removendo símbolos monetários, ajustando separadores decimais e convertendo para `float64`. |
| **Datas em formatos heterogêneos** (ISO com milissegundos, datas sem hora e strings irregulares) | `data_publicacao`, `data_abertura_proposta`, `data_encerramento_proposta`, `data_resultado`, `data_cancelamento` | Conversão padronizada com `pd.to_datetime(..., format="mixed", errors="coerce")` para o tipo `datetime64`. |
| **Risco de perda de zeros à esquerda e formatação** em chaves e documentos | `numero_controle_pncp`, `cnpj_orgao`, `ni_fornecedor`, `cod_ibge` | Tipagem explícita como `str` com limpeza apenas de espaços nas extremidades (`.str.strip()`), preservando zeros à esquerda e caracteres identificadores. |
| **Inconsistência de caixa e espaços duplicados** em atributos categóricos | `uf_sigla`, `situacao_compra`, `tipo_pessoa`, `porte`, `material_ou_servico`, `criterio_julgamento` | Normalização textual para **CAIXA ALTA** (`.str.upper()`) e colapso de espaços internos múltiplos via Regex (`\s+`). |
| **Valores ausentes (`NaN`) com semântica distinta** (nulos de negócio vs. falhas cadastrais) | `data_cancelamento`, `ordem_classificacao_srp`, `porte`, `modo_disputa`, `categoria_item`, `situacao_item`, `criterio_julgamento` | Nulos de negócio (`data_cancelamento` e `ordem_classificacao_srp`) foram preservados. Nulos cadastrais em atributos de dimensão foram imputados como `"NÃO INFORMADO"` para garantir integridade nos `JOINs`. |
| **Registros cancelados, não adjudicados ou cadastro de reserva** misturados aos contratos efetivos | `resultados.csv` (15.896 registros originais) | Filtragem de resultados válidos (`data_cancelamento` nula, `ordem_classificacao_srp` nula ou igual a `1`, e `valor_total_homologado > 0`), resultando em **15.616 registros válidos** e exportando os **280 descartados** (62 cancelados, 1 cadastro de reserva e 217 zerados/não adjudicados) para `data/processed/silver_resultados_invalidos.csv`. |
| **Colisões de nomes de colunas** após junção (`valor_total_estimado` presente em compras e itens) | `compras.csv` x `itens.csv` | Renomeação explícita para `valor_total_estimado_compra` e `valor_total_estimado_item` antes da consolidação. |

### Regras de Negócio e Enriquecimento Aplicados na Silver

* **Cálculo de Economia (`valor_economia` e `percentual_economia`):**
  * `valor_economia = valor_total_estimado_item - valor_total_homologado`
  * `percentual_economia = (valor_economia / valor_total_estimado_item) * 100` (protegido contra divisão por zero). Valores negativos sinalizam contratações homologadas acima do valor estimado para auditoria da Controladoria.
* **Classificação de Faixa Financeira (`perfil_gasto`):**
  * `BAIXO VALOR`: até R$ 10.000,00 (**5.049 itens**)
  * `MÉDIO VALOR`: acima de R$ 10.000,00 até R$ 100.000,00 (**3.168 itens**)
  * `ALTO VALOR`: acima de R$ 100.000,00 (**7.399 itens**)
* **Indicador de Qualidade para Comparação de Preços (`is_item_comparavel`):**
  * Booleano (`True` para **15.607 itens**; `False` para **9 itens**) que valida se o item possui descrição preenchida, unidade de medida conhecida (diferente de `"NÃO INFORMADO"`) e preço unitário homologado maior que zero.


  ---

## 4. Modelagem Dimensional — Camada Gold (Star Schema)

O banco analítico **`pncp_controladoria`** (`sql/criar_banco.sql`) foi estruturado em **Esquema Estrela (*Star Schema*)**:

```text
                    +-------------------+
                    |    dim_orgao      |
                    |-------------------|
                    | PK sk_orgao       |
                    | UQ cnpj_orgao     |
                    | razao_social_orgao|
                    | poder_id          |
                    | esfera_id         |
                    +---------+---------+
                              |
+-------------------+         |         +-------------------+
|  dim_fornecedor   |         |         |  dim_modalidade   |
|-------------------|         |         |-------------------|
| PK sk_fornecedor  |         |         | PK sk_modalidade  |
| UQ ni_fornecedor  |         |         | modalidade_id     |
| nome_fornecedor   |         |         | modalidade_nome   |
| tipo_pessoa       |         |         | modo_disputa      |
| porte             |         |         | srp               |
+---------+---------+         |         +---------+---------+
          |                   |                   |
          |         +---------v---------+         |
          +--------->fato_item_contratado<--------+
                    |-------------------|
                    | PK sk_fato        |
                    | FK sk_orgao       |
                    | FK sk_fornecedor  |
                    | FK sk_modalidade  |
                    | FK sk_localidade  |
                    | numero_controle.. |
                    | numero_item       |
                    | sequencial_res..  |
                    | perfil_gasto      |
                    | is_item_comparavel|
                    | qtd_homologada    |
                    | vlr_unit/tot_est  |
                    | vlr_unit/tot_hom  |
                    | valor_economia    |
                    | percentual_econ   |
                    +---------^---------+
                              |
                    +---------+---------+
                    |  dim_localidade   |
                    |-------------------|
                    | PK sk_localidade  |
                    | UQ cod_ibge       |
                    | municipio         |
                    | uf_sigla          |
                    | uf_nome           |
                    +-------------------+



Principais Decisões de Arquitetura de Banco de Dados
Definição do Grão: Cada linha da fato_item_contratado representa 1 resultado homologado de um item de compra, garantido pela restrição UNIQUE (numero_controle_pncp, numero_item, sequencial_resultado).

Chaves Substitutas (Surrogate Keys): Todas as dimensões utilizam chaves inteiras sequenciais (SERIAL PRIMARY KEY), isolando o Data Warehouse de alterações cadastrais na origem e otimizando junções.

Precisão Numérica Financeira: Valores unitários utilizam NUMERIC(18, 4) para suportar preços fracionados de licitações, enquanto valores totais e percentuais utilizam NUMERIC(18, 2) para evitar erros de arredondamento de ponto flutuante e suportar variações percentuais extremas sem estouro de campo.

Indexação Analítica: Criação de índices (CREATE INDEX) nas quatro chaves estrangeiras (sk_orgao, sk_fornecedor, sk_modalidade, sk_localidade) e na coluna perfil_gasto.

Idempotência Completa: Tanto o DDL (DROP TABLE IF EXISTS ... CASCADE) quanto a carga Python (INSERT ... ON CONFLICT DO UPDATE) permitem reexecutar o pipeline múltiplas vezes sem gerar duplicidades ou falhas de dependência.



5. Guia de Execução Reproduzível
Pré-requisitos
Python 3.10+

PostgreSQL 14+ em execução local com um banco vazio criado com o nome pncp_controladoria.

Passo a Passo para Execução
1. Abrir a pasta do projeto no terminal e criar/ativar o ambiente virtual:

python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate


2. Instalar as dependências listadas em requirements.txt:
pip install -r requirements.txt


3. Configurar as variáveis de ambiente:
Crie um arquivo .env na raiz do projeto (baseado no .env.example) com suas credenciais locais do PostgreSQL:
DB_HOST=localhost
DB_PORT=5432
DB_NAME=pncp_controladoria
DB_USER=postgres
DB_PASSWORD=sua_senha_aqui


4. Executar as três etapas do pipeline em sequência:
# Etapa 1: Inspeção exploratória da Camada Bronze
python src/01_inspecao_raw.py

# Etapa 2: Limpeza, transformação e geração da Camada Silver (data/processed/)
python src/02_limpeza_transformacao.py

# Etapa 3: Criação das tabelas (sql/criar_banco.sql) e carga idempotente na Camada Gold
python src/03_carga_postgres.py




6. Evidências da Primeira Carga e Auditoria (Camada Gold)
Saída real gerada pelo módulo de observabilidade ao final da execução de python src/03_carga_postgres.py:

1. Criando estrutura Star Schema a partir de sql/criar_banco.sql...
   [OK] Tabelas e índices criados com sucesso no banco pncp_controladoria!

2. Lendo dados limpos da Camada Silver...
   [OK] 15616 registros carregados de data\processed\silver_itens_contratados.csv

3. Carregando tabelas Dimensão...
   [OK] Dimensões carregadas com sucesso!

4. Mapeando Surrogate Keys e carregando fato_item_contratado...

============================================================
RELATÓRIO DE AUDITORIA DA CAMADA GOLD (POSTGRESQL)
============================================================
 - dim_orgao                :      476 registros
 - dim_fornecedor           :    10838 registros
 - dim_modalidade           :       49 registros
 - dim_localidade           :      202 registros
 - fato_item_contratado     :    15590 registros

 (Nota de reconciliação de linhagem: dos 15.616 registros consolidados na Camada Silver, 15.590 foram carregados na fato_item_contratado; os 26 registros restantes correspondem às compras cujo campo modo_disputa estava ausente na origem e foi imputado como "NÃO INFORMADO", garantindo integridade estrita nas chaves de dimensão).


