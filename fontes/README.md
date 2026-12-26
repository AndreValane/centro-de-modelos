# Fontes empacotadas

Esta pasta contém apenas esta nota por padrão. Quando houver fontes
`.ttf` ou `.otf` redistribuíveis adicionadas aqui, elas passam a aparecer
automaticamente no seletor "Fonte do texto" da interface, sem precisar
reiniciar nem editar o manifesto dos modelos.

Use apenas fontes cuja licença permita a redistribuição e o uso neste
projeto, e mantenha o arquivo de licença correspondente na pasta (por
exemplo, `LICENSE-<fonte>.txt`). Fontes proprietárias do sistema
operacional não devem ser copiadas para cá: o aplicativo já lista as
fontes instaladas no sistema automaticamente.

A descoberta é automática (`GET /api/fontes`) e também aceita diretórios
extras via `CENTRO_MODELOS_FONTES_DIRS` (ver `../docs/ARQUITETURA.md` na
raiz do projeto). O `.gitattributes` trata arquivos `.ttf`/`.otf` como
binários; alterações na descoberta/resolução de fontes são cobertas por
`tests/test_fontes.py`.
