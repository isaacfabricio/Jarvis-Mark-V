from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Callable, Optional

import requests
from cryptography.fernet import Fernet

from app.services.self_healing_service import executar_ciclo_auto_melhoria
from app.skills.base import JarvisSkill
from app.skills.registry import SkillRegistry


def registrar_skills_nativas(
    registry: SkillRegistry,
    *,
    vault_dir: Path,
    cifra: Fernet,
    chave_clima: Optional[str],
    wiki_dir: Path,
    recuperar_conhecimento_fn: Optional[Callable[..., list[str]]],
) -> SkillRegistry:
    """Registra as skills padrão do J.A.R.V.I.S. Mark V no registry."""

    def salvar_memoria_criptografada(titulo: str, conteudo: str) -> str:
        """Sela uma informação confidencial no Vault local utilizando criptografia AES-256 (Fernet)."""
        titulo_norm = unicodedata.normalize("NFKC", titulo)
        nome_seguro = re.sub(r"[^\w-]+", "_", titulo_norm, flags=re.UNICODE).strip("._-")[:100]
        if not nome_seguro:
            raise ValueError("O título da memória não contém caracteres válidos.")
        if nome_seguro.upper() in {
            "CON", "PRN", "AUX", "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }:
            nome_seguro = f"_{nome_seguro}"

        caminho = (vault_dir / f"{nome_seguro.lower()}.enc").resolve()
        if caminho.parent != vault_dir.resolve():
            raise ValueError("O caminho da memória deve permanecer dentro do Vault.")
        caminho.write_bytes(cifra.encrypt(conteudo.encode("utf-8")))
        return f"Memória selada com segurança AES-256 no arquivo {caminho.name}."

    def consultar_clima(cidade: str) -> str:
        """Consulta a temperatura, condição climática e umidade em tempo real de uma cidade."""
        if not chave_clima:
            return "Sensor de clima desativado. Chave API não encontrada no .env."
        try:
            resp = requests.get(
                "https://api.openweathermap.org/data/2.5/weather",
                params={"q": cidade, "appid": chave_clima, "units": "metric", "lang": "pt_br"},
                timeout=10,
            )
            dados = resp.json()
            if dados.get("cod") == 200:
                return (
                    f"Senhor, em {cidade} os sensores indicam {dados['main']['temp']}°C "
                    f"com {dados['weather'][0]['description']} e umidade em {dados['main']['humidity']}%."
                )
            return f"Não consegui localizar {cidade} nos mapas meteorológicos, Senhor."
        except Exception:
            return "Falha na conexão com os satélites meteorológicos."

    def consultar_base_conhecimento(consulta: str) -> str:
        """Busca notas curadas locais na pasta wiki/ e retorna trechos com origem."""
        if recuperar_conhecimento_fn is None:
            return "Curador de conhecimento não carregado neste ambiente."
        if not wiki_dir.exists():
            return "A base de conhecimento local ainda não foi criada."
        trechos = recuperar_conhecimento_fn(consulta, wiki_path=wiki_dir, limit=5)
        if not trechos:
            return "Nenhuma nota local corresponde à consulta."
        return "\n\n".join(trechos)

    def solicitar_auto_melhoria(arquivo: str, observacao: str = "") -> str:
        """Dispara uma proposta segura de auto-melhoria em modo 'edits' (aguardando aprovação)."""
        res = executar_ciclo_auto_melhoria(
            arquivo,
            autonomia="edits",
            aprovado=False,
            observacao=observacao,
        )
        return f"Ciclo {res['run_id']} ({res['status']}): {res['reason']}"

    registry.register(
        JarvisSkill(
            name="vault_memoria",
            description="Armazena memórias e credenciais criptografadas com AES-256.",
            category="seguranca",
            handler=salvar_memoria_criptografada,
            tags=["vault", "fernet", "memoria"],
        )
    )
    registry.register(
        JarvisSkill(
            name="clima",
            description="Consulta condições meteorológicas em tempo real via OpenWeather.",
            category="utilidades",
            handler=consultar_clima,
            tags=["clima", "sensor"],
        )
    )
    registry.register(
        JarvisSkill(
            name="wiki_rag",
            description="Recupera conhecimento local curado com rastreabilidade de fonte.",
            category="conhecimento",
            handler=consultar_base_conhecimento,
            tags=["rag", "wiki"],
        )
    )
    registry.register(
        JarvisSkill(
            name="self_healing",
            description="Gera propostas auditadas de melhoria de código sob aprovação.",
            category="engenharia",
            handler=solicitar_auto_melhoria,
            requires_approval=True,
            tags=["self-healing", "codigo"],
        )
    )

    return registry
