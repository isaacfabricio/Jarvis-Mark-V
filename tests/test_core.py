from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from app.services.llm_router import LLMRouter
from app.services.self_healing_service import executar_ciclo_auto_melhoria


def test_bloqueia_arquivo_protegido() -> None:
    resultado = executar_ciclo_auto_melhoria(".env", autonomia="autonomous", aprovado=True)
    assert resultado["status"] == "blocked"


def test_exige_aprovacao_em_modo_edits() -> None:
    alvo = Path("wiki/teste_auto_melhoria.md")
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text("# Nota inicial\n", encoding="utf-8")
    try:
        resultado = executar_ciclo_auto_melhoria("wiki/teste_auto_melhoria.md", autonomia="edits", aprovado=False)
        assert resultado["status"] == "pending_approval"
    finally:
        if alvo.exists():
            alvo.unlink()


def test_rollback_quando_codigo_quebra_sintaxe() -> None:
    alvo = Path("app/services/alvo_temporario_teste.py")
    alvo.parent.mkdir(parents=True, exist_ok=True)
    conteudo_original = "def funcao_valida() -> int:\n    return 42\n"
    alvo.write_text(conteudo_original, encoding="utf-8")
    try:
        resultado = executar_ciclo_auto_melhoria(
            "app/services/alvo_temporario_teste.py",
            autonomia="autonomous",
            aprovado=True,
            conteudo_proposto="def quebrado(:\n    pass\n",
        )
        assert resultado["status"] == "rolled_back"
        assert alvo.read_text(encoding="utf-8") == conteudo_original
    finally:
        if alvo.exists():
            alvo.unlink()


def test_llm_router_fallback_para_ollama() -> None:
    cliente_mock = MagicMock()
    cliente_mock.models.generate_content.side_effect = RuntimeError("429 quota exceeded")

    resposta_mock = MagicMock()
    resposta_mock.status_code = 200
    resposta_mock.raise_for_status = MagicMock()
    resposta_mock.json.return_value = {"response": "Resposta local via Ollama."}

    roteador = LLMRouter(gemini_client=cliente_mock, strategy="cloud_first")
    with patch("app.services.llm_router.requests.post", return_value=resposta_mock):
        res = roteador.generate("Explique a arquitetura do sistema em detalhes.")
        assert res.provider == "ollama"
        assert res.fallback_used is True
        assert "Ollama" in res.text
