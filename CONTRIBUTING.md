# Como contribuir

Obrigado pelo interesse em contribuir com o **Centro de Modelos**! Este guia resume o ambiente de desenvolvimento, os padrões do projeto e o fluxo de contribuição.

O projeto está organizado em camadas (`servidor/` → `servicos/` → `nucleo/`, com plugins em `modelos/` e frontend modular em `web/js/`). Entre as funcionalidades atuais estão:

- **Perfis de impressão automáticos da Creality K2 Pro** (`perfis/k2pro/base.3mf` + `perfis/materiais/*.json` + `perfis/qualidades/*.json` + `perfis/regras.json`): combina Material (ABS/PETG/PLA) × Qualidade (Rápido/Normal/Qualidade), aplica regras declarativas por contexto da peça e gera o template final em cache (`saida/.cache_perfis/`). O 3MF é posicionado automaticamente na mesa (centralizado em X/Y e apoiado em Z=0). Não há fatiamento/G-code.
- **Acabamento vazado = rebaixo raso** (não é mais furo passante): profundidade global `vazado_profundidade_mm` (padrão 0,8 mm), limitada pela espessura para manter parede mínima de 0,4 mm. Schema de importados **6**.
- **Seleção de face no 3D com modo explícito “Selecionar face”** (evita cliques acidentais ao girar; `Esc` cancela).
- **Escolha de fonte** (`GET /api/fontes`, campos `tipo: "fonte"`, fontes em `fontes/` + sistema).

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
- O CI (`.github/workflows/ci.yml`) roda os dois comandos em `ubuntu-latest` e `windows-latest` com Python 3.12 e 3.13, com `MPLBACKEND=Agg` e `PYTHONUTF8=1`. Antes de abrir um PR, rode localmente.
- A suíte atual tem **114 testes passando e 1 skip** (teste de symlink no Windows). Testes novos ficam em `tests/`. Evite depender de rede ou de arquivos específicos da máquina; use `tmp_path`, `Configuracao(raiz=...)` e os helpers de `tests/conftest.py` (`criar_modelo`, `rodar_servidor`, `requisitar`). A fixture `cfg` copia `perfis/` do projeto para a raiz temporária.
- O código legado usa `# -*- coding: utf-8 -*-` e mensagens em português; mantenha o padrão ao redor.
- Ao alterar rotas, serviços, validação de manifesto ou o contrato de plugins, atualize a documentação correspondente (`README.md`, `LEIA-ME.txt`, `docs/ARQUITETURA.md`, `AGENTES.md`) no mesmo PR.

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

## Como adicionar materiais, qualidades e regras de impressão

Os perfis são dados, não código. O motor puro fica em `nucleo/perfis_impressao.py`, o contexto da peça em `servicos/regras_impressao.py`, o serviço em `servicos/perfis.py` e o fluxo de geração em `servicos/geracao.py`.

- **Material:** crie `perfis/materiais/<id>.json` com `{"id", "nome", "ordem", "descricao", "ajustes"}`; o `id` deve ser válido (`[A-Za-z0-9_-]+`) e igual ao nome do arquivo. `ajustes` é um objeto com chaves de `Metadata/project_settings.config` (os valores substituem os da base/material/qualidade conforme a ordem base → material → qualidade → regras). O novo material aparece automaticamente em `GET /api/perfis` e na grade Material × Qualidade, sem mudar código.
- **Qualidade:** mesmo formato em `perfis/qualidades/<id>.json`. O perfil combinado tem id `<material>_<qualidade>` e nome `<Material> — <Qualidade>` (padrão `abs_normal` em `nucleo/constantes.py::PERFIL_PADRAO`).
- **Regras:** edite `perfis/regras.json` (`{"versao", "regras": [{"id", "descricao", "quando", "ajustes"}]}`). Condições em `quando` são AND; operadores: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, `entre`, `existe` (além de valores diretos/booleanos). As regras são avaliadas após base/material/qualidade e as últimas que casarem sobrescrevem as anteriores. O contexto vem de `servicos/regras_impressao.py::contexto_peca` (`tipo_peca`, `multicor`, `tem_relevo`, `tem_vazado`, `dimensoes`/`x`/`y`/`z`/`altura_mm`/`min_xy`/`esbeltez`, `overhang`/`overhang_ratio`/`overhang_area_mm2`, `contato_mesa_mm2`/`contato_mesa_ratio`).
- **Cache/validação:** o template final é gerado em `cfg.perfis_cache_dir` (padrão `saida/.cache_perfis/<sha1>.3mf`) com chave derivada do perfil, do contexto canônico e do hash de conteúdo dos JSONs/base; mudanças nos JSONs invalidam o cache. Regras/JSONs inválidos geram `Validacao` (HTTP 400) ou `AVISO` para arquivos de material/qualidade malformados. Rode `tests/test_perfis_impressao.py` após qualquer alteração.
- **Base 3MF:** `perfis/k2pro/base.3mf` é a base da máquina (hardware/placa). Não edite o 3MF para mudar material/qualidade/regras — use os JSONs.

## Como adicionar novos modelos

Modelos são plugins em `modelos/<id>/` (`modelo.json` + `gerador.py`). O passo a passo completo está em [`AGENTES.md`](AGENTES.md), incluindo:

