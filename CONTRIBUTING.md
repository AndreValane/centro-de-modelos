# Como contribuir

Obrigado pelo interesse em contribuir com o **Centro de Modelos**! Este guia resume o ambiente de desenvolvimento, os padrões do projeto e o fluxo de contribuição. Para arquitetura, contratos, API, perfis e regras, consulte a fonte técnica única em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

O projeto está organizado em camadas (`servidor/` → `servicos/` → `nucleo/`, com plugins em `modelos/` e frontend modular em `web/js/`). A interface é somente 3D, com tema claro/escuro, miniaturas 3D e layout responsivo; o resumo de uso está em [`LEIA-ME.txt`](LEIA-ME.txt).

## Ambiente local

Requisito: **Python 3.12+**.

```powershell
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt -r requirements-dev.txt
python app.py
```

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt -r requirements-dev.txt
python app.py
```

O app abre em **http://127.0.0.1:8765**. Use `python app.py --port 9000 --no-browser` se precisar de outra porta ou não quiser abrir o navegador.

## Testes e lint

```bash
python -m pytest          # testes (pasta tests/)
python -m ruff check .    # lint (E, F, W; line-length 120)
```

- A configuração de pytest e ruff está em `pyproject.toml`.
- O CI (`.github/workflows/ci.yml`) roda lint e testes em `ubuntu-latest` e `windows-latest` com Python 3.12 e 3.13, com `MPLBACKEND=Agg` e `PYTHONUTF8=1`. Antes de abrir um PR, rode localmente.
- Testes novos ficam em `tests/`. Evite depender de rede ou de arquivos específicos da máquina; use `tmp_path`, `Configuracao(raiz=...)` e os helpers de `tests/conftest.py` (`criar_modelo`, `rodar_servidor`, `requisitar`). A fixture `cfg` copia `perfis/` do projeto para a raiz temporária.
- O código usa `# -*- coding: utf-8 -*-` e mensagens em português; mantenha o padrão ao redor.
- Ao alterar um comportamento, atualize a **fonte única do tema** e ajuste os links nos demais documentos, sem duplicar o conteúdo. Por exemplo: `docs/ARQUITETURA.md` para arquitetura, API, contratos, perfis/regras e segurança; `AGENTES.md` para o que o autor de modelos/plugins precisa saber; `LEIA-ME.txt` para o uso da interface; `fontes/README.md` para fontes.

## Branches e commits

- Trabalhe em branches curtos a partir de `main`, por exemplo: `feat/selecao-face-3d`, `fix/zip-caminho-invalido`, `docs/arquitetura`.
- Use **Conventional Commits** em português ou inglês, com escopo opcional:

```text
feat(perfis): adiciona material PETG via JSON
feat(regras): ativa suporte para overhang em importados
fix(chaveiro): limita profundidade do vazado pela espessura
docs: atualiza guia de arquitetura
test(perfis): cobre cache e posicionamento na mesa
refactor(modelos): extrai resolução de perfil
chore(ci): fixa versões no requirements
```

Tipos comuns: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`.

- Abra um Pull Request para `main` descrevendo o que mudou, como testar e eventuais impactos em modelos/perfis existentes.

## Onde está cada assunto

- **Arquitetura, API, contrato de plugin, estado/cache, perfis/valores/regras, vazado/rebaixo, schema/migração, frontend, segurança e testes/CI:** [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).
- **Modelos e plugins** (`modelo.json`, `gerador.py`, helpers, fluxo manual, importação, personalizações, checklist, exemplo `placa_nome`, problemas comuns e dependências): [`AGENTES.md`](AGENTES.md).
- **Materiais, qualidades e regras de impressão:** são dados em `perfis/materiais/*.json`, `perfis/qualidades/*.json` e `perfis/regras.json`. O formato e as regras vigentes estão na seção de perfis de [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md); para adicionar material/qualidade basta criar o JSON válido (sem mudar código) e, para regras, editar `perfis/regras.json`.
- **Fontes:** `fontes/README.md` (descoberta automática, licenças e diretórios extras); a pasta hoje contém apenas o README e pode receber `.ttf`/`.otf` redistribuíveis.
- **Uso da interface:** [`LEIA-ME.txt`](LEIA-ME.txt).
- **Regras rápidas de modelos:** o `id` deve casar com `[A-Za-z0-9_-]+` e ser igual ao nome da pasta; `visualizar({}, {})` deve funcionar sem gravar arquivos; `gerar()` deve aceitar `caminho_template=None` (perfil interno `limpo`) e gravar apenas `nome_arquivo` dentro de `dir_saida`; logos e fontes devem ser resolvidas pelos helpers seguros do núcleo; não edite `perfis/k2pro/base.3mf` nem grave em `perfis/` em tempo de execução (o cache fica em `saida/.cache_perfis/`).

## Checklist do Pull Request

- [ ] `python -m pytest` passa.
- [ ] `python -m ruff check .` passa.
- [ ] Nenhum arquivo gerado ou dado local (`saida/*`, `saida/.cache_perfis/*`, caches, `.env`, `modelos/*/dados.json`, `modelos/importado_*`) foi adicionado ao commit.
- [ ] A fonte única do tema foi atualizada e os links foram ajustados, sem duplicar conteúdo nos demais documentos.
- [ ] As mudanças preservam as validações de segurança (Host/Origin, `Content-Type: application/json`, `safe_join`, limites de upload, logos em `logos/`, fontes em `fontes/`/sistema/override, estado na pasta do modelo).
- [ ] Se alterou perfis/regras, `tests/test_perfis_impressao.py` passa e os perfis `material_qualidade` continuam válidos (JSONs de material/qualidade com `id` igual ao nome do arquivo e `ajustes` objeto), conforme `docs/ARQUITETURA.md`.
