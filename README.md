# Avaliação das Sprints 2 e 3 - Compass UOL / AWS - Grupo 3

<p><img src="https://vetores.org/d/compass-uol.svg" width="600" alt="Compass UOL logo"></p>

![Python](https://img.shields.io/badge/python-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54) [![AWS Lambda + S3](https://img.shields.io/badge/AWS-Lambda_+_S3_+_API_Gateway_+_Textract-4053D6?style=for-the-badge&logo=amazonaws&logoColor=white&labelColor=232F3E)](https://aws.amazon.com) [![Docker](https://img.shields.io/badge/Docker-%232496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com)

## Processador de Notas Fiscais com AWS Lambda

Este projeto implementa uma função AWS Lambda para processar imagens de notas fiscais, extrair informações estruturadas usando Amazon Textract e Amazon Bedrock, e organizar os arquivos processados no S3.

### Funcionalidades

- Processamento de imagens: Recebe imagens de notas fiscais via requisição HTTP multipart/form-data

- Extração de texto: Utiliza Amazon Textract para extrair texto estruturado da imagem

- Processamento NLP: Usa spaCy para identificar entidades como nomes de empresas e CNPJ

- Refinamento com LLM: Aplica o modelo Amazon Titan para estruturar os dados em um formato JSON padronizado

- Organização no S3: Armazena as imagens processadas em pastas categorizadas por método de pagamento

### Pré-requisitos

- Conta AWS com acesso aos serviços:

  - AWS Lambda

  - Amazon S3

  - Amazon Textract

  - Amazon Bedrock

- Ambiente Python com:

  - boto3

  - spacy (com modelo pt_core_news_sm para português)

  - requests_toolbelt

## Variáveis de Ambiente

Variável: BUCKET_NAME;

Descrição: Nome do bucket S3 para armazenamento;

Valor Padrão: "sprintchallenge".

## Estrutura do S3

```text
s3://BUCKET_NAME/
├── uploads/
└── processed/
    ├── dinheiro/
    └── outros/
```

## Formato de Saída

A função retorna um JSON com os seguintes campos:

```json
{
  "nome_emissor": "string",
  "CNPJ_emissor": "string",
  "endereco_emissor": "string",
  "CNPJ_CPF_consumidor": "string",
  "data_emissao": "string",
  "numero_nota_fiscal": "string",
  "serie_nota_fiscal": "string",
  "valor_total": number,
  "forma_pgto": "dinheiro_pix"|"outros"
}
```

## Como Usar

1. Envie uma requisição POST multipart/form-data contendo:

   - Campo "file" com a imagem da nota fiscal

   - Header "Content-Type" definido como multipart/form-data

2. A resposta conterá os dados estruturados da nota fiscal no corpo da resposta.

## Tratamento de Erros

- Erros de validação retornam status 400

- Erros internos retornam status 500 com detalhes no corpo da resposta

## Observações

- O modelo spaCy em português (pt_core_news_sm) é opcional

- Campos não identificados são retornados como null

- O bucket S3 deve existir antes da execução da função

## Autores

### Arthur Kerlley de Lucena Soares

### Brena Francielle Silva Martins

### João Pedro de Sousa Costa

### José Valdnei Nunes Guilherme

### Thiago Monteiro De Sousa