- esquema do `modelo.json` (campos, parâmetros, grupos, `motor`, `layout`, `schema_modelo`, `protegido`, `tipo_peca`, `parametros_padrao`, tipos de campo incluindo `fonte`);
- contrato do `gerador.py` (`visualizar` e `gerar`, estado canônico `dados.json` com escrita atômica/lock e merge de defaults do manifesto, cache de plugins);
- helpers do núcleo (`nucleo.preview`, `nucleo.malha` com `rebaixo_base`/`profundidade_rebaixo`, `nucleo.tresmf`, `nucleo.imagem`, `nucleo.fontes`, `nucleo.caminhos`, `nucleo.estado`, `nucleo.cache`, `nucleo.relevo`, `nucleo.perfis_impressao`);
- fluxo para modelos importados de STL/3MF (**schema 6**, acabamento vazado = rebaixo raso, migração 4→5→6) e checklist de qualidade.

Regras rápidas:

- O `id` deve casar com `[A-Za-z0-9_-]+` e ser igual ao nome da pasta.
- `visualizar({}, {})` deve funcionar sem gravar arquivos.
- `gerar()` deve aceitar `caminho_template=None` (perfil interno `limpo`) e gravar apenas `nome_arquivo` dentro de `dir_saida`; quando houver template, ele é o template `.3mf` final já ajustado ao contexto da peça.
- Resolva logos com `nucleo.caminhos.caminho_logo` (restrito a `logos/`) e fontes com `nucleo.imagem.carregar_fonte`/`nucleo.fontes.resolver_fonte` (restrito a `fontes/` + sistema/override); não abra caminhos arbitrários.
- Para acabamento vazado (**rebaixo raso**, não passante): em placa, use a máscara de rebaixo na face de baixo e gere a malha com `malha_extrusada(..., rebaixo_base=..., profundidade_rebaixo=...)` / `escrever_3mf(..., rebaixo_base=..., profundidade_rebaixo=...)`, sem pintar `"8"` no rebaixo; em malha, use um prisma-cortador raso (`relevo._parte_vazada(..., profundidade_mm=...)`) que avança um pouco para fora da face e fica dentro da peça, limitado pela espessura local para manter 0,4 mm de parede. Não existe opção passante.
- No frontend de seleção de face, mantenha o modo explícito “Selecionar face”: no modo padrão girar, clique nunca altera a face; só com o modo ativo e sem arrasto/rotação do OrbitControls a face é aplicada; `Esc` cancela; o modo volta a girar após aplicar e é resetado em trocas de aba/item/modelo/cena.
- **Não edite** `perfis/k2pro/base.3mf` sem orientação do mantenedor; não grave dentro de `perfis/` em tempo de execução (o cache fica em `saida/.cache_perfis/`).
- Ao adicionar/alterar um modelo, teste pela API e pela interface e atualize a documentação se o contrato mudar.

## Como adicionar fontes

Fontes personalizadas (`.ttf`, `.otf`) devem ser versionadas na pasta `fontes/` — ela **não** é ignorada pelo `.gitignore`, e os arquivos são tratados como binários pelo `.gitattributes`. Elas são descobertas automaticamente por `GET /api/fontes` (junto com as fontes do sistema), sem precisar editar manifestos.

1. Crie `fontes/` se ainda não existir (o repositório já traz `fontes/README.md`).
2. Adicione somente fontes cuja licença permita redistribuição (por exemplo, licenças OFL/Apache) e inclua o texto da licença junto (ex.: `fontes/LICENSE-<fonte>.txt`).
3. Use nos manifestos um campo/parâmetro `{"id": "fonte", "rotulo": "Fonte do texto", "tipo": "fonte", "padrao": ""}` (valor vazio = fonte automática, que prefere uma fonte empacotada em `fontes/`, depois Arial Bold/DejaVu/Liberation, depois a primeira disponível). Os valores retornados pela API são caminhos absolutos normalizados com `/`; não fixe `C:/Windows/Fonts/...` como padrão.
4. Para diretórios extras (desenvolvimento/testes), use `CENTRO_MODELOS_FONTES_DIRS` (separado por `os.pathsep`) ou `Configuracao.fontes_dirs_override`. Caminhos fora dos diretórios permitidos são rejeitados por `nucleo.fontes.resolver_fonte`.
5. Verifique a renderização de acentos e caracteres especiais no preview e no `.3mf` gerado, e rode `tests/test_fontes.py`.

## Checklist do Pull Request

- [ ] `python -m pytest` passa (114 testes + 1 skip no Windows na suíte atual).
- [ ] `python -m ruff check .` passa.
- [ ] Nenhum arquivo gerado ou dado local (`saida/*`, `saida/.cache_perfis/*`, caches, `.env`, `modelos/*/dados.json`, `modelos/importado_*`) foi adicionado ao commit.
- [ ] Documentação afetada (`README.md`, `LEIA-ME.txt`, `AGENTES.md`, `docs/ARQUITETURA.md`, `CONTRIBUTING.md`) atualizada quando necessário.
- [ ] As mudanças preservam as validações de segurança (Host/Origin, `Content-Type: application/json`, `safe_join`, limites de upload, logos em `logos/`, fontes em `fontes/`/sistema/override, estado na pasta do modelo).
- [ ] Se alterou perfis/regras, `tests/test_perfis_impressao.py` passa e os 9 combos `material_qualidade` continuam válidos (JSONs de material/qualidade com `id` igual ao nome do arquivo e `ajustes` objeto).
