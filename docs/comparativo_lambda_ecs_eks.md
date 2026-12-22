# Comparativo: Lambda × ECS × EKS

---

## O que é cada um

**Lambda**
Serviço de execução de código sem servidor (serverless).
Você sobe o código, a AWS cuida de tudo o mais.
O código só roda quando uma requisição chega.

**ECS — Elastic Container Service**
Serviço de execução de containers da AWS.
Você empacota seu código em um container Docker e a AWS mantém ele rodando.
Mais controle, mais configuração, sempre disponível.

**EKS — Elastic Kubernetes Service**
Serviço de orquestração de múltiplos containers usando Kubernetes.
Para quando você tem dezenas de serviços diferentes rodando ao mesmo tempo
e precisa de um sistema sofisticado gerenciando tudo.

---

## Tabela resumida

| | Lambda | ECS (Elastic Container Service) | EKS (Elastic Kubernetes Service) |
|---|---|---|---|
| **Analogia** | Freelancer | CLT em prédio alugado | CLT em prédio próprio |
| **Cold start** | Sim (~1–3s) | Não | Não |
| **Custo parado** | Zero | ~US$ 30–50/mês | ~US$ 150/mês |
| **Complexidade** | Baixa | Média | Alta |
| **Tempo máximo** | 15 minutos | Sem limite | Sem limite |
| **Quem cuida do servidor** | AWS | AWS (Fargate) | Você |

---

## O que significa cada linha

---

### Analogia

**Lambda — Freelancer**
Só aparece quando tem pedido. Quando a requisição chega, ele é "contratado" na hora,
atende, e vai embora. Você não paga nada quando não está sendo usado.

**ECS (Elastic Container Service) — CLT em prédio alugado**
O serviço fica de plantão o dia inteiro, dentro de um container que você configurou.
O "prédio" (servidor) é alugado da AWS — você não precisa se preocupar com a máquina,
só com o que roda dentro dela.

**EKS (Elastic Kubernetes Service) — CLT em prédio próprio**
Igual ao ECS, mas o prédio é gerenciado pelo Kubernetes — um sistema que orquestra
dezenas ou centenas de containers ao mesmo tempo. Você é responsável por configurar
e manter esse sistema.

---

### Cold start

É o tempo que o serviço demora para "acordar" na primeira chamada depois de um período ocioso.

**Lambda:** tem cold start de 1–3 segundos porque o container precisa ser criado do zero.
Para o agente de câmbio, isso significa que a primeira pergunta após um período de silêncio
pode demorar um pouco mais que as seguintes.

**ECS (Elastic Container Service) e EKS (Elastic Kubernetes Service):**
o container já está rodando 24/7, então a resposta começa imediatamente. Sem espera.

---

### Custo parado

É quanto você paga mesmo sem nenhuma requisição chegando.

**Lambda:** zero. Você só paga por milissegundo de execução.
Se ninguém usar o agente por uma semana, a conta é R$ 0,00.

**ECS (Elastic Container Service):** ~US$ 30–50/mês porque o container fica ligado o tempo todo,
esperando requisições mesmo quando não há nenhuma.

**EKS (Elastic Kubernetes Service):** ~US$ 150/mês só para o cluster Kubernetes existir,
sem nada rodando dentro.

---

### Complexidade

**Lambda:** você escreve o código e faz o deploy. A AWS cuida de tudo o mais.

**ECS (Elastic Container Service):** você precisa configurar o container (Dockerfile),
as regras de escalabilidade e as permissões de rede. Mais trabalho, mais controle.

**EKS (Elastic Kubernetes Service):** você configura tudo do ECS mais o próprio Kubernetes —
um sistema complexo que normalmente exige um engenheiro de DevOps dedicado.

---

### Tempo máximo de execução

É o quanto tempo o serviço aguenta processar uma única requisição antes de cancelar.

**Lambda:** 15 minutos. Para o agente de câmbio, a query mais lenta levou 23 segundos —
bem dentro do limite.

**ECS (Elastic Container Service) e EKS (Elastic Kubernetes Service):** sem limite.
O container processa por horas se necessário.
Necessário quando o processamento é muito longo (ex: analisar centenas de documentos).

---

### Quem cuida do servidor

**Lambda:** a AWS cuida de tudo — atualização do sistema operacional, segurança,
escalabilidade automática. Você não vê nem sabe qual máquina está rodando seu código.

**ECS (Elastic Container Service) com Fargate:** a AWS ainda cuida do servidor físico,
mas você define o container (quantos CPUs, quanta memória, qual imagem Docker).

**EKS (Elastic Kubernetes Service):** você é responsável pelo cluster Kubernetes.
A AWS fornece a máquina, mas configurar, atualizar e monitorar o Kubernetes é sua responsabilidade.

---

## Por que o agente de câmbio usa Lambda

1. O agente responde em segundos — bem dentro dos 15 minutos de limite
2. Não recebe requisições o dia todo — com ECS pagaria 24/7 por um serviço ocioso
3. Custo total foi menor que US$ 0,10
4. Zero configuração de servidor — foco total no código do agente
