# Centro de Modelos

Gerador **local** de arquivos `.3mf` para impressão 3D, com uma galeria de modelos em formato de plugins. Cada modelo define seus próprios campos e parâmetros; a interface permite preencher os dados, enviar logos, escolher a fonte do texto, pré-visualizar em 2D/3D e gerar os arquivos já com o **perfil automático da Creality K2 Pro** embutido (ou em formato limpo, sob demanda). O `.3mf` sai com as configurações prontas para abrir no **Creality Print 07.03.03.6461**; o projeto **não fatia nem gera G-code**.

O aplicativo roda inteiramente na sua máquina e abre no navegador em **http://127.0.0.1:8765** (sem servidor externo e sem enviar dados para a internet).

## Funcionalidades

- **Galeria de modelos (plugins)**: modelos são pastas em `modelos/<id>/` com um manifesto `modelo.json` e um `gerador.py`. O modelo base `chaveiro_qr` vem com `parametros_padrao` (funciona em um clone novo mesmo sem `dados.json`) e é protegido contra exclusão.
- **Formulário dinâmico**: campos de texto, número, checkbox, seleção, logo e **fonte**, com agrupamento e campos condicionais (qualquer checkbox `incluir_*` controla os demais campos do mesmo grupo, como `incluir_nome`, `incluir_logo` e `incluir_qr` nos modelos importados).
- **Escolha de fonte e tamanho do texto**: campos `tipo: "fonte"` são renderizados como um seletor alimentado por `GET /api/fontes`, que descobre fontes `.ttf`/`.otf` da pasta `fontes/` e dos diretórios do sistema (Windows, Linux e macOS; diretórios extras via `CENTRO_MODELOS_FONTES_DIRS`). O valor padrão (`""`) usa a fonte automática (prefere a empacotada, depois Arial/DejaVu/Liberation).
- **Acabamento vazado (rebaixo raso)**: nome e logo podem ser **preenchidos com outro filamento** (padrão) ou **vazados**, ou seja, gravados como um **rebaixo raso** na face — **não são mais furo passante** e não têm opção passante. A profundidade é global pelo parâmetro **“Profundidade do vazado (mm)”** (`vazado_profundidade_mm`, padrão **0,8 mm**, mínimo 0,2 mm, passo 0,1), limitada automaticamente pela espessura para manter uma parede mínima de 0,4 mm (com aviso quando limitada e erro claro se a espessura não permitir). No `chaveiro_qr` o vazado é um bolsão na face de baixo (o QR no topo permanece intacto, a placa não é furada e o 3MF é gerado com cavidade rebaixada de 3 níveis de Z, paredes internas e malha fechada); nos modelos importados um cortador raso é subtraído da peça por diferença booleana (`manifold3d`), com limite pela espessura local. O preview 2D (verso) e a textura 3D da base mostram o rebaixo em cinza sutil, e o `info` indica `(vazado 0,8 mm — rebaixo)` no chaveiro ou `(vazado 0,8 mm)` nos importados. O QR Code não tem acabamento vazado.
- **Seleção de face no 3D sem cliques acidentais**: nos modelos importados com faces detectadas, a barra do 3D tem o modo explícito **“Selecionar face”**. No modo padrão (girar), clicar nunca altera a face; é preciso ativar o botão (que alterna para “Selecionando face (Esc cancela)”, cursor `crosshair` e dica contextual), clicar sem arrastar (>3 px, duração <350 ms, sem segundo ponteiro/botão e sem mudança de ângulo/distância do OrbitControls) numa face detectada. Ao aplicar a face o modo volta sozinho para girar; clicar fora de face mantém o modo ativo; `Esc` cancela; o modo é resetado ao trocar de aba, item, modelo, cena ou overlay. As faces atuais de Nome, Logo e QR ficam destacadas em translúcido (azul, violeta e âmbar).
- **Pré-visualização 2D e 3D**: faces de cima e de baixo e visualizador 3D interativo (Three.js incluído localmente em `web/vendor/`, carregado via importmap).
- **Vários itens por modelo**: cada item gera seu próprio `.3mf` com nome único; o estado é salvo automaticamente em `dados.json`.
- **Logos**: upload de SVG, PNG, JPG ou WebP pela interface (até 10 MB decodificados), salvo em `logos/`; os plugins só aceitam logos dentro dessa pasta.
- **Perfis de impressão automáticos (Creality K2 Pro)**: combina **Material** (ABS, PETG ou PLA) × **Qualidade** (Rápido, Normal ou Qualidade) → 9 perfis `material_qualidade` (padrão `abs_normal`, exibido como “ABS — Normal”). A configuração é montada na ordem **base (`perfis/k2pro/base.3mf`) → material → qualidade → regras declarativas (`perfis/regras.json`)**, com regras automáticas por tipo de peça (chaveiro sólido sem suporte; torre de purga ligada em multicor e desligada em monocor/vazado; suportes para overhang significativo em importados; brim mais largo para peças altas, esguias ou com pouco contato na mesa). O template final é gerado por item e cacheado em `saida/.cache_perfis/<sha1>.3mf`; ao gravar, o 3MF é centralizado em X/Y na mesa e apoiado em Z=0. O perfil interno `limpo` (3MF sem configurações) continua aceito, mas não aparece na lista.
- **Importação de STL/3MF**: cria automaticamente um novo modelo personalizável (escala, faces, relevo/inlay, acabamento vazado de nome/logo, profundidade do vazado, fonte e texto/logo/QR) em `modelos/importado_<slug>/`. O manifesto é gerado no **schema 6** e manifestos antigos são migrados na inicialização.
- **Geração de `.3mf` com pintura por triângulo** (`paint_color`: filamento 1 e filamento 2), download individual e **download de todos em `.zip`**.
- **Exclusão de modelos** pela interface (o modelo base `chaveiro_qr` e qualquer modelo com `"protegido": true` no manifesto não podem ser excluídos).
- **Segurança local**: validação de `Host` (proteção contra DNS rebinding) e `Origin`, `Content-Type: application/json` obrigatório nos POSTs, contenção de caminhos (`safe_join`), limites de corpo e gravação atômica de estado.
- **CLI** `gerar_chaveiro.py` para gerar os chaveiros salvos sem abrir a interface (padrão `abs_normal`).

