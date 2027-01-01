"""Resolve o IP do cliente para o rate limit de `POST /chat` (SEC1, #55).

Atrás de um proxy reverso (Traefik/Coolify), o IP que o TCP entrega ao uvicorn é
sempre o do proxy, não o do cliente real — e `X-Forwarded-For` só é confiável até o
número de saltos de proxy que de fato existem na frente deste processo
(`Settings.trusted_proxy_hops`, 0 por padrão). Sem esse limite, qualquer cliente
externo poderia mandar o próprio `X-Forwarded-For` forjado e burlar o limite por IP
(exatamente o risco que o PM sinalizou no #55).
"""

from __future__ import annotations

from fastapi import Request

_FORWARDED_FOR_HEADER = "x-forwarded-for"


def resolve_client_ip(request: Request, trusted_proxy_hops: int) -> str:
    """IP usado como chave do rate limit.

    `trusted_proxy_hops <= 0`: nunca olha `X-Forwarded-For`, usa o IP direto da
    conexão TCP (`request.client.host`) — correto sem proxy na frente.

    `trusted_proxy_hops = N > 0`: confia só nos últimos N saltos que o(s) proxy(s)
    de verdade acrescentaram à cadeia `X-Forwarded-For` (cada proxy confiável
    AGREGA, nunca substitui, o IP de quem bateu nele); o IP do cliente real é o
    N-ésimo a partir da direita. Qualquer prefixo adicional na cadeia (forjado por
    quem originou a requisição) é ignorado.

    Cadeia mais curta que `trusted_proxy_hops` (menos saltos do que o configurado
    de fato passaram por esta requisição — configuração desencontrada com o
    Traefik real, ou um cliente que pulou o proxy): cai no IP direto, nunca no
    primeiro elemento da cadeia (achado da revisão do #55) — esse elemento não
    tem nenhum salto confiável na frente dele para garantir que não foi o próprio
    cliente quem o escreveu.
    """
    direct_ip = request.client.host if request.client is not None else "unknown"
    if trusted_proxy_hops <= 0:
        return direct_ip

    forwarded_for = request.headers.get(_FORWARDED_FOR_HEADER)
    if not forwarded_for:
        return direct_ip

    hops = [hop.strip() for hop in forwarded_for.split(",") if hop.strip()]
    if len(hops) < trusted_proxy_hops:
        return direct_ip

    index = len(hops) - trusted_proxy_hops
    return hops[index]
