"""Testes de `resolve_client_ip` (SEC1, #55): o IP real por trás de um proxy
reverso (Traefik/Coolify) só pode vir de `X-Forwarded-For` até o número de saltos
confiáveis configurados — senão qualquer cliente externo forjaria o cabeçalho e
burlaria o rate limit por IP.
"""

from __future__ import annotations

from fastapi import Request

from barber_demo.interfaces.http.client_ip import resolve_client_ip


def _request(*, client_host: str | None, headers: dict[str, str] | None = None) -> Request:
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "client": (client_host, 12345) if client_host is not None else None,
        "headers": raw_headers,
    }
    return Request(scope)


def test_uses_direct_ip_when_no_proxy_is_trusted() -> None:
    request = _request(client_host="10.0.0.5", headers={"x-forwarded-for": "1.2.3.4"})

    assert resolve_client_ip(request, trusted_proxy_hops=0) == "10.0.0.5"


def test_uses_direct_ip_when_header_is_absent_even_with_trust_configured() -> None:
    request = _request(client_host="10.0.0.5")

    assert resolve_client_ip(request, trusted_proxy_hops=1) == "10.0.0.5"


def test_trusts_the_single_hop_appended_by_one_reverse_proxy() -> None:
    # Traefik (1 salto confiável) recebeu a conexão direto do cliente e acrescentou
    # o IP dele à cadeia — não há mais nada antes.
    request = _request(client_host="172.18.0.2", headers={"x-forwarded-for": "203.0.113.9"})

    assert resolve_client_ip(request, trusted_proxy_hops=1) == "203.0.113.9"


def test_ignores_a_forged_prefix_beyond_the_trusted_hop_count() -> None:
    # Um cliente malicioso pode mandar "X-Forwarded-For: 9.9.9.9" na própria
    # requisição; o Traefik então ACRESCENTA o IP real dele no fim da cadeia. Com 1
    # salto confiável, só o último hop (o que o proxy de fato acrescentou) vale.
    request = _request(
        client_host="172.18.0.2", headers={"x-forwarded-for": "9.9.9.9, 203.0.113.9"}
    )

    assert resolve_client_ip(request, trusted_proxy_hops=1) == "203.0.113.9"


def test_trusts_two_hops_when_two_reverse_proxies_are_configured() -> None:
    request = _request(
        client_host="172.18.0.2",
        headers={"x-forwarded-for": "9.9.9.9, 203.0.113.9, 172.18.0.1"},
    )

    assert resolve_client_ip(request, trusted_proxy_hops=2) == "203.0.113.9"


def test_falls_back_to_the_direct_ip_when_the_chain_is_shorter_than_trusted_hops() -> None:
    # Configuração desencontrada com o Traefik real (ou menos saltos do que o
    # esperado nesta requisição específica): a cadeia não tem saltos confiáveis
    # suficientes para garantir que nenhum elemento foi escrito pelo próprio
    # cliente — cair no IP direto é a única opção nunca forjável aqui (achado da
    # revisão do #55: `hops[0]` estava errado, porque pode ser exatamente o valor
    # que o cliente malicioso escreveu).
    request = _request(client_host="172.18.0.2", headers={"x-forwarded-for": "203.0.113.9"})

    assert resolve_client_ip(request, trusted_proxy_hops=5) == "172.18.0.2"


def test_trusts_the_only_hop_when_the_chain_length_exactly_matches() -> None:
    request = _request(client_host="172.18.0.2", headers={"x-forwarded-for": "203.0.113.9"})

    assert resolve_client_ip(request, trusted_proxy_hops=1) == "203.0.113.9"


def test_ignores_blank_entries_in_the_forwarded_for_chain() -> None:
    request = _request(
        client_host="172.18.0.2", headers={"x-forwarded-for": " , 203.0.113.9 , "}
    )

    assert resolve_client_ip(request, trusted_proxy_hops=1) == "203.0.113.9"


def test_returns_unknown_when_there_is_no_client_at_all() -> None:
    request = _request(client_host=None)

    assert resolve_client_ip(request, trusted_proxy_hops=0) == "unknown"
