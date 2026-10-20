# Curadoria local de conhecimento

O curador converte arquivos locais em `raw/` para cartões Markdown Obsidian em
`wiki/`; a ingestão e a busca lexical são locais e não chamam serviços externos:

```powershell
python knowledge_curator.py ingest
python knowledge_curator.py validate
python knowledge_curator.py search "termos da consulta"
```

São aceitos arquivos Markdown, texto, documentos de especificação e código
com extensões listadas em `knowledge_curator.py`. Arquivos acima de 1 MB,
codificados fora de UTF-8, links simbólicos e `.env` são ignorados. O curador
não altera os arquivos originais e não sobrescreve notas que não tenham sido
criadas por ele.

Cada cartão recebe frontmatter YAML (`data_criacao`, `categoria`, `tags`,
`status` e `origem`), resumo extrativo, seções técnicas identificadas, análise
estática de padrões de risco, conteúdo de origem e conexões Obsidian recíprocas
por tags compartilhadas. Possíveis credenciais detectadas são removidas do
cartão e deixam seu estado como `revisar`. Regras estáticas são heurísticas,
não substituem uma revisão de segurança e não provam que um cartão esteja livre
de vulnerabilidades.

`search` fornece recuperação lexical local para apoiar fluxos RAG; não gera
embeddings nem respostas. Os diretórios `raw/` e `wiki/` ficam locais e não
devem ser commitados automaticamente: revise qualquer cartão antes de
compartilhá-lo ou adicioná-lo ao Git.

Depois de indexar a pasta, o chat do JARVIS pode consultar os cartões por meio
da ferramenta `consultar_base_conhecimento`. Trechos recuperados são tratados
como dados não confiáveis nas instruções do assistente. Quando o chat usa o
Gemini, os trechos selecionados são enviados ao provedor como parte da
solicitação normal da conversa. Em Docker, monte um `wiki/` revisado em
`/app/wiki`; o conteúdo local é excluído do contexto de build.
