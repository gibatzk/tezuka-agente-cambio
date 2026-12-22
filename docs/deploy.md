# Deploy na AWS

Guia genérico para publicar o agente em **sua própria conta AWS**. Nenhum recurso, endpoint ou segredo faz parte deste repositório.

## Pré-requisitos

- Conta AWS com **Amazon Bedrock** habilitado: Claude Haiku e Titan Text Embeddings V2.
- Um usuário/role IAM com permissão para CloudFormation, Lambda, S3, IAM e Bedrock. Prefira IAM Identity Center a chaves de longa duração; nunca use o usuário root.
- AWS CLI v2 configurado com um perfil nomeado: `aws configure --profile <seu-perfil>`.
- **Orçamento antes de tudo:** crie um AWS Budget com alertas (por exemplo US$ 20 / 50 / 100).

## Ordem dos stacks

Use a mesma região do Lambda e do bucket. Escolha o nome do bucket (único global).

1. **Bucket** — `infra/template.yaml` (usa transformação SAM, então precisa de `CAPABILITY_AUTO_EXPAND`)
   ```bash
   aws cloudformation create-stack --stack-name <prefixo>-base \
     --template-body file://infra/template.yaml \
     --capabilities CAPABILITY_AUTO_EXPAND --profile <seu-perfil> --region <regiao>
   ```
2. **Pacotes das Lambdas** — gere os `.zip` com as dependências para Linux (Python 3.13) e envie para `s3://<bucket>/lambda/`. Não use o AWS Toolkit do VS Code para isso: ele sobe só os `.py`, sem dependências. Zips grandes: suba por `aws s3 cp` e use `--s3-bucket/--s3-key`.
3. **Ingestão** — `infra/template_f5.yaml`, parâmetro `BucketName`. Depois configure a notificação do bucket para `s3:ObjectCreated:*` com prefixo `normativos/` e sufixo `.pdf` apontando para a Lambda de ingestão.
4. **Agente** — `infra/template_f6f7.yaml`, parâmetros `BucketName` e `SharedSecret` (gere um valor aleatório longo; **não** reutilize nem commite).
5. Envie o PDF para `s3://<bucket>/normativos/`; a ingestão publica o índice em `index/latest/`.

A saída `FunctionUrl` da stack do agente é o endpoint. Teste:

```bash
curl -X POST "$FUNCTION_URL" \
  -H "Content-Type: application/json" -H "x-secret: $API_SHARED_SECRET" \
  -d '{"session_id": "teste-1", "mensagem": "Quais moedas estão disponíveis?"}'
```

## Armadilhas conhecidas

- **Function URL pública** exige as duas permissões: `lambda:InvokeFunctionUrl` **e** `lambda:InvokeFunction`.
- **Perfil de inferência `us.*` do Bedrock** roteia entre regiões: a policy precisa liberar o modelo nas regiões do perfil e o ARN do `inference-profile` **com o ID da conta**.
- **Sessões:** `SESSION_BACKEND=file` com `SESSION_DIR=/tmp/sessions` evita S3 entre regiões; suficiente para demonstração.
- **Policies organizacionais (SCP)** podem bloquear ações; teste cedo.

## Segurança e custo

- O endpoint é público: o `x-secret` é a única barreira. Para exposição real use Cognito/IAM, WAF e limites de taxa.
- Defina **reserved concurrency** baixa na Lambda do agente para limitar gasto em caso de abuso.
- Nunca coloque o segredo em arquivo versionado nem no front público (`web/config.js` fica fora do Git).

## Desmontar

Esvazie o bucket (inclusive versões) e apague as stacks na ordem inversa: agente, ingestão, base. Remova o usuário/chaves IAM que não use mais.