## Requisitos

- **Python 3.12 ou superior** (o CI testa Python 3.12 e 3.13 em Linux e Windows).
- Windows, Linux ou macOS.
- Navegador moderno com suporte a WebGL para a pré-visualização 3D.
- **Creality Print 07.03.03.6461** (ou compatível) para abrir/fatiar o `.3mf` gerado com o perfil da K2 Pro.

## Instalação

```bash
git clone <URL-DO-SEU-REPOSITORIO>
cd Gerador

python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux/macOS
# source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Para desenvolvimento (testes e lint), instale também as dependências de desenvolvimento (`requirements-dev.txt` já inclui as de runtime):

```bash
python -m pip install -r requirements-dev.txt
```

As versões das dependências diretas estão fixadas em `requirements.txt` (runtime) e `requirements-dev.txt` (pytest e ruff).

## Execução

```bash
python app.py
```

No Windows também é possível dar dois cliques em `abrir_centro.bat`, que executa `python app.py` na pasta do projeto.

O servidor sobe por padrão em **http://127.0.0.1:8765** e abre o navegador automaticamente. Os arquivos gerados são gravados em `saida/` (ignorada pelo Git, exceto `saida/.gitkeep`), junto com o cache de templates de perfil em `saida/.cache_perfis/`.

Opções úteis:

```bash
python app.py --port 9000       # escolhe outra porta (se estiver ocupada, tenta a próxima)
python app.py --no-browser      # não abre o navegador
python app.py --host 127.0.0.1  # interface de rede (padrão: somente local)
```

### CLI do chaveiro QR

```bash
python gerar_chaveiro.py                     # padrão: abs_normal (ABS — Normal)
python gerar_chaveiro.py --perfil pla_rapido # PLA — Rápido
python gerar_chaveiro.py --perfil limpo      # 3MF sem configurações de impressão
```

Sem `--perfil`, é usado o perfil `abs_normal`. A CLI delega para o mesmo serviço de geração da API (`servicos/geracao.py`), lê os parâmetros e itens salvos em `modelos/chaveiro_qr/dados.json` e grava um `.3mf` por item em `saida/`. Se `dados.json` ainda não existir, o modelo usa `parametros_padrao`, mas não há itens para gerar até que você crie e salve itens pela interface.

### Perfis de impressão

A pasta `perfis/` tem a estrutura:

```text
perfis/
  k2pro/base.3mf          # 3MF base da máquina K2 Pro (hardware/placa/código; sem perfil de qualidade antigo)
  materiais/{abs,petg,pla}.json
  qualidades/{rapido,normal,qualidade}.json
  regras.json             # regras declarativas por contexto da peça
