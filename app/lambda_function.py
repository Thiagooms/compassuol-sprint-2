import json
import boto3
import base64
import os
import re
import spacy
from datetime import datetime
from requests_toolbelt.multipart import decoder

try:
    nlp = spacy.load("pt_core_news_sm")
except OSError:
    nlp = None

s3_client = boto3.client("s3")
textract_client = boto3.client("textract")
bedrock_client = boto3.client("bedrock-runtime", region_name="us-east-1") 

BUCKET_NAME = os.environ.get("BUCKET_NAME", "sprintchallenge")

def lambda_handler(event, context):

    try:
        file_content = _get_image_from_event(event)
        
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        original_filename = f"nota_{timestamp}.jpg"
        original_key = f"uploads/{original_filename}"
        
        s3_client.put_object(
            Bucket=BUCKET_NAME,
            Key=original_key,
            Body=file_content,
            ContentType="image/jpeg"
        )

        textract_response = textract_client.analyze_expense(
            Document={'S3Object': {'Bucket': BUCKET_NAME, 'Name': original_key}}
        )
        extracted_data = _parse_with_nlp(textract_response)
        final_json_data = _refine_with_llm(extracted_data)
        payment_method = final_json_data.get("forma_pagamento", "outros").lower()
        _move_processed_file(BUCKET_NAME, original_key, original_filename, payment_method)

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(final_json_data, ensure_ascii=False)
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": f"Ocorreu um erro interno: {str(e)}"})
        }

def _get_image_from_event(event):
    content_type = event['headers'].get('Content-Type') or event['headers'].get('content-type')
    
    if not content_type:
        raise ValueError("Header 'Content-Type' não encontrado.")

    body = event.get("body", "")
    if event.get("isBase64Encoded", False):
        body = base64.b64decode(body)
    else:
        body = body.encode('utf-8')

    multipart_data = decoder.MultipartDecoder(body, content_type)

    for part in multipart_data.parts:
        disposition = part.headers.get(b'Content-Disposition', b'').decode('utf-8')
        if 'form-data; name="file"' in disposition:
            return part.content
            
    raise ValueError("Parte do arquivo ('file') não encontrada no corpo multipart/form-data.")

def _parse_with_nlp(response):
    data = {}

    for doc in response.get('ExpenseDocuments', []):
        for field in doc.get('SummaryFields', []):
            field_type = field.get('Type', {}).get('Text')
            field_value = field.get('ValueDetection', {}).get('Text')
            if field_type and field_value:
                key = field_type.lower().replace(' ', '_')
                data[key] = field_value

    blocks = response.get('Blocks', []) 
    raw_text = " ".join([block.get('Text', '') for block in blocks if block.get('BlockType') == 'LINE'])
    data['raw_text'] = raw_text

    if 'cnpj' not in data:
        cnpj_match = re.search(r'(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})', raw_text)
        if cnpj_match:
            data['cnpj'] = cnpj_match.group(0)

    if nlp and 'vendor_name' not in data:
        doc = nlp(raw_text)
        for ent in doc.ents:
            if ent.label_ in ["ORG", "PER"]:
                data['vendor_name_nlp'] = ent.text
                break
    
    return data


def _refine_with_llm(extracted_data):
    LLM_MODEL_ID_TITAN = "amazon.titan-text-express-v1"

    prompt_data = {k: v for k, v in extracted_data.items() if k != 'raw_text'}
    
    prompt = f"""
    A partir dos dados extraídos de uma nota fiscal, sua tarefa é preencher uma estrutura JSON com os seguintes campos EXATOS: "nome_emissor", "CNPJ_emissor", "endereco_emissor", "CNPJ_CPF_consumidor", "data_emissao", "numero_nota_fiscal", "serie_nota_fiscal", "valor_total", "forma_pgto".

    REGRAS:
    1. Para qualquer campo não identificado, o valor DEVE ser 'null'.
    2. O "valor_total" deve ser um número (float).
    3. O "forma_pgto" deve ser "dinheiro_pix" ou "outros".

    Dados extraídos para sua análise:
    {json.dumps(prompt_data, ensure_ascii=False)}

    Texto bruto completo para referência:
    ---
    {extracted_data.get('raw_text', '')}
    ---

    Retorne APENAS o objeto JSON final.
    """

    body = json.dumps({
        "inputText": prompt,
        "textGenerationConfig": { "maxTokenCount": 2048, "temperature": 0.1, "topP": 1 }
    })

    response = bedrock_client.invoke_model(body=body, modelId=LLM_MODEL_ID_TITAN)
    response_body = json.loads(response.get('body').read())
    
    full_response_text = response_body.get('results')[0].get('outputText').strip()
    print(f"DEBUG: Resposta completa do LLM: {full_response_text}")

    json_match = re.search(r"\{.*\}", full_response_text, re.DOTALL)
    
    if json_match:
        json_string = json_match.group(0)
        llm_json_data = json.loads(json_string)

        required_keys = [
            "nome_emissor", "CNPJ_emissor", "endereco_emissor", "CNPJ_CPF_consumidor",
            "data_emissao", "numero_nota_fiscal", "serie_nota_fiscal", "valor_total", "forma_pgto"
        ]
        
        final_response = {key: llm_json_data.get(key) for key in required_keys}
        
        pagamento = final_response.get("forma_pgto", "outros")
        if pagamento and any(term in str(pagamento).lower() for term in ["dinheiro", "pix"]):
             final_response["forma_pgto"] = "dinheiro_pix"
        else:
             final_response["forma_pgto"] = "outros"

        return final_response
    else:
        print("DEBUG: Nenhum bloco JSON válido foi encontrado na resposta do LLM.")
        raise ValueError("Não foi possível extrair um JSON da resposta do LLM.")


def _move_processed_file(bucket, source_key, filename, payment_method):
    destination_folder = "outros"
    if payment_method and any(term in payment_method.lower() for term in ["dinheiro", "pix"]):
        destination_folder = "dinheiro"
    
    destination_key = f"processed/{destination_folder}/{filename}"
    
    s3_client.copy_object(
        Bucket=bucket,
        CopySource={'Bucket': bucket, 'Key': source_key},
        Key=destination_key
    )
    s3_client.delete_object(Bucket=bucket, Key=source_key)
