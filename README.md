# Centro de Modelos

Gerador **local** de arquivos `.3mf` para impressão 3D, com uma galeria de modelos em formato de plugins: cada modelo define seus próprios campos e parâmetros, e a interface permite preencher os dados, enviar logos, escolher a fonte do texto, visualizar em 3D e gerar os arquivos já com o **perfil automático da Creality K2 Pro** embutido (ou em formato limpo, sob demanda). O `.3mf` sai pronto para abrir no **Creality Print 07.03.03.6461**; o projeto **não fatia nem gera G-code**.

O aplicativo roda inteiramente na sua máquina e abre no navegador em **http://127.0.0.1:8765** (sem servidor externo e sem enviar dados para a internet).

## Principais recursos

- **Galeria de modelos (plugins)** em `modelos/<id>/` (`modelo.json` + `gerador.py`), com o modelo base protegido `chaveiro_qr`; **formulário dinâmico** com campos condicionais (`incluir_*`), seleção de fonte (`GET /api/fontes`) e upload de logos.
- **Visualização somente 3D** (Three.js local): modo expandido (`F`/`Esc`), câmera preservada ao editar o mesmo item (reset por botão ou `R`), tema claro/escuro, miniaturas 3D na galeria e layout responsivo.
- **Acabamento vazado** de nome/logo como rebaixo raso (profundidade global limitada pela espessura; QR Code não tem vazado) e **modo "Selecionar face"** no 3D dos modelos importados.
- **Perfis automáticos K2 Pro**: Material (ABS, PETG, PLA) × Qualidade (Rápido, Normal, Qualidade), com regras declarativas por peça e template final cacheado; o 3MF é centralizado na mesa. O perfil interno `limpo` (sem configurações) continua aceito sob demanda.
- **Importação de STL/3MF** (schema 6; manifestos antigos migrados na inicialização) com escala, face por elemento, relevo/inlay/vazado, fonte, texto, logo e QR Code; **geração e download** individual dos `.3mf` e de todos os resultados em `.zip`.
- **Segurança local**: validação de `Host`/`Origin`, `Content-Type: application/json` nos POSTs, contenção de caminhos, limites de corpo e gravação atômica de estado.

Os detalhes técnicos (camadas, inventário de módulos, API HTTP, contrato de plugin, perfis/regras, schema, frontend e segurança) ficam em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md); o guia de uso da interface está em [`LEIA-ME.txt`](LEIA-ME.txt).

## Requisitos

- **Python 3.12 ou superior** (o CI testa Python 3.12 e 3.13 em Linux e Windows).
- Windows, Linux ou macOS.
- Navegador moderno com suporte a WebGL para a visualização 3D.
- **Creality Print 07.03.03.6461** (ou compatível) para abrir/fatiar o `.3mf` gerado com o perfil da K2 Pro.

## Instalação