```

- **Materiais** (`perfis/materiais/<id>.json`): `id`, `nome`, `ordem`, `descricao` e `ajustes` (dicionário com chaves de `Metadata/project_settings.config`). Valores atuais: **ABS** (bico 240/245 °C, mesa 105 °C, câmara 50 °C ligada, ventoinha máx. 50%, volumétrico 12, fluxo 1,0, flush 1,8), **PETG** (bico 235/240 °C, mesa 80 °C, câmara desligada, ventoinha máx. 70%, volumétrico 10, flush 1,0) e **PLA** (bico 210/215 °C, mesa 60 °C, câmara desligada, ventoinha 100%, volumétrico 18, flush 0,8).
- **Qualidades** (`perfis/qualidades/<id>.json`): mesmo formato. **Rápido** (camada 0,24 / 1ª 0,30 mm, 2 paredes, topo/base 4/3, infill 15%, acelerações/velocidades altas, sem ironing), **Normal** (0,16 / 0,22 mm, 3 paredes, 5/4, infill 20%, velocidades médias) e **Qualidade** (0,10 / 0,20 mm, 4 paredes, 6/5, infill 25%, velocidades lentas, ironing no topo, monotonic).
- **Regras** (`perfis/regras.json`): lista de regras `{id, descricao, quando, ajustes}` aplicadas depois de base → material → qualidade. As condições de `quando` são combinadas com **AND**; operadores suportados: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, `entre`, `existe` (valores diretos ou booleanos também funcionam); as últimas regras que casarem sobrescrevem as anteriores. Regras atuais: chaveiro → `sparse_infill_density=100%`, sem suporte, brim auto; multicor → `enable_prime_tower=1`, `purge_in_prime_tower=1`; monocor (inclui vazado, que é rebaixo no próprio filamento 1) → `enable_prime_tower=0`; importado com overhang significativo → suporte `normal(auto)`, ângulo 35°, distâncias/padrões seguros; sem overhang/contexto vazio → suporte desligado; peça com mais de 80 mm de altura, esguia (z>30 e z>3× menor XY) ou com contato na mesa <12% da área com z>10 → `brim_width=8`.

**Como adicionar um material ou qualidade:** crie um novo JSON em `perfis/materiais/<id>.json` ou `perfis/qualidades/<id>.json` com `id` igual ao nome do arquivo (`[A-Za-z0-9_-]+`), `nome`, `descricao`, `ordem` (opcional, numérica) e `ajustes` (objeto com chaves/valores de `project_settings.config`). Não é preciso mudar código: a descoberta é dinâmica e o novo material/qualidade entra automaticamente na grade e na API. Arquivos inválidos são ignorados com `AVISO` no console. Para alterar regras, edite `perfis/regras.json`. O cache de templates é endereçado por hash do perfil, do contexto canônico e do conteúdo dos JSONs/base, então mudanças nos JSONs invalidam o cache automaticamente; não é preciso reiniciar o `app.py` (reiniciar só é necessário se você alterar o código).

O `base.3mf` da K2 Pro e os JSONs são a fonte da verdade e não devem ser editados em tempo de execução; o template final é sempre gerado em `saida/.cache_perfis/` (escrita atômica + lock).

## Estrutura de pastas

```text
app.py                    # entrada fina: argumentos, migração de importados e início do servidor
gerar_chaveiro.py         # CLI do chaveiro_qr (padrão abs_normal; delega para servicos/geracao.py)
servidor/                 # camada HTTP: http.py (Handler + roteador por tabela), rotas/ por domínio,
                          # respostas.py, erros.py
servicos/                 # casos de uso: config.py (Configuracao/cfg, perfis_cache_dir), catalogo.py,
                          # estado.py, perfis.py, regras_impressao.py (contexto da peça), geracao.py,
                          # importacao.py, logos.py, arquivos.py, fontes.py
nucleo/                   # biblioteca compartilhada sem HTTP: constantes (PERFIL_PADRAO="abs_normal"),
                          # erros, util, caminhos (safe_join), cache (LRU), validacao/contratos,
                          # manifestos, perfis (fachada) + perfis_impressao (motor material × qualidade +
                          # regras + cache de template), plugins, estado (atômico + merge de defaults),
                          # fontes, modelos (fachada compatível), imagem, relevo, malha (malha_extrusada
                          # com rebaixo), tresmf (3MF limpo/perfil + posicionamento na mesa), preview,
                          # importado e importar (schema 6 + migração)
