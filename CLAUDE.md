# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Estado atual

O repositório ainda **não tem código**: só a especificação `docs/Demo-agente-whatsapp-spec-2026-12.md` (fonte da verdade do que construir, em português) e `graphify-out/` (grafo de conhecimento do material do MBA, não do código). Não há build, lint nem testes ainda. Quando o código existir, atualize este arquivo com os comandos reais.

## O que é

Demo de 1 a 2 minutos de um agente de atendimento por chat, para um vídeo de proposta no Upwork. Cenário fictício "Barber House Demo". O agente: responde por RAG, agenda de verdade num sistema de teste, transfere para humano (reembolso, reclamação) com resumo, e tem 10 evals rodados antes de cada versão.

## Arquitetura planejada (seção 4 da spec)

- Python, agente LangChain com chamada de ferramentas (sem LangGraph), Claude pela API da Anthropic (`ANTHROPIC_API_KEY` em `.env`, nunca no código).
- Servidor MCP em Python com 4 ferramentas: `get_free_slots`, `book_appointment` (nunca dois no mesmo horário), `cancel_appointment` (regra das 2 horas), `handoff_to_human(reason, summary)`.
- RAG em pgvector (PostgreSQL em Docker local); agenda no mesmo Postgres ou SQLite.
- Canal é um **simulador de chat** (página web ou terminal), não WhatsApp. Painel da equipe mostra o resumo da transferência.
- Evals em pytest: conversas roteirizadas, relógio fixo, temperatura baixa, saída só "passou / não passou" **sem contar casos**. Os 10 casos estão na seção 5 da spec.
- Só local: sem nuvem, sem AgentCore, sem LangSmith, Langfuse, CrewAI nem fine-tuning.

## Regras que não podem ser quebradas

- Só dados inventados. Nada de código, prompt, dado ou nome de cliente real (Yeda Health, Smart Fit Nutri etc.): construir do zero.
- O fluxo de 5 a 6 mensagens da seção 3 deve dar o mesmo resultado em 3 execuções seguidas antes de gravar.
- O caso de eval 8 é teste de guardrail do demo, não "proteção contra prompt injection".
- Não citar a versão do modelo Claude no vídeo nem nas propostas.
- Nenhuma chave, token ou ID de conta visível na tela da gravação.

## Convenções

- Respostas ao usuário em português; textos do agente e do vídeo em inglês ("demo with fictional data").
- Sem linhas de atribuição ao Claude Code em commits ou descrições de MR/PR.
- Para perguntas sobre o conteúdo do MBA, consulte antes o grafo: `graphify query "<pergunta>"` (usa `graphify-out/graph.json`). Cobertura parcial: receitas, anti-padrões e checklists de dois playbooks ficaram de fora.
- `.agentsroom/` e `.mcp.json` são infraestrutura do AgentsRoom, não edite.