```bash
git clone https://github.com/AndreValane/centro-de-modelos.git
cd centro-de-modelos

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux/macOS
# source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Para desenvolvimento (testes e lint), instale `requirements-dev.txt`, que já inclui as dependências de runtime:

```bash
python -m pip install -r requirements-dev.txt
```

As versões das dependências diretas estão fixadas em `requirements.txt` e `requirements-dev.txt`.

## Execução

```bash
python app.py
```

No Windows também é possível dar dois cliques em `abrir_centro.bat`. O servidor sobe por padrão em **http://127.0.0.1:8765** e abre o navegador automaticamente. Os arquivos gerados são gravados em `saida/` (ignorada pelo Git, exceto `saida/.gitkeep`), junto com o cache de templates de perfil em `saida/.cache_perfis/`.

Opções úteis:

```bash
python app.py --port 9000       # outra porta (se estiver ocupada, tenta a próxima)
python app.py --no-browser      # não abre o navegador
python app.py --host 127.0.0.1  # interface de rede (padrão: somente local)
```

### CLI do chaveiro QR

```bash
python gerar_chaveiro.py                     # padrão: abs_normal (ABS — Normal)
python gerar_chaveiro.py --perfil pla_rapido # PLA — Rápido
python gerar_chaveiro.py --perfil limpo      # 3MF sem configurações de impressão
```

Sem `--perfil`, é usado `abs_normal`. A CLI delega para o mesmo serviço de geração da API (`servicos/geracao.py`), lê os parâmetros e itens salvos em `modelos/chaveiro_qr/dados.json` e grava um `.3mf` por item em `saida/`. Se `dados.json` ainda não existir, o modelo usa `parametros_padrao`, mas não há itens para gerar até que você crie e salve itens pela interface.

Os perfis, regras e o formato dos arquivos de `perfis/` estão descritos em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

## Estrutura mínima

```text
app.py                 # entrada: argumentos, migração de importados e servidor local
gerar_chaveiro.py      # CLI do chaveiro_qr (usa servicos/geracao.py)
servidor/              # camada HTTP: rotas por domínio, respostas, erros
servicos/              # casos de uso: catálogo, estado, perfis, geração, importação, logos, arquivos, fontes
nucleo/                # domínio sem HTTP: manifestos, perfis/regras, malha/3MF, relevo, plugins, estado...
modelos/<id>/          # plugins: modelo.json + gerador.py + assets + dados.json local
perfis/                # k2pro/base.3mf, materiais/*.json, qualidades/*.json, regras.json
web/                   # interface estática modular: index.html, style.css, js/ e vendor/ (Three.js)
logos/                 # logos enviadas pela interface
fontes/                # pode receber fontes .ttf/.otf; hoje contém apenas README.md
tests/                 # testes automatizados (pytest)
docs/                  # documentação técnica (ARQUITETURA.md)
saida/                 # .3mf gerados + .cache_perfis/ (ignorados pelo Git)
```

A direção das dependências é `web/` → `servidor/` → `servicos/` → `nucleo/` + plugins em `modelos/`. O inventário completo de módulos está em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

### Dados locais e Git

- `modelos/*/dados.json` (estado salvo do usuário), `modelos/importado_*/` (modelos criados pela importação) e `saida/*` (incluindo `saida/.cache_perfis/`) são **dados locais gerados em runtime** e estão no `.gitignore`; não devem ser versionados.
- O `chaveiro_qr` funciona sem `dados.json` graças a `parametros_padrao` no manifesto; os itens podem ser criados e salvos pela interface.
- Manifestos importados de schemas anteriores são migrados automaticamente até o **schema 6** no início do `app.py`; as migrações 4→5 e 5→6 ajustam apenas o manifesto, **sem reescrever `dados.json`**; `nucleo/estado.py::carregar_estado` mescla defaults ausentes do manifesto em memória sem sobrescrever valores já salvos.

## Testes e lint

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
```

O GitHub Actions (`.github/workflows/ci.yml`) executa lint e testes em `ubuntu-latest` e `windows-latest` com Python 3.12 e 3.13 a cada push ou pull request para `main`.

## Como adicionar modelos

Crie `modelos/<id>/modelo.json` e `modelos/<id>/gerador.py` seguindo o contrato de `visualizar()` e `gerar()`. O guia completo — esquema do manifesto, tipos de campo (incluindo `fonte`), campos/parâmetros, acabamento vazado, helpers do núcleo, importação de STL/3MF (schema 6), fluxo manual, exemplo `placa_nome`, checklist e solução de problemas — está em [`AGENTES.md`](AGENTES.md).

Para **fontes**, coloque arquivos `.ttf`/`.otf` redistribuíveis em `fontes/`, mantendo o arquivo de licença correspondente. Eles passam a aparecer automaticamente no seletor de fonte (`GET /api/fontes`), sem reiniciar nem editar manifestos. A pasta hoje contém apenas `README.md`; o aplicativo também lista as fontes instaladas no sistema. Veja [`fontes/README.md`](fontes/README.md) e, para resolução/diretórios extras, [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

## Documentação

- [`LEIA-ME.txt`](LEIA-ME.txt) — guia do usuário da interface (uso, importação, personalização, perfis, erros comuns).
- [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md) — fonte técnica única: camadas, módulos, fluxo HTTP, contrato de plugin, estado/cache, API HTTP, perfis/regras, vazado, schema/migração, frontend, segurança e testes/CI.
- [`AGENTES.md`](AGENTES.md) — guia de quem cria ou adapta modelos e plugins.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — fluxo de desenvolvimento, testes/lint, branches, commits e checklist de PR.
- [`fontes/README.md`](fontes/README.md) — nota sobre a pasta de fontes.

## Repositório no GitHub

O projeto está publicado em **https://github.com/AndreValane/centro-de-modelos.git** (branch `main`); o remoto `origin` já está configurado neste clone.

```bash
git clone https://github.com/AndreValane/centro-de-modelos.git
```

Confira com `git status` que arquivos gerados em `saida/` (inclusive `saida/.cache_perfis/`), caches, `.env`, `modelos/*/dados.json` e `modelos/importado_*` não são enviados (veja `.gitignore`).

## Licença

O repositório é público, mas a licença do projeto **ainda precisa ser definida** pelo mantenedor: nenhum arquivo `LICENSE` foi adicionado. Ao definir a licença, inclua o arquivo correspondente na raiz e verifique as licenças de terceiros embutidos no projeto (por exemplo, `web/vendor/`, `perfis/k2pro/base.3mf` e fontes adicionadas em `fontes/`).