modelos/                  # plugins de modelos: <id>/modelo.json + gerador.py (+ assets, dados.json local)
perfis/                   # perfis automáticos: k2pro/base.3mf, materiais/*.json, qualidades/*.json, regras.json
logos/                    # logos de exemplo e enviadas pela interface
fontes/                   # fontes .ttf/.otf versionadas do projeto (veja fontes/README.md)
web/                      # interface estática: index.html, style.css, app.js (entrypoint) e
                          # js/ (19 módulos ES sem bundler, incluindo componentes/) + vendor/ (Three.js)
tests/                    # testes automatizados (pytest)
docs/                     # documentação técnica (ARQUITETURA.md)
saida/                    # arquivos .3mf e ZIPs gerados em runtime (ignorada pelo Git)
saida/.cache_perfis/      # templates .3mf finais cacheados por perfil/contexto/hash (ignorado pelo Git)
.github/workflows/ci.yml  # CI: lint e testes em Linux/Windows com Python 3.12 e 3.13
```

A direção das dependências é `web/` → `servidor/` → `servicos/` → `nucleo/` + plugins em `modelos/`. Detalhes em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

### Dados locais e Git

- `modelos/*/dados.json` (estado salvo do usuário), `modelos/importado_*/` (modelos criados pela importação) e `saida/*` (incluindo `saida/.cache_perfis/`) são **dados locais gerados em runtime** e estão no `.gitignore`; não devem ser versionados.
- O `chaveiro_qr` funciona sem `dados.json` graças a `parametros_padrao` no manifesto; ao abrir a interface, os itens podem ser criados e salvos normalmente.
- Modelos importados antigos com esquema anterior são migrados automaticamente até o **schema 6** no início do `app.py` (as migrações 4→5 e 5→6 só ajustam o manifesto, **sem reescrever `dados.json`**; a 5→6 acrescenta `vazado_profundidade_mm` e atualiza os textos de acabamento).
- `nucleo/estado.py::carregar_estado` mescla os defaults do manifesto (`parametros_padrao` e `default`/`padrao` de `parametros[]`) em memória sem sobrescrever valores já salvos, para que `vazado_profundidade_mm` apareça como 0,8 mesmo em `dados.json` antigo até o próximo salvamento.

## Testes e lint

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
```

A suíte atual tem **114 testes passando e 1 skip** (teste de symlink no Windows). O GitHub Actions executa lint e testes em `ubuntu-latest` e `windows-latest` com Python 3.12 e 3.13 a cada push ou pull request para `main` (`.github/workflows/ci.yml`).

## Como adicionar modelos

Modelos novos são plugins: crie `modelos/<id>/modelo.json` e `modelos/<id>/gerador.py` seguindo o contrato de `visualizar()` e `gerar()`. O guia completo — esquema do manifesto, tipos de campo (incluindo `fonte`), campos/parâmetros, acabamento vazado (rebaixo raso), helpers do núcleo, importação de STL/3MF (schema 6), testes manuais e checklist de qualidade — está em [`AGENTES.md`](AGENTES.md).

## Como adicionar fontes

1. Coloque arquivos `.ttf` ou `.otf` em `fontes/`. Eles passam a aparecer automaticamente no seletor de fonte da interface (`GET /api/fontes`), sem reiniciar nem editar manifestos.
2. Use apenas fontes cuja licença permita redistribuição e mantenha o arquivo de licença correspondente (por exemplo, `fontes/LICENSE-<fonte>.txt`). Fontes proprietárias do sistema operacional não devem ser copiadas para `fontes/`; o aplicativo já lista as fontes instaladas no sistema automaticamente.
3. No manifesto, o parâmetro/campo `"tipo": "fonte"` tem `padrao: ""` (automático). O backend devolve valores como caminho absoluto normalizado com `/` e `nucleo/fontes.py::resolver_fonte` só aceita fontes dentro de `fontes/`, dos diretórios do sistema ou de diretórios extras definidos em `CENTRO_MODELOS_FONTES_DIRS` (separados por `os.pathsep`).
4. Para desenvolvimento/testes, é possível configurar diretórios extras por `Configuracao.fontes_dirs_override` ou `Configuracao.fontes_dirs_sistema`. O `.gitattributes` trata `.ttf`/`.otf` como binários. Veja também [`fontes/README.md`](fontes/README.md).

## API principal

Todas as respostas JSON seguem `{"ok": true, ...}` ou `{"ok": false, "erro": "..."}`. POSTs exigem `Content-Type: application/json`; `Origin`, quando presente, precisa bater com o `Host`; e o `Host` precisa ser local/configurado (caso contrário HTTP 403). Erros de validação retornam 400, recurso ausente 404, conflito 409, mídia inválida 415 e falha interna 500.

| Método | Rota | Descrição |
|---|---|---|
| GET | `/`, `/index.html`, `/style.css`, `/app.js`, `/js/*`, `/vendor/*` | Interface estática de `web/`. |
| GET | `/api/modelos` | Lista manifestos (com defaults de `schema_modelo`/`motor`/`layout`) e o estado carregado de cada modelo. |
| GET | `/api/perfis` | Catálogo de perfis: `{"ok": true, "padrao": "abs_normal", "materiais": [{"id", "nome", "descricao"}], "qualidades": [{"id", "nome", "descricao"}], "perfis": [{"id", "nome", "descricao", "material", "qualidade"}]}` com os 9 combos `material_qualidade` (ex.: `abs_normal` → “ABS — Normal”); `limpo` não é listado. |
| GET | `/api/logos` | Lista logos em `logos/`. |
| POST | `/api/logos` | Corpo `{"nome", "conteudo"}` (base64 ou data URL, até 10 MB decodificados); valida extensão e grava em `logos/`. |
| GET | `/api/fontes` | Lista fontes disponíveis: `{"ok": true, "padrao": "<valor>", "fontes": [{"valor", "rotulo"}, ...]}`. |
| POST | `/api/importar` | Corpo `{"nome_arquivo", "conteudo", "nome"?}` (`.stl`/`.3mf`, até 60 MB); cria `modelos/importado_<slug>/` no schema 6. |
| POST | `/api/modelos/<id>/estado` | Salva `{"parametros", "itens"}` no estado canônico do modelo. |
| POST | `/api/modelos/<id>/preview` | Chama `plugin.visualizar(parametros, item)` e devolve o preview (erro do plugin → 400). |
| POST | `/api/modelos/<id>/gerar` | Gera `.3mf` em `saida/` para todos os itens ou para `indice`; aceita `perfil` (padrão `abs_normal`; `limpo` segue aceito internamente; perfis antigos/inválidos → 400). Gera o template final por item conforme o contexto da peça. |
| POST | `/api/zip` | Compacta arquivos existentes em `saida/` (somente basenames) em `arquivos.zip` via arquivo temporário. |
| DELETE | `/api/modelos/<id>` | Remove `modelos/<id>/`; `chaveiro_qr` e modelos com `"protegido": true` não podem ser excluídos. |
| GET | `/saida/<arquivo>` | Download de um `.3mf` gerado. |
| GET | `/logos/<arquivo>` | Serve uma logo de `logos/` (SVG com `Content-Security-Policy: sandbox`). |

Limites atuais: corpo JSON de até 90 MB, arquivo importado de até 60 MB (após decodificar base64) e logo de até 10 MB decodificados. A validação completa de cada rota está em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

## Documentação

- [`AGENTES.md`](AGENTES.md) — guia de arquitetura de plugins e de adição de modelos.
- [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md) — camadas, contratos, API HTTP, segurança local, fontes, perfis, vazado/rebaixo e testes.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — ambiente de desenvolvimento, padrões de código, branches e commits.
- [`LEIA-ME.txt`](LEIA-ME.txt) — guia de uso detalhado da interface e dos perfis.

## Repositório no GitHub

O repositório Git local já está inicializado na branch `main`. Para publicar em um repositório remoto, crie o repositório no GitHub e execute (substituindo pelo endereço real):

```bash
git remote add origin <URL-DO-SEU-REPOSITORIO>
git branch -M main
git push -u origin main
```

Se o remoto já existir, use `git remote set-url origin <URL-DO-SEU-REPOSITORIO>`. Confira com `git status` que arquivos gerados em `saida/` (inclusive `saida/.cache_perfis/`), caches, `.env`, `modelos/*/dados.json` e `modelos/importado_*` não serão enviados (veja `.gitignore`).

## Licença

A licença do projeto **ainda precisa ser definida** pelo mantenedor. Nenhum arquivo `LICENSE` foi adicionado ainda; antes de distribuir ou publicar o repositório, escolha uma licença e inclua o arquivo correspondente na raiz. Verifique também as licenças de terceiros embutidos no projeto (por exemplo, `web/vendor/`, o `perfis/k2pro/base.3mf` e fontes adicionadas em `fontes/`).
