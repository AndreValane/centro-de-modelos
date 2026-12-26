# Guia para agentes — adicionar modelos ao Centro de Modelos

Este documento explica, de ponta a ponta, como adicionar um novo modelo personalizável à galeria do
**Centro de Modelos** (`<pasta-do-projeto>\Gerador`). Vale para um agente LLM ou para uma pessoa.
O exemplo de referência completo é o plugin `modelos/chaveiro_qr/`.

Há dois caminhos para adicionar um modelo:

- **Automático (STL/3MF)** — pela interface (botão **Importar STL / 3MF**) ou por `POST /api/importar`.
  O núcleo cria `modelos/importado_<slug>/` com `base.stl` normalizado, manifesto, estado inicial e um
  `gerador.py` fino que delega para `nucleo/importado.py`. O modelo entra na galeria com preview 3D,
  escala percentual e personalização opcional de **nome, logo e QR Code**, cada elemento na sua própria
  face (seletor ou modo explícito **“Selecionar face”** no 3D), com **inlay rente automático** quando o
  relevo saliente ultrapassaria z < 0, além de **acabamento vazado** (rebaixo raso) para nome/logo, com
  profundidade global `vazado_profundidade_mm` (padrão 0,8 mm), **fonte** via `/api/fontes` e rótulo
  "Tamanho do texto (mm)" (schema **6**; seção 6).
- **Manual (plugin personalizado)** — criar `modelos/<id>/modelo.json` + `gerador.py` seguindo as seções
  2 a 5 e 7 a 9. Também é o caminho para recursos além da personalização automática (furos, rebaixos
  manuais, posições/lógicas próprias; seção 6.6), para formatos além de STL/3MF (OBJ, STEP, SCAD) e para
  lógica paramétrica própria.

Fontes de referência: [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md) é a fonte técnica única (camadas,
inventário de módulos, fluxo HTTP, contrato de plugin, estado/cache, API HTTP, perfis/valores/regras,
relevo/vazado, schema/migração, frontend, segurança e testes/CI); [`LEIA-ME.txt`](LEIA-ME.txt) é o guia
do usuário; [`CONTRIBUTING.md`](CONTRIBUTING.md) descreve o fluxo de desenvolvimento.

---

## 1. Visão rápida para autores de plugin

- Um modelo é uma pasta `modelos/<id>/` com `modelo.json` (manifesto) e `gerador.py` (plugin), mais
  assets opcionais e `dados.json` local (ignorado pelo Git). Modelos importados usam
  `modelos/importado_<slug>/` (também local, ignorado pelo Git).
- Camadas: `servidor/` (HTTP fino, rotas por domínio) → `servicos/` (casos de uso) → `nucleo/`
  (domínio sem HTTP) + plugins em `modelos/`; `web/` é a interface estática modular (`web/js/` sem
  bundler, Three.js local em `web/vendor/`).
- Em `POST /api/modelos/<id>/preview`, `servicos.geracao.previsualizar` chama `plugin.visualizar` e
  converte exceções do plugin em HTTP 400. Em `POST /api/modelos/<id>/gerar`, o serviço salva o estado,
  calcula nomes únicos, calcula o contexto da peça, obtém o template final do perfil (`None` no perfil
  interno `limpo`) e chama `plugin.gerar` para cada item; a resposta HTTP 200 traz `ok: false` e `erros[]`
  se algum item falhar. `GET /api/modelos` devolve os manifestos e o estado carregado de cada modelo.
- O backend continua devolvendo `frente`/`verso` no payload de `visualizar`, mas a interface exibe
  somente `vista3d`; `frente`/`verso` permanecem no contrato de `visualizar()` para plugins/testes.
- Perfis de impressão: dados em `perfis/k2pro/base.3mf`, `perfis/materiais/*.json`,
  `perfis/qualidades/*.json` e `perfis/regras.json`; o template final por item é cacheado em
  `saida/.cache_perfis/<sha1>.3mf`. O padrão é `abs_normal` (ABS — Normal); `limpo` é interno e não
  aparece no catálogo.
- Para camadas, inventário de módulos, fluxo HTTP, API completa, estado/cache, perfis/valores/regras,
  schema/migração, frontend, segurança e testes, consulte [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).
- Regra de ouro: **não altere** `app.py`, `nucleo/`, `perfis/` (incluindo `perfis/k2pro/base.3mf` e os
  JSONs de material/qualidade/regras) nem arquivos de outros modelos sem necessidade. Para mudar
  comportamento de impressão, edite/crie os JSONs em `perfis/`; um modelo vive isolado em
  `modelos/<id>/`.

---

## 2. Estrutura obrigatória e registro do modelo

```text
modelos/
  <id>/
    modelo.json      # obrigatório: manifesto + esquema de campos/parâmetros
    gerador.py       # obrigatório: plugin com visualizar() e gerar()
    dados.json       # criado automaticamente pelo servidor (estado padrão)
    <assets>         # opcional: base.stl, miniatura etc.
```

Modelos criados pelo fluxo automático (seção 6) já vêm assim em `modelos/importado_<slug>/`, com
`base.stl` normalizado, `schema_modelo: 1`, `motor: "malha"`, `layout: "flexivel"`, `tipo_peca:
"importado"`, `schema_importado: 6`, sem `template` e com `gerador.py` fino que chama
`nucleo.importado.visualizar_importado` / `gerar_importado`.

**Como o registro funciona** (`nucleo/manifestos.py`, `nucleo/plugins.py`, `nucleo/estado.py`; fachada
`nucleo/modelos.py`):

- `nucleo.manifestos.listar_manifestos()` percorre `modelos/*/` em ordem alfabética e lê
  `modelos/<pasta>/modelo.json`. JSON inválido imprime um AVISO e ignora a pasta. Se faltar `"id"`, usa o
  nome da pasta. Preenche **em memória** (sem gravar arquivos) os defaults de capacidade:
  `schema_modelo = 1`; `motor = "malha"` se existir `base.stl` na pasta, senão `"placa"`; e
  `layout = "flexivel"` se `motor == "malha"`, senão `"fixo"`. O manifesto é validado por
  `nucleo.validacao.validar_manifesto`; manifestos inválidos são ignorados com AVISO.
- O `id` em `modelo.json` deve ser igual ao nome da pasta e casar com `[A-Za-z0-9_-]+` (sem acentos,
  espaços ou pontos). `obter_manifesto(id)` valida isso.
- `nucleo.plugins.carregar_plugin()` importa `modelos/<id>/gerador.py` com um nome de módulo próprio,
  garante a raiz do projeto no `sys.path` e mantém um registry com cache por `(caminho absoluto,
  mtime_ns, tamanho)`: o módulo só é reexecutado quando o arquivo muda. O contrato `visualizar`/`gerar` é
  validado (funções existentes e chamáveis; senão `PluginInvalido`). `invalidar_cache_plugins(prefixo)` é
  chamado na exclusão do modelo. Evite estado global mutável no módulo do plugin (ele pode ser
  compartilhado entre requisições enquanto não muda).
- **Estado**: o campo opcional `estado` do manifesto é sempre resolvido **dentro da pasta do modelo** por
  `nucleo.estado.caminho_estado`: ausente/vazio → `<pasta>/dados.json`; `"modelos/<id>/dados.json"`
  (legado) é mapeado para `<pasta>/dados.json`; caminhos absolutos, com drive ou com `..` são rejeitados
  (`Validacao`); outros relativos usam `safe_join(pasta, rel)`. O formato canônico é sempre
  `{"parametros": {...}, "itens": [...]}`, gravado com **escrita atômica** (temporário no mesmo diretório
  + `os.replace`) e **lock (`RLock`) por pasta de modelo**. Sem arquivo salvo, o núcleo devolve
  `{"parametros": dict(manifest.get("parametros_padrao") or {}), "itens": []}` — por isso o `chaveiro_qr`
  (que declara `parametros_padrao`) funciona em um clone novo sem `dados.json`.
- **Defaults em estados antigos**: `carregar_estado(manifest)` sempre mescla os defaults do manifesto
  (`parametros_padrao` e, em `parametros[]`, `default`/`padrao`) com o estado carregado, **sem
  sobrescrever** valores já salvos e sem reescrever o arquivo. É o que faz `vazado_profundidade_mm`
  (padrão 0,8) aparecer em um `dados.json` sem essa chave.
- **Estado legado**: `carregar_estado(manifest)` aceita o objeto canônico ou o formato plano antigo
  (`{...parâmetros, "variantes": [...]}` → `parametros` = demais chaves, `itens` = `variantes`). Se o
  `dados.json` canônico não existir, procura candidatos legados apenas para os modelos listados em
  `LEGADO_POR_MODELO` (`chaveiro_qr` → `variantes_backup_v1.json` e `variantes.json` na raiz), normaliza,
  **grava no caminho canônico** e retorna; falha em legado inválido vira AVISO e tenta o próximo.
  `salvar_estado` sempre grava `{"parametros", "itens"}` (via hooks do plugin se existirem, senão JSON
  direto).
- **`template`**: campo **legado/opcional**. Manifestos novos (`chaveiro_qr` e importados novos) **não**
  declaram `template`; importados migrados antigos podem conservar o campo legado, que é ignorado pela
  geração via perfil. `nucleo.manifestos.caminho_template(manifest)` ainda resolve o caminho relativo à
  raiz para chamadas diretas/testes. Na interface/API/CLI, o template de geração vem sempre do **perfil
  escolhido**: `servicos.geracao` calcula o contexto da peça e gera/reutiliza o template final cacheado
  em `cfg.perfis_cache_dir` (`saida/.cache_perfis/`); o perfil interno `limpo` passa `None` (3MF limpo).
  O plugin precisa aceitar `caminho_template=None` e não deve montar/ler template por conta própria.
- **`tipo_peca`** (opcional, string): `"chaveiro"` ou `"importado"`. O `chaveiro_qr` declara
  `"tipo_peca": "chaveiro"` e os importados novos declaram `"tipo_peca": "importado"`; se ausente (ex.:
  importados migrados antigos), `servicos.regras_impressao.classificar_tipo_peca` infere por id/motor
  (`chaveiro_qr`/`motor: "placa"` → `"chaveiro"`; `motor: "malha"` → `"importado"`; senão `"generico"`).
  Usado pelas regras declarativas de impressão.
- **`prefixo_arquivo`**: prefixo dos arquivos gerados (padrão: o `id`; último recurso `"modelo"`).
  `manifestos.nomes_arquivos()` monta `<prefixo>_<slug(item.arquivo ou item.nome ou nome do modelo)>.3mf`;
  `slug()` remove acentos, troca o que não for `[A-Za-z0-9_-]` por `_` e usa um padrão se ficar vazio.
  Nomes repetidos (sem diferenciar maiúsculas) recebem `_2`, `_3`, ...: `chaveiro_Ricardo_Maroquio_2.3mf`.

---

## 3. Esquema do `modelo.json`

Campos de topo:

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | string | Identificador único (`[A-Za-z0-9_-]+`), igual ao nome da pasta. |
| `nome` | string | Nome exibido na galeria. |
| `descricao` | string | Texto curto exibido no cartão do modelo. |
| `icone` | string | Emoji ou texto curto do ícone (fallback quando não há foto 3D gerada nem `miniatura`). |
| `miniatura` | string (opcional) | URL da imagem usada como miniatura no cartão/cabeçalho (ex.: `"/logos/foo.png"` ou `https://...`). O frontend aceita caminhos iniciados por `/` (exceto `//`) ou `http(s)://` via `urlSegura`. Prioridade: foto 3D gerada → `miniatura` → `icone`/inicial. |
| `schema_modelo` | inteiro (opcional) | Versão do formato do modelo (atual **1**). `listar_manifestos()` assume `1` quando ausente; os manifestos atuais declaram explicitamente. |
| `motor` | string (opcional) | `"placa"` (extrusão em camadas, `vista3d` tipo `"placa"`, ex.: `chaveiro_qr`) ou `"malha"` (malha arbitrária/importados). Se ausente, `listar_manifestos()` usa `"malha"` quando existe `base.stl` na pasta e `"placa"` caso contrário. |
| `layout` | string (opcional) | `"fixo"` (ex.: `chaveiro_qr`, sem checkboxes condicionais) ou `"flexivel"` (importados, com `incluir_nome`/`incluir_logo`/`incluir_qr` e seletores de face). Se ausente, `"flexivel"` para `motor == "malha"` e `"fixo"` para `"placa"`. |
| `estado` | string (opcional) | Caminho do JSON de estado, sempre dentro da pasta do modelo; padrão `modelos/<id>/dados.json`. Conteúdo canônico `{"parametros", "itens"}`. |
| `template` | string (opcional/legado) | 3MF base no manifesto, usado apenas por `caminho_template(manifest)` em chamadas diretas. Manifestos novos (`chaveiro_qr` e importados novos) **não** o declaram; importados migrados antigos podem mantê-lo. A geração via interface/API/CLI usa o template final do **perfil** escolhido (`None` para o perfil interno `limpo`). |
| `tipo_peca` | string (opcional) | `"chaveiro"` ou `"importado"`; orienta `servicos.regras_impressao.classificar_tipo_peca` e as regras declarativas. O `chaveiro_qr` e os importados novos declaram explicitamente; importados migrados antigos podem não ter (tipo inferido). |
| `prefixo_arquivo` | string (opcional) | Prefixo dos `.3mf` gerados. |
| `protegido` | booleano (opcional) | `true` impede a exclusão do modelo pela interface/API (`DELETE /api/modelos/<id>` → HTTP 400 "Este modelo é protegido e não pode ser excluído."). O `chaveiro_qr` declara `true` e também é protegido pelo id base. |
| `parametros_padrao` | objeto (opcional) | Valores iniciais dos parâmetros quando ainda não há estado salvo (`chaveiro_qr` declara os parâmetros completos, incluindo `vazado_profundidade_mm: 0.8`, permitindo funcionar sem `dados.json`). Defaults ausentes em estados antigos são mesclados em memória por `carregar_estado`. |
| `schema_importado` | inteiro (opcional) | Versão do formato dos modelos importados (atual **6**). Presente em `importado_*`; `atualizar_modelos_importados()` aplica passos versionados (`_PASSOS_MIGRACAO`): schemas 0–3 recalculam `campos`/`parametros` e reescrevem `dados.json` (herdando `superficie`); 4→5 e 5→6 só ajustam o manifesto, **sem reescrever `dados.json`** (detalhes na seção 6.4). Plugins manuais que usam `base.stl` devem declarar `"schema_importado": 6` para a migração ignorá-los. |
| `campos` | lista | Campos por item (nome, QR, logo, texto...). |
| `parametros` | lista | Ajustes globais (dimensões, espessura, resolução...). |

Cada entrada de `campos[]` / `parametros[]` aceita:

| Chave | Uso |
|---|---|
| `id` | Nome da chave no dicionário `parametros`/`item` dentro do plugin. |
| `rotulo` | Texto do formulário. |
| `tipo` | `"texto"`, `"numero"`, `"checkbox"`, `"select"`, `"logo"` ou `"fonte"` (seletor alimentado por `GET /api/fontes`; valor = caminho absoluto `.ttf`/`.otf` com `/`, ou `""` = automático). |
| `multilinha` | (texto) `true` permite várias linhas; `\n` força quebra. |
| `obrigatorio` | `true` marca o preenchimento como obrigatório na interface (e o plugin deve validar!). |
| `placeholder` | Texto de exemplo dentro do campo. |
| `ajuda` | Dica exibida abaixo do campo. |
| `min`, `max`, `passo` | (numero) limites e incremento. |
| `opcoes` | (select) lista `[{"valor": ..., "rotulo": "..."}]`. Em `tipo: "fonte"` é opcional: por padrão as opções vêm de `GET /api/fontes`; se informadas, servem de fallback quando o endpoint não retorna fontes. |
| `grupo` | (opcional) nome da seção do formulário. O frontend (`anexarCamposAgrupados` em `web/js/componentes/campos.js`) insere um subtítulo `<h4 class="grupo-campos">` sempre que `grupo` muda de valor. |
| `padrao` | (opcional) valor inicial usado pelo frontend ao criar um **novo item** (`itemPadrao` em `web/js/modelo.js`): número para `numero`, booleano para `checkbox`, `valor` da opção para `select`, string para `fonte` (vazio = padrão automático) e demais. `default` aparece nos manifestos gerados com o mesmo valor, mas o frontend lê `padrao` (com fallback para `valor_padrao`). |

Observações: `"logo"` é um caminho relativo à raiz (`"logos/arquivo.svg"`) ou vazio; os plugins devem
resolvê-lo com `nucleo.caminhos.caminho_logo` (rejeita caminhos fora de `logos/`). `"fonte"` é um caminho
absoluto `.ttf`/`.otf` (normalizado com `/`) ou `""` (automático); resolva com
`nucleo.fontes.resolver_fonte` / `imagem.carregar_fonte`, que rejeitam caminhos fora de `fontes/`, dos
diretórios do sistema e de `CENTRO_MODELOS_FONTES_DIRS`. `"checkbox"` chega como booleano. Valores de
`select` podem chegar como número ou texto — converta com `float()`/`int()`. Campos extras no manifesto
(ex.: `"licenca"`, `"fonte_url"`) são preservados e visíveis na API; use-os para registrar procedência.

**Campos condicionais (frontend, `web/js/modelo.js` e `componentes/itens.js`)**: **qualquer** checkbox
cujo id comece com `incluir_` (`PREFIXO_CONTROLE_INCLUSAO` em `web/js/config.js`; `eControleInclusao`)
e que tenha `grupo` controla a visibilidade dos demais campos do mesmo `grupo`
(`gruposCondicionais`/`atualizarCamposCondicionaisFormulario`). Enquanto o checkbox está desmarcado, os
campos dependentes do grupo ficam com `hidden = true`; o título `<h4>` e o próprio checkbox continuam
visíveis. Ao marcar/desmarcar, só a visibilidade muda na hora (o formulário não é recriado) e os
**valores já preenchidos são preservados** no item. O `chaveiro_qr` (`layout: "fixo"`) não tem esses
checkboxes e não é afetado.

Exemplo resumido do manifesto do `chaveiro_qr` (o arquivo real está em `modelos/chaveiro_qr/modelo.json`;
os grupos `Peça` e `Acabamento` têm 6 campos e há a lista completa de parâmetros, incluindo `fonte`,
`vazado_profundidade_mm` e `parametros_padrao` completos; `protegido: true`, `tipo_peca: "chaveiro"` e
**sem** `"template"`):

```json
{
  "id": "chaveiro_qr",
  "nome": "Chaveiro QR",
  "descricao": "Chaveiro com QR Code na frente e logo + nome na face de baixo.",
  "icone": "🔑",
  "protegido": true,
  "schema_modelo": 1,
  "motor": "placa",
  "layout": "fixo",
  "tipo_peca": "chaveiro",
  "prefixo_arquivo": "chaveiro",
  "parametros_padrao": {"largura": 40, "altura": 57, "espessura": 4, "nome_mm": 7,
                         "fonte": "", "vazado_profundidade_mm": 0.8, "...": "..."},
  "campos": [
    {"id": "nome", "rotulo": "Nome", "tipo": "texto", "grupo": "Peça", "multilinha": true,
     "obrigatorio": false, "placeholder": "Ex.: Ricardo Maroquio",
     "ajuda": "Quebra linha automaticamente. Use \\n para forçar uma quebra.", "padrao": ""},
    {"id": "qr", "rotulo": "Link do QR Code", "tipo": "texto", "grupo": "Peça", "obrigatorio": true,
     "placeholder": "https://...", "padrao": ""},
    {"id": "logo", "rotulo": "Logo", "tipo": "logo", "grupo": "Peça", "obrigatorio": false,
     "ajuda": "SVG ou PNG. Deixe vazio para gerar sem logo.", "padrao": ""},
    {"id": "arquivo", "rotulo": "Nome do arquivo (opcional)", "tipo": "texto", "grupo": "Peça",
     "obrigatorio": false, "placeholder": "Automático", "padrao": ""},
    {"id": "acabamento_nome", "rotulo": "Acabamento do nome", "tipo": "select", "grupo": "Acabamento",
     "opcoes": [{"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
                {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}],
     "default": "filamento", "padrao": "filamento",
     "ajuda": "Vazado faz um rebaixo raso na face de baixo (não é furo passante)..."},
    {"id": "acabamento_logo", "rotulo": "Acabamento da logo", "tipo": "select", "grupo": "Acabamento",
     "opcoes": [{"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
                {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}],
     "default": "filamento", "padrao": "filamento",
     "ajuda": "Vazado faz um rebaixo raso na face de baixo (não é furo passante)..."}
  ],
  "parametros": [
    {"id": "largura", "rotulo": "Largura (mm)", "tipo": "numero", "min": 20, "max": 200, "passo": 0.5},
    {"id": "altura", "rotulo": "Altura (mm)", "tipo": "numero", "min": 20, "max": 250, "passo": 0.5},
    {"id": "espessura", "rotulo": "Espessura (mm)", "tipo": "numero", "min": 1, "max": 20, "passo": 0.5},
    {"id": "nome_mm", "rotulo": "Tamanho do texto (mm)", "tipo": "numero", "min": 1, "max": 30, "passo": 0.5},
    {"id": "fonte", "rotulo": "Fonte do texto", "tipo": "fonte", "padrao": ""},
    {"id": "logo_mm", "rotulo": "Tamanho da logo (mm)", "tipo": "numero", "min": 2, "max": 100, "passo": 0.5},
    {"id": "vazado_profundidade_mm", "rotulo": "Profundidade do vazado (mm)", "tipo": "numero",
     "min": 0.2, "max": 5, "passo": 0.1, "default": 0.8, "padrao": 0.8,
     "ajuda": "Profundidade do rebaixo para nome/logo com acabamento vazado. É limitada automaticamente pela espessura da placa para sobrar parede (mínimo 0,4 mm)."},
    {"id": "resolucao_px_por_mm", "rotulo": "Resolução da malha", "tipo": "select", "opcoes": [
      {"valor": 6, "rotulo": "6 px/mm — arquivo menor"},
      {"valor": 8, "rotulo": "8 px/mm — padrão (0,125 mm)"},
      {"valor": 10, "rotulo": "10 px/mm — mais detalhe (arquivo maior)"}
    ]}
  ]
}
```

O manifesto do `chaveiro_qr` **não** tem `"estado"` (usa o padrão `modelos/chaveiro_qr/dados.json`) nem
`"template"`; como tem `parametros_padrao`, funciona em um clone novo sem `dados.json`, e o estado sem
`vazado_profundidade_mm` recebe 0,8 em memória pelo merge de defaults de `carregar_estado`.

**Compatibilidade do `chaveiro_qr` no `gerador.py`**: `carregar_estado` aceita o formato canônico e o
formato plano antigo, e `salvar_estado` grava sempre o canônico; `_normalizar_item` aceita o alias
`texto_nome` quando `nome` está vazio/ausente (além de `qr` e `logo`, convertidos para string), as flags
opcionais `incluir_nome`, `incluir_logo`, `incluir_qr` (quando **ausentes** valem `True`; quando `False`,
o elemento correspondente é pulado; strings `"1"/"true"/"sim"/"s"/"yes"/"on"` valem `True`) e
`acabamento_nome`/`acabamento_logo` (`"vazado"`/`"vazada"` sem diferenciar caixa/acentos → `"vazado"`
rebaixo raso; qualquer outro valor → `"filamento"`). O `chaveiro_qr` aceita `caminho_template=None` e gera
3MF limpo nesse caso (com perfil, recebe o template final gerado pelo motor de perfis); `fonte`
vazia/`auto` usa a fonte automática via `nucleo.fontes`.

---

## 4. Contrato do `gerador.py`

### Funções obrigatórias

```python
def visualizar(parametros: dict, item: dict) -> dict: ...
def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None) -> dict: ...
```

- `visualizar(parametros, item)` **não grava arquivos** e deve funcionar também com `item` vazio ou
  incompleto (use padrões; só levante `ValueError` se faltar algo realmente indispensável, como um campo
  obrigatório sem valor). Chame-a com `parametros={}`, `item={}` nos testes.
- `gerar(...)` recebe `caminho_template` que pode ser **`None`** (perfil interno `limpo`): repasse-o sem
  alterar para `nucleo.tresmf.escrever_3mf`/`escrever_3mf_generico`, que nesse caso geram um 3MF limpo do
  zero. Quando não for `None`, é o caminho absoluto do **template final** `.3mf` do perfil escolhido, já
  ajustado ao contexto daquele item e cacheado em `saida/.cache_perfis/`. A camada de serviço
  (`servicos.geracao._template_do_item` → `servicos.regras_impressao.contexto_peca` →
  `servicos.perfis.template_para_geracao` → `nucleo.perfis_impressao.gerar_template_cache`) ignora o campo
  `template` do manifesto para escolher/montar o template. O plugin não deve ler
  nem montar um template próprio por conta própria.
- `gerar(...)` grava `<dir_saida>/<nome_arquivo>` (se `nome_arquivo` vier `None`, gere um nome com
  `nucleo.modelos.slug`; garanta a extensão `.3mf`) e retorna:

```python
{
  "arquivo": "placa_Ana.3mf",          # só o nome do arquivo (vai para /saida/<arquivo>)
  "caminho": r"...\saida\placa_Ana.3mf",  # opcional
  "verts": 12345, "tris": 24680,
  "tamanho_mb": round(os.path.getsize(destino) / 1e6, 2),
  "avisos": [...], "info": [...],      # info é opcional para o app, mas recomendado
}
```

- Erros esperados (campo obrigatório vazio, medida inválida, arquivo base ausente, espessura insuficiente
  para rebaixo vazado) devem virar `ValueError("mensagem amigável em português")`. O servidor converte:
  `previsualizar` → `Validacao` (HTTP 400) com a mensagem; `gerar_modelos` captura falhas por item em
  `erros[]` (HTTP 200 com `ok: false`); manifesto/plugin inválido ao carregar pode virar 500.
- O servidor já faz por você: salvar o estado antes de gerar, calcular nomes únicos, servir o download,
  gravar logos enviadas em `logos/`, validar o JSON e capturar exceções por item. O plugin não deve mexer
  no estado nem renomear arquivos por conta própria. O estado é gravado pelo núcleo com escrita atômica
  e lock por modelo (`nucleo/estado.py`); o registry de plugins (`nucleo/plugins.py`) cacheia o módulo
  por mtime/tamanho e valida o contrato.

### Funções opcionais de estado

```python
def carregar_estado(caminho) -> dict: ...   # retorna {"parametros": {...}, "itens": [...]}
def salvar_estado(caminho, estado) -> None: ...
```

O formato canônico é sempre `{"parametros": {...}, "itens": [...]}` em `modelos/<id>/dados.json` (ou no
caminho relativo de `estado`, sempre resolvido dentro da pasta do modelo). O `chaveiro_qr` implementa
esses hooks para aceitar o formato plano legado (parâmetros na raiz + chave `variantes`) na leitura e
**sempre gravar o canônico**. Se o seu modelo não precisa de compatibilidade, **não implemente**: o
núcleo grava/lê o canônico sozinho e ainda converte automaticamente um estado legado dos modelos em
`LEGADO_POR_MODELO` (hoje só `chaveiro_qr`) quando o `dados.json` canônico falta, salvando-o no caminho
canônico. Hooks `carregar_estado` são chamados quando o arquivo existe; `salvar_estado` recebe o estado
já normalizado `{"parametros", "itens"}` e deve gravar no caminho temporário recebido (o núcleo troca por
`os.replace`).

### Retorno de `visualizar`

| Chave | Obrigatória? | Conteúdo |
|---|---|---|
| `frente` | opcional (mantida no contrato) | data URL PNG da face de cima (ou `None`). O backend continua devolvendo, mas a UI mostra somente 3D. |
| `verso` | opcional (mantida no contrato) | data URL PNG da face de baixo (ou `None`). Continua no payload, mas a UI mostra somente 3D. |
| `vista3d` | **obrigatória** para modelos 3D | Um dos dois formatos abaixo; é o que a interface exibe. |
| `info` | recomendada | Lista de strings com medidas/diagnóstico. |
| `avisos` | recomendada | Lista de strings com alertas amigáveis (dimensões estouradas, logo ausente...). |
| `arquivo_sugerido` | recomendada | Nome sugerido, ex. `"placa_Ana.3mf"` (use `slug`). |

#### Formato (a): `vista3d` do tipo `"placa"` (extrusão em camadas)

```python
vista3d = {
  "tipo": "placa",
  "largura": 40.0, "altura": 57.0, "espessura": 4.0,   # mm
  "contorno": [[x, y], ...],                            # polígono externo, mm
  "furos": [[[x, y], ...], ...],                        # 0..N polígonos de furos
  "textura_topo": preview.textura_topo_data_url(placa, topo),  # RGBA, placa.shape
  "textura_base": preview.textura_base_data_url(placa, base),  # RGBA, já espelhada como impressa
}
```

- Coordenadas em **mm**; `y` medido **a partir do topo** da placa (igual às máscaras `(H, W)`). O
  visualizador converte para a cena 3D. `contorno`/`furos` só servem para desenhar a silhueta precisa; a
  geometria real vem das máscaras.
- As texturas têm exatamente o tamanho da placa em pixels (`W = round(largura*res)`,
  `H = round(altura*res)`) e **transparência fora da silhueta** (inclusive dentro dos furos).
- `topo`: tinta = 2º filamento visto de cima. `base`: passe a máscara `base` **como está no mundo**
  (espelhada em X no caso do chaveiro) — o helper não desespelha; quem desespelha é
  `preview.preview_verso` (faz `base[:, ::-1]`), para o verso aparecer legível ao virar a peça.

#### Formato (b): `vista3d` do tipo `"malha"` (geometria arbitrária)

```python
vista3d = {
  "tipo": "malha",
  "vertices": [[x, y, z], ...],           # mm, mesma malha do 3MF
  "triangulos": [[a, b, c], ...],         # índices em vertices
  "cores": ["#rrggbb", ...],              # uma cor por triângulo (mesma ordem)
  # opcionais (usados pela seleção de face no 3D nos importados):
  "faces": [{"indice": 0, "rotulo": "Face 1 — topo (+Z) · ...", "normal": [0, 0, 1],
             "centro": [x, y, z], "area": 123.4}, ...],
  "ids_faces": [0, -1, 0, ...],           # mesmo tamanho de triangulos; face ou -1
}
```

Use-o para modelos não extrudados (STL/OBJ/3MF importados, peças paramétricas, boleanos). Derive as
cores do `paint` (`"4"` → filamento 1, `"8"` → filamento 2) ou de atributos da malha. Converta arrays
NumPy para listas Python antes de retornar. A barra de seleção de face e o destaque no 3D só aparecem se
`faces` e `ids_faces` existirem e não forem vazios (e houver campos `superficie_*`); sem eles, o modelo
funciona normalmente sem clique em face. O frontend converte os vértices para o padrão Y-up do Three.js
`(x, z, -y)`.

### Helpers do núcleo

- **Caminhos/segurança** (`nucleo.caminhos`): `safe_join(base, rel)` resolve um caminho relativo dentro
  de `base` rejeitando traversal/percent-encoding/absolutos/barras invertidas; `caminho_logo(rel,
  logos_dir=..., raiz=...)` aceita `logos/<arquivo>`, `<arquivo>` ou absoluto dentro de `logos/` e retorna
  `""` se for proibido; `id_valido`, `slug`, `esta_dentro`, `caminho_relativo`.
- **Fontes** (`nucleo.fontes`): `listar_fontes(cfg)` → `[{"valor", "rotulo"}]`; `listar_com_padrao(cfg)` →
  `(lista, padrao)`; `fonte_padrao(cfg)`; `resolver_fonte(valor, cfg)` → caminho seguro ou `None` (aceita
  `""`/`None`/`"auto"`); cache thread-safe por diretórios + assinatura dos arquivos; diretórios extras por
  `cfg.fontes_dirs_override`/`fontes_dirs_sistema` ou `CENTRO_MODELOS_FONTES_DIRS` (separado por
  `os.pathsep`). `nucleo.imagem.carregar_fonte(cfg, tamanho, avisos=None)` já aplica a resolução segura e
  cai para a fonte padrão com aviso.
- **Utilidades** (`nucleo.util`): `fmt(x, nd=2)` (vírgula decimal), `coerce_bool`/`para_bool`,
  `json_limpo`, `garantir_extensao`.
- **Estado/cache** (`nucleo.estado`, `nucleo.cache`, `nucleo.plugins`): `escrever_json_atomico(caminho,
  dados)`, `escrita_atomica(caminho, escritor)`, `obter_lock`, `CacheLRU`/`registrar_cache`/
  `invalidar_caminho`, `invalidar_cache_plugins(prefixo)`.
- **Preview** (`nucleo.preview`): `mascara_rgba(placa, tinta=None, cor_placa=..., cor_tinta=...,
  rebaixo=None, cor_rebaixo=COR_REBAIXO)` → `PIL.Image` RGBA; `COR_REBAIXO = (212, 212, 208)` pinta o
  miolo de rebaixos rasos em cinza sutil (`placa & rebaixo`), abaixo da tinta se houver sobreposição;
  `rebaixo` é opcional. `imagem_data_url(img, max_lado=None, nitido=False)` →
  `"data:image/png;base64,..."`; `preview_frente(placa, topo, max_lado=640)`;
  `preview_verso(placa, base, max_lado=640, rebaixo=None)` (desespelha X; espelha `rebaixo` junto);
  `textura_topo_data_url(placa, topo)` / `textura_base_data_url(placa, base, rebaixo=None)` (texturas RGBA
  em resolução cheia para o visualizador 3D).
- **Malha** (`nucleo.malha.malha_extrusada(placa, topo, base, res, espessura, outline, hole,
  rebaixo_base=None, profundidade_rebaixo=0.0)`) → `(V, T, paint)`. Gera uma placa extrudada a partir das
  máscaras booleanas: malha **em mm, centralizada em X/Y, z de 0 a `espessura`**, com o eixo Y já
  invertido (y da máscara para baixo → y da malha para cima), faces de topo/base e paredes laterais
  fechadas. `topo`/`base` verdadeiros pintam `"8"` (2º filamento); falso pinta `"4"` (1º).
  `outline`/`hole` (polígonos em mm, y do topo) são usados para projetar os vértices da borda no contorno
  real (cantos lisos). Levanta `ValueError` se a máscara estiver vazia. Com `rebaixo_base` (máscara
  booleana H,W) e `profundidade_rebaixo > 0`, as células marcadas (presentes em `placa`) têm a face
  inferior elevada para `z = profundidade_rebaixo` (3 níveis de Z: 0, profundidade e espessura), paredes
  internas do bolsão fechadas e malha watertight; valida dimensões da máscara e `profundidade_rebaixo <
  espessura` (`ValueError`). Sem rebaixo, a malha é idêntica à extrusão sem rebaixo.
- **3MF** (`nucleo.tresmf`): `escrever_3mf(destino, placa, topo, base, res, espessura, outline, hole,
  template=None, nome_objeto="Modelo", rebaixo_base=None, profundidade_rebaixo=0.0)` → atalho que chama
  `malha_extrusada` + `escrever_3mf_generico`; retorna `(n_verts, n_tris)`.
  `escrever_3mf_generico(destino, V, T, paint, template=None, nome_objeto="Modelo")` → grava qualquer
  malha `(V, T)` em mm com `paint` por triângulo (`"4"` = filamento 1, `"8"` = filamento 2; outros
  valores podem não ser reconhecidos pelo fatiador) e atributo `paint_color` nos triângulos. Dois modos:
  - **`template` falsy (`None`/`""`/`False`) → 3MF limpo**: gera o pacote OPC/3MF mínimo do zero com
    apenas `[Content_Types].xml`, `_rels/.rels` e `3D/3dmodel.model` (um objeto id `1` com a malha,
    `unit="millimeter"`, `paint_color` por triângulo e `<build>` com `item objectid="1"
    transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"`). **Não** inclui
    `Metadata/project_settings.config`, G-code nem miniaturas — é o formato do perfil interno `limpo`;
  - **`template` caminho válido → com perfil embutido**: lê todos os arquivos do template, substitui a
    malha em `3D/Objects/object_3.model` (objeto id `1`, com `<build/>` vazio para não gerar aviso no
    trimesh ao abrir/validar), religa `3D/3dmodel.model` com um objeto id `3`/componente apontando para
    `/3D/Objects/object_3.model` com transform identidade e grava o build com o item `objectid="3"` e o
    **transform de posicionamento automático na mesa** (`_transform_build`: lê
    `printable_area`/`printable_height` de `Metadata/project_settings.config` do template, fallback
    `300x300x300`; centraliza em X/Y e apoia a base em Z=0 com `"1 0 0 0 1 0 0 0 1 tx ty tz"`,
    arredondado por `_num_3mf`; peça maior que a mesa é centralizada sem erro). Reescreve
    `Metadata/model_settings.config` com o nome do objeto/parte e **matriz identidade**. O perfil
    (`project_settings.config`, demais blobs) vem do template. Se o template não existir, levanta
    `ValueError("Template 3MF não encontrado: ...")`. O template é validado antes de usar: ZIP legível,
    `3D/3dmodel.model` presente e UTF-8 com exatamente um bloco `<resources>` e um `<build>`
    substituível, e XML final bem formado (senão `ValueError("Template 3MF inválido...")`).
  **A malha deve ficar centralizada na origem em X/Y e começar em z = 0** (no modo com template, o
  transform do build a posiciona na mesa; no limpo o transform é identidade). Retorna `(len(V), len(T))`.
- **Nunca altere** `perfis/k2pro/base.3mf` (3MF base da máquina, somente leitura) nem grave dentro de
  `perfis/` em tempo de execução: o cache/templates finais ficam em `cfg.perfis_cache_dir`
  (`saida/.cache_perfis/`). Para mudar material/qualidade/regras, edite/crie os JSONs em
  `perfis/materiais/`, `perfis/qualidades/` e `perfis/regras.json`. `escrever_3mf_generico` no modo com
  template depende da estrutura interna do `base.3mf` (objeto id 3/componente, `object_3.model`,
  `3D/3dmodel.model` com bloco `<build>` substituível).

---

## 5. Fluxo de trabalho manual para adicionar um modelo baixado da internet

> **Atalho para STL/3MF:** se a peça é uma malha pronta em `.stl` ou `.3mf` e você só precisa dela na
> galeria com preview 3D, escala, geração de `.3mf` e personalização de nome/logo/QR em relevo numa
> face plana, **não é preciso criar nada à mão** — use o botão **Importar STL / 3MF** (seção 6). Siga o
> fluxo manual abaixo quando quiser recursos além disso (furos, rebaixos, múltiplas cores além do
> filamento 2, posicionamento/lógica própria), outros formatos (OBJ/STEP/SCAD) ou lógica paramétrica
> própria. Um modelo importado também pode ser a base do fluxo manual depois (seção 6.6).

### Passo 1 — Entender o arquivo e a licença
- Identifique formato (STL, OBJ, 3MF, STEP, SCAD) e registre a fonte e a licença (ex.: campos extras
  `"fonte_url"` e `"licenca"` no `modelo.json`, ou comentário no topo do `gerador.py`). Para modelos
  vindos da importação automática, esses campos podem ser acrescentados depois ao `modelo.json` (são
  preservados e visíveis na API).
- Só use arquivos cuja licença permita remix e, se for o caso, uso comercial (CC0, CC-BY, MIT...).
  Se a licença for restritiva, procure outra fonte ou peça autorização. Guarde o arquivo original junto
  do modelo (ex.: `modelos/<id>/base.stl`) e não dependa de caminhos fora do projeto.

### Passo 2 — Checar malha, unidades, orientação e imprimibilidade
- Na importação automática (seção 6), boa parte desta checagem é feita e vira `avisos`/`info` na
  interface, mas a malha não é redimensionada nem reparada profundamente: confira os avisos.
- Para o fluxo manual, carregue a malha (trimesh, ou o leitor do próprio núcleo) e verifique: está
  fechada/manifold? escala em mm? base plana em z = 0? orientação correta? espessura mínima de parede
  (≥ ~0,8–1,0 mm para 0,4 mm de bico)? tamanho cabe na mesa da K2 Pro e no volume desejado?
- Converta unidades (STL não guarda unidade; OBJ/STEP podem vir em polegadas/cm/m) e reposicione antes de
  salvar o asset ou de processar em tempo de execução.
- Malhas abertas, com faces duplicadas, normais invertidas ou peças soltas devem ser corrigidas/avisadas;
  não gere 3MF "quebrado" silenciosamente.

### Passo 3 — Decidir a estratégia
- **Modelo paramétrico** (SCAD/STEP): reimplemente os parâmetros ou converta STEP → malha com
  CadQuery/OCP; para SCAD, chame o `openscad` via `subprocess` (dependência opcional) ou reimplemente a
  geometria. Gere `V/T/paint` e use `escrever_3mf_generico`; no preview, use `vista3d` tipo `"malha"`.
- **Malha STL/OBJ/3MF**: personalize via boleanos (`trimesh` + `manifold3d`: gravar texto/logo em
  relevo, cortar furos, gravar rebaixos) ou via "pintura por face" (classifique triângulos por posição
  para escolher `"4"`/`"8"`). Para texto/logo em relevo, Pillow/máscaras também podem gerar geometria
  deslocada (extrusão da máscara repetida em Z).
- **Modelo extrudado simples** (placas, chaveiros, tags, suportes planos): reaproveite o padrão do
  `chaveiro_qr` — contorno → máscara booleana (`matplotlib.path.Path.contains_points`) → desenho com
  `nucleo.imagem` → `nucleo.malha.malha_extrusada` → `nucleo.tresmf.escrever_3mf`. Preview `"placa"`.
- Sempre que possível, encapsule o carregamento do asset em cache por processo para não reler STL a cada
  preview.

### Passo 4 — Criar `modelo.json`
- Escolha um `id` único (`[A-Za-z0-9_-]+`), crie `modelos/<id>/modelo.json` com `nome`, `descricao`,
  `icone`, `prefixo_arquivo`, `campos` (dados por item) e `parametros` (global). Use um dos tipos aceitos
  em `TIPOS_CAMPO` (`texto`, `numero`, `checkbox`, `select`, `logo`, `fonte`). Para permitir escolha de
  fonte, declare um parâmetro/campo `{"id": "fonte", "tipo": "fonte", "padrao": ""}`; para acabamento
  vazado (rebaixo raso), declare campos `select` com `filamento`/`vazado` e, se o plugin usar, o parâmetro
  global `vazado_profundidade_mm` (exemplo na seção 3). Defina `parametros_padrao` se quiser que
  `visualizar({}, {})` funcione de primeira. Declare `"schema_modelo": 1`, `"motor": "placa"|"malha"` e
  `"layout": "fixo"|"flexivel"` (se omitir, o registro assume os defaults de acordo com a existência de
  `base.stl`); opcionalmente `"tipo_peca": "chaveiro"|"importado"` (para as regras de impressão
  automáticas; se omitir, é inferido por id/motor), `"miniatura": "<URL>"` como imagem de fallback no
  cartão da galeria (a foto 3D gerada no navegador tem prioridade) e `"protegido": true` para impedir
  exclusão. Não é necessário declarar `"estado"` (o padrão é `modelos/<id>/dados.json`, sempre dentro da
  pasta do modelo) nem `"template"` (o template de geração vem do perfil automático).

### Passo 5 — Implementar `gerador.py`
- Importe `from nucleo import imagem, preview, tresmf` (e `malha`/`modelos`/`caminhos`/`fontes` se
  precisar). Calcule a raiz com `RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))`
  ou use `nucleo.modelos.RAIZ`; resolva assets do modelo com `os.path.join(RAIZ, caminho)`, mas resolva
  **logos** com `caminhos.caminho_logo(caminho, raiz=RAIZ)` (restrito a `logos/`) e **fontes** com
  `imagem.carregar_fonte({"fonte": cfg.get("fonte")}, tam_px, avisos)` ou `fontes.resolver_fonte` (restrito
  a `fontes/` + diretórios do sistema/override; `""` = automática). Não procure caminhos fixos de fontes
  do sistema: a fonte padrão é descoberta automaticamente e há fallback com aviso.

### Passo 6 — Testar via Python e pela API

```powershell
cd <pasta-do-projeto>\Gerador

# 0) dependências de desenvolvimento e suíte/lint completos (pytest + ruff)
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .

# 1) manifesto e plugin carregam
python -c "from nucleo import modelos as reg; m=reg.obter_manifesto('chaveiro_qr'); p=reg.carregar_plugin(manifest=m); print(m['id'], hasattr(p,'visualizar'), hasattr(p,'gerar'))"

# 2) estado + visualizar (referência); no modelo novo teste também parametros={}, item={}
python -c "from nucleo import modelos as reg; m=reg.obter_manifesto('chaveiro_qr'); e=reg.carregar_estado(m); p=reg.carregar_plugin(manifest=m); r=p.visualizar(e['parametros'], e['itens'][0]); print(sorted(r.keys())); print(r['avisos']); print(r['info'])"

# 3) gerar um 3MF de teste na pasta saida (limpo = template None; perfil = template final cacheado)
python -c "import os; from nucleo import modelos as reg; m=reg.obter_manifesto('chaveiro_qr'); e=reg.carregar_estado(m); p=reg.carregar_plugin(manifest=m); r=p.gerar(e['parametros'], e['itens'][0], os.path.abspath('saida'), None); print({k:r[k] for k in ('arquivo','verts','tris','tamanho_mb')})"
python -c "import os; from servicos.config import Configuracao; from servicos import perfis as sp; cfg=Configuracao(); from nucleo import modelos as reg; m=reg.obter_manifesto('chaveiro_qr'); e=reg.carregar_estado(m); p=reg.carregar_plugin(manifest=m); template=sp.template_para_geracao(cfg, 'abs_normal', {'tipo_peca':'chaveiro','multicor':True}); r=p.gerar(e['parametros'], e['itens'][0], os.path.abspath('saida'), template); print({k:r[k] for k in ('arquivo','verts','tris','tamanho_mb')})"
python -c "from nucleo import perfis_impressao as pi; print([p['id'] for p in pi.listar_catalogo_publico()['perfis']]); print(pi.obter_definicao('limpo')['limpo'])"
```

```powershell
# 4) servidor + API (deixe o app.py rodando em outro terminal)
python app.py --no-browser --port 8765
curl.exe -s http://127.0.0.1:8765/api/modelos
curl.exe -s http://127.0.0.1:8765/api/perfis
curl.exe -s http://127.0.0.1:8765/api/fontes
# POSTs exigem Content-Type: application/json; Origin (se enviado) precisa casar com o Host;
# Host fora de localhost/127.0.0.1/::1/host configurado/extras responde 403
'{"parametros":{},"item":{"nome":"Ana"}}' | Out-File -Encoding ascii preview.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/placa_nome/preview -H "Content-Type: application/json" --data-binary "@preview.json"
'{"parametros":{},"itens":[{"nome":"Ana"}]}' | Out-File -Encoding ascii gerar.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/placa_nome/gerar -H "Content-Type: application/json" --data-binary "@gerar.json"
# sem "perfil" a API usa o padrão abs_normal (ABS — Normal); use "perfil":"pla_rapido" para outro combo
# "perfil":"limpo" é aceito internamente e gera 3MF sem configurações; perfis antigos -> HTTP 400
```

### Passo 7 — Validar o 3MF e revisar as pré-visualizações
- Abra o `.3mf` num fatiador (Creality Print) quando possível e confira perfil, cores e orientação.
- Validação automática (zip íntegro, malha fechada, volume > 0, caixa delimitadora; aceita tanto o 3MF
  limpo quanto o com perfil embutido):

```python
# salve como validar_3mf.py (fora do projeto ou apague depois) e rode: python validar_3mf.py saida\placa_Ana.3mf
import sys, zipfile, xml.etree.ElementTree as ET
from collections import Counter
import numpy as np
caminho = sys.argv[1]
with zipfile.ZipFile(caminho) as z:
    assert z.testzip() is None, "zip corrompido"
    nomes = z.namelist()
    tem_perfil = "Metadata/project_settings.config" in nomes
    # limpo tem a malha em 3D/3dmodel.model; com template ela fica em object_3.model
    alvo = "3D/Objects/object_3.model" if "3D/Objects/object_3.model" in nomes else "3D/3dmodel.model"
    raiz = ET.fromstring(z.read(alvo))
ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
V = np.array([[float(v.get(k)) for k in "xyz"] for v in raiz.findall(".//m:vertex", ns)])
T = np.array([[int(t.get(k)) for k in ("v1", "v2", "v3")] for t in raiz.findall(".//m:triangle", ns)])
arestas = Counter()
for a, b, c in T:
    for i, j in ((a, b), (b, c), (c, a)):
        arestas[(min(i, j), max(i, j))] += 1
abertas = sum(1 for n in arestas.values() if n == 1)
vol = np.einsum("ij,ij->i", V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]])).sum() / 6.0
print("perfil", "embutido" if tem_perfil else "limpo", "verts", len(V), "tris", len(T),
      "abertas", abertas, "volume mm3", round(vol, 2), "bbox", V.min(0).round(2), V.max(0).round(2))
# opcional: conferir pintura (paint_color="8" nos triângulos do 2º filamento)
# print(Counter(t.get("paint_color", "4") for t in raiz.findall(".//m:triangle", ns)))
```

- Espere `abertas 0`, `volume > 0`, bbox coerente (em X/Y o build do 3MF posiciona a peça na mesa; no
  limpo a malha continua centralizada na origem). No perfil interno `limpo` o zip tem só
  `[Content_Types].xml`, `_rels/.rels` e `3D/3dmodel.model` e **não** tem
  `Metadata/project_settings.config` nem G-code/miniaturas; nos perfis automáticos (`abs_normal`,
  `petg_rapido`, `pla_qualidade`...) o template final cacheado em `saida/.cache_perfis/` é injetado com
  `Metadata/project_settings.config` substituído (base + material + qualidade + regras da peça) e o
  `<build>` com transform de centralização na mesa (confira `transform` no `<item>` e `printable_area` no
  config).
- Revise `vista3d` (e, se o plugin ainda fornecer, `frente`/`verso`): texto legível, nada cortado, furos
  no lugar, texturas com transparência correta. A interface mostra somente o 3D.

### Passo 8 — Conferir na galeria
- Com o `app.py` rodando, recarregue a página: o modelo novo aparece **automaticamente** (não há registro
  manual). Confira o formulário gerado, alterne entre modelos, e teste **Salvar**, **Previsualizar** e
  **Gerar** (incluindo dois itens com o mesmo nome para ver `_2`). Na área de geração, teste os seletores
  de **Material** e **Qualidade** (padrão ABS — Normal / `abs_normal`; troque para PETG/PLA e para
  Rápido/Qualidade), o perfil exibido nos resultados, o `.3mf` com `Metadata/project_settings.config` e
  build centralizado na mesa, e o botão **Baixar todos (.zip)**. Confirme que o `chaveiro_qr` continua
  abrindo, pré-visualizando e gerando sem regressão.

---

## 6. Importação automática de STL/3MF

O fluxo automático transforma um arquivo `.stl` ou `.3mf` em um modelo da galeria sem editar código: a
interface envia o arquivo para `POST /api/importar`, `servicos/importacao.py` valida o tamanho/base64 e
chama `nucleo/importar.py`, que valida/normaliza a malha e grava `modelos/importado_<slug>/`; a partir daí
`nucleo/importado.py` cuida do preview e da geração com escala e personalização via `nucleo/relevo.py`
(nome, logo e QR Code, **cada elemento na sua própria face**, com inlay rente automático quando o relevo
saliente cairia abaixo de z = 0, **acabamento vazado** de nome/logo como **rebaixo raso** e fonte via
`/api/fontes`). A importação grava o manifesto no **schema 6** (`schema_importado: 6`, `tipo_peca:
"importado"`, **sem `template`**, com os campos dos grupos `Peça`/`Nome`/`Logo`/`QR Code` e os parâmetros
`escala`, `relevo_mm`, `vazado_profundidade_mm`, `fonte` e `resolucao_relevo_px_por_mm`); manifestos
antigos são migrados na inicialização do `app.py` (seção 6.4). Importados migrados antigos podem não ter
`tipo_peca` (inferido pelo motor) e podem manter o campo legado `template`. Para excluir um modelo da
galeria, use o botão **Excluir modelo** ou `DELETE /api/modelos/<id>` (`chaveiro_qr` e modelos com
`protegido: true` são bloqueados).

### 6.1 Como usar pela interface
- Com `python app.py` rodando, clique em **Importar STL / 3MF** na barra lateral da galeria
  (`#btn-importar-modelo` em `web/index.html`; o `<input type="file">` oculto aceita `.stl` e `.3mf`).
- O cliente (`web/js/componentes/importacao.js`, constantes em `web/js/config.js`) valida a extensão e o
  tamanho: até **50 MB** (`TAMANHO_MAXIMO_MODELO`); acima disso mostra um toast de erro e não envia. Em
  seguida abre um `prompt` para o **nome do modelo** (opcional; o padrão é o nome do arquivo sem
  extensão). Cancelar o prompt cancela a importação.
- O arquivo é lido como data URL (base64) e enviado em JSON:
  `POST /api/importar {"nome_arquivo": "peca.stl", "conteudo": "data:...;base64,...", "nome": "Minha Peça"}`
  (o POST exige `Content-Type: application/json`, enviado por `web/js/api.js`).
- O servidor (`servicos/importacao.py` + `servidor/http.py`) aceita corpo JSON até **90 MB**
  (`LIMITE_JSON`), arquivo decodificado até **60 MB** (`LIMITE_IMPORTACAO`), tolera base64 com quebras de
  linha/espaços e aceita `conteudo` como base64 puro ou data URL.
- Enquanto importa, o botão fica desabilitado com spinner e o rótulo "Importando modelo…". Ao terminar:
  salva edições pendentes dos outros modelos, recarrega a galeria via `GET /api/modelos` e seleciona o
  novo `id`; mostra um toast de sucesso com nome, dimensões e número de faces, e outro com os `avisos`
  (se houver).
- O modelo entra com ícone 📦 e o mesmo formulário dinâmico dos demais (campos/parâmetros do manifesto);
  os campos com `grupo` aparecem em seções (`Peça`, `Nome`, `Logo`, `QR Code`). Cada grupo de
  personalização começa pelo seu seletor de face (`Face do nome`, `Face da logo`, `Face do QR Code`),
  seguido dos demais campos do grupo, incluindo `"Tamanho do texto (mm)"` (`nome_mm`) e os seletores de
  acabamento (`acabamento_nome` no grupo `Nome`, `acabamento_logo` no grupo `Logo`). O parâmetro global
  `fonte` (`tipo: "fonte"`, padrão `""` = automático) é renderizado como seletor de fontes via
  `GET /api/fontes`. Nos importados, os campos de um grupo ficam ocultos enquanto o checkbox `incluir_*`
  do grupo está desmarcado (o título e o checkbox continuam visíveis; valores preservados) — veja os
  campos condicionais na seção 3. O cartão da galeria mostra primeiro a foto 3D gerada no navegador; sem
  ela, usa `miniatura` do manifesto; sem ela, o `icone`.
- **Seleção de face no 3D — modo explícito “Selecionar face”** (somente vista `"malha"` com `faces` e
  `ids_faces`): no visualizador 3D (única visualização) aparece a barra `#visor3d-barra` com os destinos
  **Nome / Logo / QR** (`#visor3d-destinos`, só os que têm campo `superficie_*` no manifesto) e o botão
  `#visor3d-modo-face`, que alterna `Selecionar face` ↔ `Selecionando face (Esc cancela)`. O modo padrão é
  **girar** (clicar nunca altera a face); só no modo ativo um clique sem arrasto (<=3 px, <350 ms, sem
  segundo ponteiro/botão, sem giro/zoom do OrbitControls) aplica a face ao destino ativo, salva e atualiza
  o preview; ao aplicar o modo volta a girar; clique sem face mantém o modo ativo; `Esc` cancela; o modo
  é resetado ao trocar de item, modelo, cena ou overlay. O destino ativo (padrão `qr`, persistido em
  `localStorage` em `centroDeModelos.destinoFace3d`) recebe o índice da face clicada. O `chaveiro_qr`
  (vista `"placa"`) não mostra a barra. Detalhes técnicos (funções, raycaster, destaque) na seção 6.3 e em
  `docs/ARQUITETURA.md`.
- As abas/pré-visualização 2D **Frente/Verso** não existem na interface: a única visualização é o 3D
  (`preview.js` usa só `vista3d`); o backend continua devolvendo `frente`/`verso` no payload e
  `preview_verso` segue disponível para plugins/testes. Na tela, o usuário gira o próprio modelo 3D para
  ver a base (relevos/inlays/recortes vazados); modelos `"placa"` mostram o rebaixo em cinza sutil na
  textura 3D da base.

### 6.2 O que é gerado em `modelos/importado_<slug>/`

| Arquivo | Conteúdo |
|---|---|
| `base.stl` | Malha normalizada em STL binário: mm, centrada em X/Y, base em z=0, orientação preservada. |
| `modelo.json` | Manifesto com `id`, `nome`, `descricao`, `icone` (`"📦"`), `estado`, `tipo_peca: "importado"`, `prefixo_arquivo`, **`schema_modelo: 1`**, **`motor: "malha"`**, **`layout: "flexivel"`**, **`schema_importado: 6`**, `campos` (grupos `Peça`, `Nome`, `Logo`, `QR Code`) e `parametros` (`escala`, `relevo_mm`, `vazado_profundidade_mm`, `fonte`, `resolucao_relevo_px_por_mm`; e opcionalmente `miniatura`). **Não** tem `template` nos manifestos novos (o template vem do perfil; manifestos antigos migrados podem conservá-lo). |
| `dados.json` | Estado inicial canônico (dado **local**, ignorado pelo Git): `parametros` com `escala: 100`, `relevo_mm: 0.6`, **`vazado_profundidade_mm: 0.8`**, **`fonte: ""`** e `resolucao_relevo_px_por_mm: 6`; `itens` com um item contendo todos os campos de personalização (checkboxes `false`, textos vazios, `superficie_*`: `"0"`, `acabamento_*`: `"filamento"` e tamanhos nos defaults calculados para a face padrão). Itens migrados podem manter a chave antiga `superficie` e valores anteriores de `fonte`; estados sem `vazado_profundidade_mm` recebem 0,8 em memória via `nucleo.estado.carregar_estado`. |
| `gerador.py` | Wrapper fino que chama `nucleo.importado.visualizar_importado` / `gerar_importado`. O `caminho_template` recebido (`None` no perfil interno `limpo` ou o template final do perfil escolhido, já com base+material+qualidade+regras do contexto) é repassado ao plugin. |

**Nome, id e prefixo** (`nucleo/importar.py`):
- `nome_modelo` vazio/ausente → nome amigável derivado do nome do arquivo (troca `_`/`-` por espaço,
  capitaliza a primeira letra; fallback `"Modelo importado"`).
- `id`: `reg.slug(nome ou stem)`; se já começar com `importado_`, usa como está, senão prefixa
  `importado_`; corta em 64 caracteres. Colisão de pasta gera `_2`, `_3`, ... (verificado sob lock).
- `prefixo_arquivo`: `modelo_<slug>` com o slug cortado em 24 caracteres (fallback `modelo_importado`).
- `descricao`: `"Modelo importado de <arquivo> (<STL|3MF>). Dimensões: X × Y × Z mm."`
- `estado`: gravado explicitamente como `"modelos/<id>/dados.json"` no manifesto. O estado é sempre
  canônico `{"parametros", "itens"}`.
- **Capacidades**: o manifesto grava `"schema_modelo": 1`, `"motor": "malha"` e `"layout": "flexivel"`.
- **Faces no manifesto**: depois de normalizar, `importar_modelo` chama
  `relevo.detectar_faces_planas(malha)` e usa a mesma lista de opções nos três seletores
  (`superficie_nome`, `superficie_logo`, `superficie_qr`) e os defaults numéricos
  (`relevo._defaults_para_face(faces[0])`). O manifesto guarda um retrato das faces no momento da
  importação/migração; a geometria real do relevo é sempre recalculada sobre a `base.stl` (na escala
  atual).

**Campos do item no schema 6**, gerados por `_campos_importado(faces, padroes)` em `nucleo/importar.py`
(use essas funções como fonte exata de rótulos/limites/ajudas):

| Grupo | id | tipo | Observações |
|---|---|---|---|
| `Peça` | `nome` | texto | Identificação e nome do arquivo (opcional). |
| `Peça` | `arquivo` | texto | Sobrescreve o nome do arquivo gerado (opcional). |
| `Nome` | `superficie_nome` | select | Face onde o nome será aplicado. Opções `"0"`..`"N-1"` (até 12 faces) no formato `Face N — tipo · área mm²`; padrão `"0"` (maior face; empate: topo +Z primeiro). Sem faces: `Superfície automática (nenhuma face plana detectada)`. Ajuda: "Onde o nome será aplicado. Clique na face no 3D para escolher." |
| `Nome` | `incluir_nome` | checkbox | Padrão `false`. |
| `Nome` | `texto_nome` | texto (multilinha) | Quebra automática nos espaços; `\n` força quebra. |
| `Nome` | `nome_mm` | numero | 1–50 mm (passo 0,5); padrão derivado da face; rótulo **"Tamanho do texto (mm)"**. |
| `Nome` | `nome_x`, `nome_y` | numero | -500 a 500 mm no plano da face; `0` = centro da face; X+ direita, Y+ cima (vistos de fora). |
| `Nome` | `acabamento_nome` | select | `filamento` (padrão, preenchido com outro filamento) ou `vazado` (**rebaixo raso**; rótulo "Vazado (rebaixo raso)", ajuda explica que não é furo passante e usa `vazado_profundidade_mm`). |
| `Logo` | `superficie_logo` | select | Face onde a logo será aplicada; mesmas opções acima; ajuda "Onde a logo será aplicada. Clique na face no 3D para escolher." |
| `Logo` | `incluir_logo` | checkbox | Padrão `false`. |
| `Logo` | `logo` | logo | Caminho `logos/<arquivo>` (SVG/PNG) ou vazio. |
| `Logo` | `logo_mm` | numero | 2–150 mm (passo 0,5); padrão derivado da face. |
| `Logo` | `logo_x`, `logo_y` | numero | -500 a 500 mm; `0` = centro. |
| `Logo` | `acabamento_logo` | select | `filamento` (padrão) ou `vazado` (**rebaixo raso**; mesmo formato/ajuda do nome). |
| `QR Code` | `superficie_qr` | select | Face onde o QR Code será aplicado; mesmas opções acima; ajuda "Onde o QR Code será aplicado. Clique na face no 3D para escolher." |
| `QR Code` | `incluir_qr` | checkbox | Padrão `false`. |
| `QR Code` | `qr` | texto | Link do QR Code. |
| `QR Code` | `qr_mm` | numero | 5–150 mm (passo 0,5); largura alvo do QR; padrão derivado da face. |
| `QR Code` | `qr_x`, `qr_y` | numero | -500 a 500 mm; `0` = centro. |

Não há campo único `superficie` no manifesto schema 6: os três seletores usam a mesma lista `opcoes`, cada
um no início do seu grupo, e cada elemento resolve a própria face em `relevo.py`. Todos os campos gerados
têm `default` e `padrao` com o mesmo valor; os checkboxes começam `false`, então o item pode combinar
nome, logo e QR livremente (só um, vários ou nenhum), inclusive em faces diferentes. Os três tamanhos
padrão (`nome_mm`, `logo_mm`, `qr_mm`) vêm de `_defaults_para_face(face)` com base nas dimensões `u`×`v`
da primeira face: nome ≈ 9% da altura (limitado a 3–10 mm e a 80% da altura), logo ≈ 25% do menor lado
(limitada a 5–25 mm e a 90% do menor lado) e QR ≈ 45% do menor lado (limitado a 6–40 mm e a 90% do menor
lado), tudo arredondado a 1 casa. Em faces pequenas os defaults caem para os mínimos (ex.: 3 mm/3 mm/4
mm). No `relevo.py`, se o item não trouxer o tamanho, usa-se o default calculado para a face **daquele
elemento**. O QR Code não tem acabamento vazado (não há `acabamento_qr`): continua sempre saliente ou
inlay.

**Parâmetros globais**, gerados por `_parametros_importado()`:

| id | tipo | Faixa / opções | Padrão |
|---|---|---|---|
| `escala` | numero | 10–500 (%) | 100 |
| `relevo_mm` | numero | 0,2–2 mm (passo 0,1); no `relevo.py` é limitado a 0,2–2 | 0,6 |
| `vazado_profundidade_mm` | numero | 0,2–5 mm (passo 0,1); rótulo **"Profundidade do vazado (mm)"**; no `relevo.py` mínimo 0,2 e limitado pela espessura local (`espessura_local - 0,4 mm`) | 0,8 |
| `fonte` | fonte | fonte `.ttf`/`.otf` de `fontes/`, do sistema ou de `CENTRO_MODELOS_FONTES_DIRS` (`GET /api/fontes`); valor absoluto com `/`; `""` = automática | `""` |
| `resolucao_relevo_px_por_mm` | select | 4, 6 ou 8 px/mm (o `relevo.py` aceita 2–12; no preview usa no máximo 3) | 6 |

Exemplo de estado inicial (`dados.json`) de um modelo recém-importado no schema 6:

```json
{
  "parametros": {"escala": 100, "relevo_mm": 0.6, "vazado_profundidade_mm": 0.8, "fonte": "", "resolucao_relevo_px_por_mm": 6},
  "itens": [
    {"nome": "", "arquivo": "",
     "superficie_nome": "0", "superficie_logo": "0", "superficie_qr": "0",
     "incluir_nome": false, "texto_nome": "", "nome_mm": 10.0, "nome_x": 0, "nome_y": 0,
     "acabamento_nome": "filamento",
     "incluir_logo": false, "logo": "", "logo_mm": 25.0, "logo_x": 0, "logo_y": 0,
     "acabamento_logo": "filamento",
     "incluir_qr": false, "qr": "", "qr_mm": 40.0, "qr_x": 0, "qr_y": 0}
  ]
}
```

Itens migrados de schemas antigos podem manter a chave antiga `superficie` (e valores como
`fonte: "C:/Windows/Fonts/arialbd.ttf"`), que continuam válidos/aceitos pela resolução segura; as
migrações 4→5 e 5→6 acrescentam ao manifesto `acabamento_nome`/`acabamento_logo`, `fonte` tipo `"fonte"`
e `vazado_profundidade_mm` (além de atualizar os textos dos acabamentos), mas **não reescrevem** o
`dados.json` (o plugin trata o acabamento ausente como `"filamento"`, a fonte vazia/ausente como
automática e `vazado_profundidade_mm` ausente como 0,8 — o estado carregado recebe o default do manifesto
em memória via `carregar_estado`).

Observações do manifesto:
- Não há `parametros_padrao`: o estado inicial vem de `dados.json` (`_parametros_iniciais()` e
  `_item_inicial(faces)`); em estados antigos, os defaults de `parametros[]` (`default`/`padrao`) são
  mesclados em memória por `nucleo.estado.carregar_estado`.
- `campos` e `parametros` vêm de `_campos_importado(faces, padroes)` / `_parametros_importado()` em
  `nucleo/importar.py`. O manifesto novo não inclui `template`; `tipo_peca: "importado"` orienta as
  regras.
- O campo `nome` é opcional e serve para identificação/nome do arquivo; `arquivo` sobrescreve o nome do
  arquivo gerado; `escala` é percentual (10–500; valores fora da faixa geram aviso no preview).
- `superficie_nome`, `superficie_logo` e `superficie_qr` são independentes; itens antigos com apenas
  `superficie` continuam válidos (fallback no `relevo.py`) e a chave antiga pode permanecer em
  `dados.json` após a migração — ela só é usada quando a chave nova correspondente está ausente ou
  vazia.
- O manifesto não tem `miniatura` por padrão; você pode acrescentar `"miniatura": "<URL>"` depois (é
  preservado e usado como imagem de fallback no cartão quando não há foto 3D gerada).

**Normalização e análise** (`importar_modelo(nome_arquivo, dados, nome_modelo=None)`):
- Aceita somente extensões `.stl` e `.3mf` (sem diferenciar maiúsculas). Nome vazio, extensão inválida,
  arquivo vazio/muito pequeno (< 15 bytes), base64 inválido ou malha sem faces/vértices geram `ValueError`
  (HTTP 400 com mensagem amigável). O nome é reduzido a basename (sem caminho).
- Carrega com `trimesh.load(BytesIO, file_type=...)`. Se virar `Scene` (3MF com vários objetos/cenas ou
  transformações), tenta `to_geometry()`; se não der, concatena manualmente as geometrias do grafo
  aplicando as matrizes de transformação. Cores/materiais do 3MF **não** são preservados.
- Remove faces degeneradas e vértices soltos; valida coordenadas finitas (NaN/infinito → erro).
- Se a malha não for watertight ou tiver winding inconsistente, tenta reparos leves: `merge_vertices()`,
  `process(validate=True)`, `fix_winding`, `fix_normals` e novo `process(validate=True)`; falhas em cada
  passo são ignoradas. Não há reparo robusto de malhas abertas/não-manifold.
- **Não redimensiona**: as coordenadas são tratadas como milímetros. Avisa quando: a malha não é
  watertight, ou o winding está inconsistente (quando watertight); o volume calculado é ~zero; a maior
  dimensão passa de **300 mm**; a menor dimensão (mínimo entre dx, dy, dz) fica abaixo de **5 mm**; o 3MF
  declara unidade diferente de mm (`metadata["units"]` diferente de millimeter/mm) — as coordenadas
  continuam tratadas como mm.
- Normaliza a posição: translada o centro da caixa envolvente para X=0, Y=0 e o mínimo de Z para 0,
  mantendo a orientação original. Grava `base.stl` (STL binário).
- `info` retornada inclui arquivo/formato, dimensões, volume em cm³, área em cm², triângulos/vértices e se
  é watertight.
- Se a gravação de qualquer arquivo falhar, a pasta criada é removida (`shutil.rmtree`) e o erro vira
  `ValueError("Não foi possível gravar o modelo importado: ...")`.
- Retorno: `{"ok": True, "id", "info": [...], "avisos": [...], "dimensoes": {"x", "y", "z"} (arredondadas
  em 4 casas), "faces", "vertices"}`.

**`gerador.py` gerado** (wrapper):

```python
# -*- coding: utf-8 -*-
"""Modelo importado: wrapper fino para nucleo.importado."""
import os
import sys

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from nucleo.importado import visualizar_importado, gerar_importado


def visualizar(parametros, item):
    return visualizar_importado(__file__, parametros, item)


def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):
    return gerar_importado(__file__, parametros, item, dir_saida, caminho_template,
                           nome_arquivo=nome_arquivo)
```

### 6.3 Como o plugin compartilhado funciona (`nucleo/importado.py` e `nucleo/relevo.py`)

- **Carga e escala** (`_carregar_malha`): lê `base.stl` da pasta do `gerador.py` com cache LRU
  thread-safe (`nucleo.cache.CacheLRU` registrado no cache global; tamanho `CENTRO_MODELOS_CACHE_MAX`,
  padrão 12) por `(caminho, mtime_ns, tamanho)`; cada chamada trabalha em uma cópia. A exclusão do modelo
  chama `cache.invalidar_caminho(pasta)` (também exposto como `importado.invalidar_cache_caminho`), que
  limpa os caches de malhas, faces e corpos daquela pasta. `escala` (padrão 100) precisa ser número finito
  > 0 (`ValueError("Escala inválida...")`); diferente de 100 aplica `apply_scale(escala/100)` e
  renormaliza a origem (X/Y centrados, base em z=0). `base.stl` ausente ou inválido → `ValueError`. A
  detecção de faces (`_CACHE_FACES`) e o relevo trabalham sobre essa malha já escalada.
- **`info`**: dimensões em mm, volume em cm³ (marcado "(estimado)" se não watertight), triângulos e
  vértices, se é watertight, escala atual. Com partes de relevo, `_linhas_personalizacao` acrescenta uma
  linha `Face selecionada: <rótulo>` para cada face distinta usada e uma linha `Personalização: nome
  (Face ...), logo (rente) (Face ...), QR Code (Face ...)` (sufixos `(rente)` para inlay e `(vazado 0,8
  mm)` — profundidade efetiva com 2 casas — para rebaixo raso; a ordem é nome, logo, QR).
- **`avisos`**: malha não fechada, winding inconsistente, maior dimensão > 300 mm, menor dimensão < 5 mm,
  escala fora de 10–500%, mais os avisos do relevo (seção abaixo).
- **Detecção de faces planas** (`nucleo/relevo.py` → `detectar_faces_planas(mesh, max_faces=12,
  area_min=None)`):
  - usa `mesh.face_adjacency` e considera coplanares as faces vizinhas com normais quase iguais
    (`dot > cos(1°)`, `_TOL_NORMAL`) e mesmo plano (`|offset_a - offset_b| < 0,05 mm`, `_TOL_OFFSET`);
  - agrupa por componentes conexos (`trimesh.graph.connected_components`, com fallback union-find) e
    inclui faces isoladas acima do limiar; descarta grupos com área menor que `max(area_min ou 2 mm²,
    0,15% da área total)`;
  - para cada grupo calcula normal média normalizada, área somada, base ortonormal local `u` (direita) e
    `v` (cima) **vistas de fora da face** (`_base_local`), origem num ponto dentro da região (centroide
    ponderado por área ou centroide do maior triângulo se o centroide cair fora) e limites
    `u_min/u_max/v_min/v_max`;
  - ordena por área decrescente; em empate, face horizontal de topo (+Z) primeiro e depois ordem
    determinística (`_chave_ordenacao`); limita a `max_faces` (12);
  - rótulo `Face N — tipo · área mm²` (vírgula decimal, ex.: `Face 1 — base (-Z) · 26,2 mm²`); `tipo` é
    `topo (+Z)`, `base (-Z)`, `frente (+Y)`, `trás (-Y)`, `direita (+X)`, `esquerda (-X)` ou `inclinada`
    conforme a normal (`> 0,95` no eixo correspondente);
  - `opcoes_faces(mesh, max_faces=12)` devolve as opções prontas para os `select` (ou `Superfície
    automática (nenhuma face plana detectada)`); `face_por_indice(faces, valor)` converte o valor textual
    com fallback para a face 0. `pontos_em_triangulos(pontos, tris2d)` é o teste 2D vetorizado exportado,
    reutilizado na classificação dos triângulos da base no preview.
- **Construção do relevo por elemento** (`construir_relevo(mesh, parametros, item, faces=None,
  para_preview=False, logos_dir=None)`):
  - se nenhum de `incluir_nome`/`incluir_logo`/`incluir_qr` estiver ativo (`_bool` aceita booleano ou
    `"1"/"true"/"sim"/"s"/"yes"/"on"`), devolve `partes: []`, `face: None` e `altura_mm: 0`; caso
    contrário, **cada elemento resolve a própria face** por `_valor_superficie(item, chave)` +
    `face_por_indice`: `superficie_nome` para o nome, `superficie_logo` para a logo e `superficie_qr`
    para o QR Code. **Fallback:** se a chave nova estiver ausente, `None` ou vazia (string em branco), usa
    `item["superficie"]` (itens antigos com face única) e, se também faltar, `"0"`. Índice inválido ou
    fora da faixa → face 0. Sem faces detectadas, emite aviso `Nenhuma superfície plana adequada foi
    encontrada...` e mantém a peça sem relevo;
  - `relevo_mm`: padrão 0,6, limitado a 0,2–2 mm; `resolucao_relevo_px_por_mm`: padrão 6, limitada a
    2–12 (e a **3 no preview**, via `para_preview=True`); `fonte`: `parametros["fonte"]` (padrão `""` =
    automática) resolvida por `imagem.carregar_fonte({"fonte": fonte}, tam_px, avisos)` →
    `nucleo.fontes.resolver_fonte`, que só aceita `fontes/`, diretórios do sistema ou
    `CENTRO_MODELOS_FONTES_DIRS`; caminho ausente/inválido cai para a fonte padrão disponível (ou a do
    Pillow) com aviso;
  - **nome**: exige `texto_nome` não vazio (senão avisa citando a face e ignora); desenha com Pillow
    usando `imagem.quebrar_linhas_nome` (largura máxima = 90% da largura da face do nome), entrelinha
    1,05× o tamanho, centralizado, e recorta a máscara; `nome_mm` 1–50 (default da face do elemento),
    `nome_x`/`nome_y` ±500 mm (padrão 0 = centro da face);
  - **logo**: exige `logo` preenchido e arquivo existente **dentro de `logos/`** (`_resolver_caminho` →
    `caminhos.caminho_logo`, aceitando `logos/<arquivo>`, `<arquivo>` ou absoluto dentro de `logos/`;
    caminhos externos são rejeitados com aviso, inclusive `logos_dir`/`CENTRO_MODELOS_LOGOS_DIR`);
    rasteriza com `imagem.mascara_logo` (SVG/PNG com as regras da seção 7), recorta a máscara, emite
    aviso se não houver arquivo, se a máscara for vazia ou der erro; `logo_mm` 2–150 (default da face da
    logo), `logo_x`/`logo_y` ±500 mm;
  - **QR Code**: exige `qr` não vazio; `imagem.qr_matrix` (correção M, sem borda) vira máscara booleana;
    `qr_mm` 0,5–150 (default da face do QR) é a largura total, então `cell_mm = qr_mm / n_módulos`
    (módulos em grade); `qr_x`/`qr_y` ±500 mm. QR Code não tem acabamento vazado (sempre
    `_parte_relevo`);
  - **acabamento**: `_acabamento(item, "nome"|"logo")` lê `acabamento_nome`/`acabamento_logo` via
    `_normalizar_acabamento` (`"vazado"`/`"vazada"` sem caixa/acentos → `"vazado"`; qualquer outro valor
    → `"filamento"`). Nome/logo `"vazado"` usam `_parte_vazada(...)` em vez de `_parte_relevo`; o
    restante (`filamento` e QR) segue a regra abaixo;
  - **prisma saliente ou inlay** (`_parte_relevo` + `_malha_prismatica(mask, cell_mm, u0, v_top, h, face,
    embutido=EMBUTIDO_MM)`):
    - cada célula preenchida da máscara vira um prisma fechado; cantos de células 4-vizinhas são
      unificados (union-find) para não deixar arestas internas, e células que só se tocam na diagonal têm
      vértices separados por ~0,0002 mm para continuar edge-manifold. No modo **saliente** (padrão), o
      topo fica em `t = h = relevo_mm` e a base em `t = -0,08 mm` (`EMBUTIDO_MM`) ao longo da normal da
      face (embutido 0,08 mm na superfície e saliente `relevo_mm` acima dela);
    - em seguida verifica o `z_min` dos vértices 3D do prisma saliente: se `z_min < -0,005 mm` (face
      virada para baixo, ex.: base `-Z` em z = 0, ou face lateral perto da base), o elemento é refeito
      como **inlay rente**: `profundidade = max(h, PROFUNDIDADE_INLAY_MIN_MM = 0,40 mm)`, o footprint é
      recalculado com essa altura, `footprint["modo"] = "inlay"`, e o prisma é gerado com topo em
      `t = 0` (rente à superfície) e base em `t = -profundidade` (`embutido=profundidade`, para dentro da
      peça). Caso contrário, `modo = "saliente"`. `parte["altura_mm"]` é `profundidade` no inlay e `h`
      no saliente. A malha usa coordenadas 3D do modelo; o `footprint` guarda `nome`, `mask`, `u0`,
      `v_top`, `u1`, `v0`, `cell_mm`, `h` (no inlay, a profundidade) e `modo`;
  - **prisma vazado = rebaixo raso** (`_parte_vazada(elemento, rotulo, mask, x_mm, y_mm, cell_mm, face,
    mesh, profundidade_mm=VAZADO_PROFUNDIDADE_PADRAO_MM, h_externo=VAZADO_EXTERNO_MM, avisos=None)`):
    gera um cortador fechado que **não atravessa** a peça — topo em `h_externo = 0,5 mm` fora da face e
    base em `t = -profundidade_efetiva` (para dentro). A espessura local é medida pela projeção dos
    vértices na normal da face: `t = (V - origem)·normal`, `espessura_local = max(0, -min(t))`. Se
    `espessura_local - VAZADO_PAREDE_MIN_MM (0,4) < VAZADO_PROFUNDIDADE_MIN_MM (0,2)` → `ValueError`
    ("Espessura insuficiente na face para rebaixo vazado do ..."). Senão `profundidade = min(max(
    solicitada, 0,2), espessura_local - 0,4)`; se limitada e `avisos` for passado, acrescenta
    "Profundidade do vazado limitada a ... mm no ... para manter 0,4 mm de parede." Retorna `modo =
    "vazado"`, `altura_mm = h_externo + profundidade` e `profundidade_mm = profundidade`. O parâmetro
    global `vazado_profundidade_mm` (padrão 0,8, mínimo 0,2) é lido em `construir_relevo` e repassado;
  - **resumo/sufixos** (`_sufixo_modo`): inlay → ` (rente)`; vazado → ` (vazado 0,8 mm)` (profundidade
    efetiva); saliente → vazio;
  - avisos de posicionamento (`_avisar_fora`): se a caixa do footprint sair dos limites
    `u_min/u_max/v_min/v_max` da face ou se mais de 2% dos pontos amostrados da máscara caírem fora dos
    triângulos reais da face (teste 2D, usando até 3000 triângulos maiores), emite `Elemento '<Nome|Logo|QR
    Code>' pode ficar fora da face selecionada (<Face N — tipo>); ajuste a posição ou o tamanho.`;
  - cada parte retornada é `{"elemento", "rotulo", "face_indice", "face", "malha", "footprint", "modo",
    "altura_mm"}`; `modo` é `"saliente"`, `"inlay"` ou `"vazado"`; o retorno geral é `{"partes",
    "avisos", "face", "resumo", "altura_mm"}` (a chave `face` é a face da primeira parte, por
    compatibilidade; `resumo` acrescenta ` (rente)` nos inlays e ` (vazado)` nos cortadores).
- **`visualizar_importado`** (preview):
  - sempre detecta as faces com cache (`_CACHE_FACES`, chave caminho+mtime+tamanho+escala), mesmo sem
    personalização, porque os metadados de face (`faces`/`ids_faces`) alimentam a seleção por clique no
    3D; se `_quer_relevo(item)`, chama `construir_relevo(..., para_preview=True)`;
  - `_combinar_preview(malha_base, partes, faces)` simplifica a base para até 8000 triângulos
    (`_malha_preview`, `fast-simplification`, regra antiga: até 20000 usa a original se falhar) e reduz o
    conjunto do relevo a um orçamento total de 10000 triângulos (`_LIMITE_RELEVO_PREVIEW`; cada parte é
    simplificada proporcionalmente, mínimo 200). Em `_partes_preview`, partes com `modo == "inlay"` são
    copiadas e transladadas `normal * 0,02 mm` (`_DESLOC_INLAY_PREVIEW`) para fora **só no preview**
    (anti z-fighting; no 3MF o inlay fica rente). As partes `modo == "vazado"` com malha são aplicadas
    como cortadores: `trimesh.boolean.difference([malha_prev] + cortadores, engine="manifold")` sobre a
    base simplificada; se a diferença falhar ou devolver malha vazia, imprime `AVISO: rebaixo vazado
    ignorado no preview (...)` e mantém a base sem o rebaixo (fallback seguro). Partes `modo == "vazado"`
    não são concatenadas (o rebaixo já está na base); os vértices das demais (salientes/inlay deslocado)
    são concatenados aos da base. As cores por triângulo são base `#c9ced6` e relevo/inlay `#243447`;
  - **classificação da base para clique** (`_classificar_triangulos_base(malha_prev, faces,
    malha_original, tol_plano=0,15 mm)`): percorre as faces em ordem e atribui a cada triângulo ainda sem
    id o índice da primeira face cujo plano está a até 0,15 mm do centroide, cujos limites
    `u_min/u_max/v_min/v_max` (tolerância 1e-4) contêm a projeção `(u,v)` e cuja área coberta pelos
    triângulos do cluster original contém o ponto (`pontos_em_triangulos` sobre `_tris_face_2d`, até 3000
    triângulos maiores). Triângulos sem correspondência ficam com `-1`. Cada triângulo das partes de
    relevo/inlay recebe `parte["face_indice"]`;
  - `vista3d`: `{"tipo": "malha", "vertices": [...], "triangulos": [...], "cores": [...], "faces":
    [...], "ids_faces": [...]}`; vértices convertidos para o padrão Y-up do Three.js `(x, z, -y)` e
    arredondados em 4 casas; `cores` tem uma cor por triângulo. `faces` vem de `_meta_faces(faces)`:
    lista de `{"indice", "rotulo", "normal": [x,y,z], "centro": [x,y,z], "area"}` (normal e centro =
    origem da face, arredondados em 4 casas; área em 2 casas). `ids_faces` tem o mesmo tamanho de
    `triangulos`: índice inteiro da face detectada por triângulo, ou `-1` (sem face). Se `ids_faces`
    faltar/for inválido, `_vista3d` devolve tudo `-1`;
  - `frente`: render isométrico PNG (matplotlib Agg, transparente, elev=32, azim=-58), data URL ou `None`
    se o matplotlib falhar; **`verso`**: render visto por baixo/do lado oposto (`azim=122, elev=-32`), que
    exibe também inlays/relevos/rebaixos da base (continua `None` só se o matplotlib falhar). Ambos
    permanecem no payload, mas a interface exibe somente `vista3d`;
  - `info` inclui `_linhas_personalizacao` (faces selecionadas + personalização com `(rente)` quando
    inlay e `(vazado 0,8 mm)` quando rebaixo raso); `arquivo_sugerido`:
    `<prefixo_arquivo>_<slug(item.arquivo ou item.nome ou nome do manifesto)>.3mf`; retorna
    `{"frente", "verso", "vista3d", "info", "avisos", "arquivo_sugerido"}`.
- **`gerar_importado`** (geração):
  - usa a malha completa (escala aplicada, **sem simplificação**); valida malha não vazia e coordenadas
    finitas; se o volume com sinal for negativo, inverte a ordem dos vértices dos triângulos; acrescenta
    aviso se a maior dimensão passar de **350 mm** (`_LIMITE_MESA_MM`), mas ainda gera o arquivo;
  - nome do arquivo: `nome_arquivo` recebido do servidor (reduzido a basename, ganha `.3mf` se faltar) ou
    `<prefixo>_<slug>.3mf`;
  - se houver partes de relevo (`relevo.construir_relevo` em resolução cheia), copia a base com volume
    positivo e separa `salientes` (`modo` fora de `inlay`/`vazado`), `vazados` (`modo == "vazado"`) e
    `inlays` (`modo == "inlay"`):
    - **salientes**: `trimesh.boolean.union([base] + [p.malha for p in salientes], engine="manifold")`
      (boleanos `manifold3d`). Se devolver `Scene`, concatena as geometrias; falha vira `ValueError("Não
      foi possível unir o relevo à peça: ...")` e malha vazia/inválida vira `ValueError("A união do
      relevo com a peça não gerou uma malha válida.")`. O resultado (`trabalho`) tem volume forçado a
      positivo;
    - **vazados**: `trimesh.boolean.difference([trabalho] + [p.malha for p in vazados],
      engine="manifold")` (se não houver salientes, `trabalho` é a própria base). Se devolver `Scene`,
      concatena as geometrias; falha vira `ValueError("Não foi possível rebaixar o vazado na peça:
      ...")` e resultado vazio/inválido vira `ValueError("Não foi possível rebaixar o vazado na peça: a
      operação não gerou uma malha válida.")`. O cortador de `_parte_vazada` é raso (0,5 mm fora da face
      + a profundidade efetiva para dentro, limitada pela espessura local para manter 0,4 mm de parede),
      então o vazado é um rebaixo, não um furo passante;
    - **inlays**: abre os bolsões com `trimesh.boolean.difference([trabalho] + [p.malha for p in inlays],
      engine="manifold")` (se não houver salientes/vazados, `trabalho` é a própria base). Se devolver
      `Scene`, concatena as geometrias; falha vira `ValueError("Não foi possível rebaixar o relevo (inlay)
      na peça: ...")` e resultado vazio/inválido vira `ValueError("O rebaixo do relevo (inlay) não gerou
      uma malha válida.")`. Como o prisma do inlay tem topo em `t = 0` e base em `t = -profundidade`, o
      bolsão tem exatamente a forma do padrão e profundidade `max(relevo_mm, 0,40)`; a impressão
      permanece com z >= 0;
    - **pintura**: `paint_base = _pintar_relevo(Vt, Ft, salientes)` marca com `"8"` (filamento 2) os
      triângulos dos salientes cujo centroide está entre `t = 0,005 mm` e `t = h + 0,05 mm` a partir da
      origem da respectiva face e cuja projeção `(u,v)` cai numa célula preenchida do footprint (o resto
      fica `"4"`, filamento 1). `_pintar_relevo` pula partes `modo == "inlay"` **e `modo == "vazado"`**
      (o rebaixo fica no próprio filamento 1, sem pintura `"8"`);
    - **concatenação dos inlays**: se houver inlays, o resultado final é a concatenação de blocos
      `[trabalho] + [prismas dos inlays]` (com deslocamento de índices de face), e **todos os triângulos
      de cada prisma de inlay recebem `"8"`**. Sem inlays, usa-se `trabalho` direto. Em ambos os casos
      `_separar_vertices_coincidentes(V)` desloca vértices com a mesma posição (até 5 casas) em ~0,001 mm
      em X/Y (cada repetição um pouco mais) para o arquivo salvo não virar não-manifold quando o
      fatiador/leitor unir vértices coincidentes;
  - a geração não compara a contagem de corpos do resultado com a da base nem emite aviso genérico de
    corpos separados (os helpers `_contar_corpos`/`_corpos_base` ainda existem no módulo, mas não são
    chamados por `gerar_importado`). Permanecem apenas os avisos de elemento fora da face/cobertura
    emitidos pelo relevo e os erros de falha booleana. O `info` é recalculado sobre a malha final
    concatenada;
  - sem partes, `paint` fica todo `"4"` e a malha é gravada como antes (também passa por
    `_separar_vertices_coincidentes`);
  - valida o template só quando `caminho_template` é informado (falsy/`None` = perfil limpo, sem
    template): `if caminho_template: ... isfile(...) senão ValueError("Template 3MF não encontrado: ...")`;
  - grava com `nucleo.tresmf.escrever_3mf_generico(destino, V, F, paint, caminho_template,
    nome_objeto=nome_modelo)` (o helper escapa o nome para XML e valida o template): se
    `caminho_template` for `None`/falsy (perfil interno `limpo`), gera um **3MF limpo** só com
    geometria/`paint_color` e estrutura OPC mínima; se for o template final de um perfil (`abs_normal`,
    `pla_rapido`...), copia os arquivos do template, injeta a malha mantendo o perfil embutido e posiciona
    a peça na mesa pelo transform do build (seção 4). A malha fica centralizada em X/Y com base em z=0
    (no modo com template o build centraliza na mesa; no 3MF limpo o build usa transform identidade).
    Como união e diferenças booleanas trabalham na malha inteira em resolução cheia, a geração pode
    demorar alguns segundos em modelos grandes; inlays acrescentam a diferença booleana e a concatenação
    dos prismas, e vazados acrescentam a diferença booleana do cortador raso;
  - retorno no formato do contrato (`arquivo`, `caminho`, `verts`, `tris`, `tamanho_mb`, `avisos`,
    `info`).
- **Seleção de face no frontend (`web/js/componentes/visor3d.js`, `web/js/config.js`, `web/index.html`)**:
  o contrato técnico completo (destinos `DESTINOS_FACE`, chaves de `localStorage`, funções
  `atualizarBarra3D`/`definirModoSelecao`/`tratarCliqueFace3D`/`aplicarFaceNoItem`, `construirMalha` não
  indexada, raycaster, destaque `DestaqueFaces` com opacidades 0,5/0,18) está na seção “Seleção de face
  no 3D” de [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md). Para o autor do plugin, o essencial é: vista
  `"malha"` com `faces`/`ids_faces` válidos e campos `superficie_nome`/`superficie_logo`/`superficie_qr`
  no manifesto; o seletor do formulário reflete o valor gravado (`String(faceId)`) via
  `aoEditarItem`; vista `"placa"` não mostra a barra nem a seleção.

### 6.4 Migração de manifestos importados antigos (`atualizar_modelos_importados`)

- `app.py` chama `servicos.importacao.atualizar_modelos_importados(cfg)` no início de `main()`, antes de
  subir o servidor; o serviço delega para `nucleo.importar.atualizar_modelos_importados(modelos_dir=...)`.
  Se houver modelos migrados, imprime `Modelos importados atualizados: <ids>`; se a migração falhar por
  completo, imprime `AVISO: não foi possível migrar modelos importados: ...` e o servidor sobe mesmo
  assim.
- `SCHEMA_IMPORTADO = 6` e `_PASSOS_MIGRACAO` mapeia passos versionados aplicados em sequência:
  `0..3 → _migrar_legado_ate_4`, `4 → _migrar_4_para_5` e `5 → _migrar_5_para_6`. A função percorre
  `modelos/*/` em ordem alfabética e só considera pastas que tenham `base.stl` e `modelo.json`. Modelos já
  no schema **6** (ou maior) sem as capacidades (`schema_modelo == 1`, `motor == "malha"`,
  `layout == "flexivel"`) recebem **apenas** esses três campos, sem tocar em
  `campos`/`parametros`/`dados.json`; modelos já no schema 6 e com as capacidades não são tocados — a
  operação é idempotente. Importados migrados que já tinham o campo legado `template` o preservam (os
  novos não o trazem; o campo é ignorado pela geração via perfil).
- **Schema 4 → 5** (`_migrar_4_para_5` → `_migrar_manifesto_4_para_5`): altera **apenas o manifesto**, sem
  reescrever `dados.json`:
  - insere `acabamento_nome` no fim do grupo `Nome` e `acabamento_logo` no fim do grupo `Logo` (se ainda
    não existirem), com opções `filamento`/`vazado` e padrão `filamento`;
  - atualiza o campo `nome_mm` para o rótulo `"Tamanho do texto (mm)"` e garante a ajuda `"Altura da fonte
    usada para desenhar o nome."`;
  - transforma o parâmetro `fonte` existente em `{"id": "fonte", "rotulo": "Fonte do texto", "tipo":
    "fonte", "ajuda": "Fonte usada para desenhar o nome.", "default": "", "padrao": ""}` (remove
    `placeholder`) ou o acrescenta se faltar;
  - garante as capacidades e grava `"schema_importado": 5`.
- **Schema 5 → 6** (`_migrar_5_para_6` → `_migrar_manifesto_5_para_6`): altera **apenas o manifesto**, sem
  reescrever `dados.json`: acrescenta o parâmetro `vazado_profundidade_mm` (padrão 0,8, mínimo 0,2, máximo
  5, passo 0,1, rótulo "Profundidade do vazado (mm)") se faltar ou atualiza a definição existente;
  atualiza os campos `acabamento_nome`/`acabamento_logo` (rótulo/opções/ajuda "Vazado (rebaixo raso)" e
  explicação de que não é furo passante); garante as capacidades e grava `"schema_importado": 6`.
- **Schemas < 4** (`_migrar_legado_ate_4`): para cada modelo antigo:
  - preserva `id`, `nome`, `descricao`, `icone`, `estado`, `template`, `prefixo_arquivo` e campos extras
    (exceto chaves iniciadas em `_`);
  - recarrega `base.stl` com trimesh, roda `relevo.detectar_faces_planas` e recalcula `campos` e
    `parametros` com `_campos_importado(faces, padroes)` / `_parametros_importado()` (já no formato atual,
    com acabamento/fonte), gravando `"schema_importado": 4`, `"schema_modelo": 1`, `"motor": "malha"` e
    `"layout": "flexivel"`; em seguida o laço aplica o passo 4→5;
  - reescreve `dados.json` partindo de `_parametros_iniciais()` / `_item_inicial(faces)`: preserva
    `parametros` existentes (`update`) e **todos** os valores já existentes do item
    (`combinado.update(item)`), inclusive a chave antiga `superficie` se estiver presente. Para
    `schema == 2`, campos de personalização ainda iguais ao `default`/`padrao` antigo documentado no
    manifesto passam a usar os novos defaults (valores diferentes são preservados; `nome`, `arquivo` e
    chaves `superficie*` não entram nesse reset; schemas 0/1 não têm extração de defaults antigos). O
    caso especial `importado_15cm` (quando existir, com schema < 3) recalibra o item para os defaults
    novos mantendo `nome`/`arquivo` e chaves extras;
  - **schema 3 → 4** (e também para schemas anteriores, após o eventual reset): cada elemento herda a
    face única antiga — `sup_antiga = item["superficie"]` (ou `"0"` se ausente/vazia) e, para cada chave
    de `superficie_nome`/`superficie_logo`/`superficie_qr` **ausente** no item, grava `str(sup_antiga)`.
    Se a chave nova já existir, ela é preservada; a chave antiga `superficie` permanece nos dados
    (fallback inofensivo);
  - falhas de leitura/gravação em um modelo emitem AVISO no console e deixam aquele modelo como estava.
- **Atenção:** a migração não sabe distinguir um importado antigo de um plugin manual que também tenha
  `base.stl`: qualquer pasta com `base.stl` + `modelo.json` e `schema_importado` ausente/abaixo de 6 é
  tratada como importada. Um plugin manual com `base.stl` deve declarar `"schema_importado": 6` (para ser
  ignorado) ou não usar esse nome de asset.
- Cuidado ao editar manualmente o `modelo.json` de um importado: se `schema_importado` ficar ausente ou
  abaixo de 6, a próxima inicialização do `app.py` sobrescreve/ajusta `campos`/`parametros` pelo formato
  canônico (schemas < 4 também reescrevem `dados.json`; 4→5 e 5→6 preservam `dados.json`). Mantenha
  `"schema_importado": 6` depois de personalizar; se quiser um plugin totalmente próprio, converta-o em
  modelo manual (seção 6.6) e mantenha `"schema_importado": 6` para a migração ignorá-lo (se renomear o
  asset `base.stl`, aí sim pode remover o campo).

### 6.5 Testar a API `/api/importar` e o modelo importado

```powershell
cd <pasta-do-projeto>\Gerador
# em outro terminal, deixe o servidor rodando:
python app.py --no-browser --port 8765

# 1) montar o JSON (base64) e enviar (use um arquivo pequeno; nome sem acentos no exemplo ASCII)
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\caminho\peca.stl"))
@{ nome_arquivo = "peca.stl"; conteudo = $b64; nome = "Minha Peca" } | ConvertTo-Json -Compress | Set-Content -Encoding ascii importar.json
curl.exe -s -X POST http://127.0.0.1:8765/api/importar -H "Content-Type: application/json" --data-binary "@importar.json"
# resposta esperada (exemplo):
# {"ok": true, "id": "importado_minha_peca", "info": ["Arquivo: peca.stl (STL)", "Dimensões: ...", ...],
#  "avisos": [], "dimensoes": {"x": 40.0, "y": 30.0, "z": 5.0}, "faces": 1234, "vertices": 620}
```

- Para acentos no nome, prefira a interface ou gere o JSON com Python (`json.dumps(..., ensure_ascii=True)`
  escapa os caracteres e mantém o corpo ASCII).
- Erros esperados (HTTP 400, `{"ok": false, "erro": "..."}`): extensão inválida (`Formato não suportado:
  '.obj'. Envie um arquivo .stl ou .3mf.`), `Arquivo muito grande (maximo de 60 MB).`, base64 inválido,
  arquivo vazio/corrompido, malha sem faces/vértices, JSON acima de 90 MB (`Requisicao muito grande.`).
- Depois de importar, teste o modelo como qualquer outro (troque `importado_minha_peca` pelo `id`
  retornado). Para ver as faces disponíveis, consulte `GET /api/modelos` e leia
  `campos[id=superficie_nome].opcoes` (ou `superficie_logo`/`superficie_qr` — as três listas são iguais)
  no manifesto; o texto de cada opção é o rótulo mostrado ao usuário e o `valor` é o índice textual
  aceito nos campos `superficie_*`:

```powershell
'{"parametros":{"escala":50},"item":{"nome":"Teste"}}' | Out-File -Encoding ascii preview.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/importado_minha_peca/preview -H "Content-Type: application/json" --data-binary "@preview.json"
'{"parametros":{"escala":100},"itens":[{"nome":"Teste"}]}' | Out-File -Encoding ascii gerar.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/importado_minha_peca/gerar -H "Content-Type: application/json" --data-binary "@gerar.json"
```

- **Personalização por elemento em faces diferentes** — envie os checkboxes (`incluir_nome`,
  `incluir_logo`, `incluir_qr`), **cada seletor** (`superficie_nome`, `superficie_logo`, `superficie_qr`)
  e os campos de tamanho/posição do grupo correspondente. Exemplo genérico (nome e QR no topo `"0"`,
  logo na base `"1"`; troque `superficie_logo` para `"0"` se quiser a logo também no topo; use uma logo
  existente em `logos/`). Os campos `acabamento_nome`/`acabamento_logo` (`"filamento"`/`"vazado"`) são
  opcionais (omitidos = `"filamento"`):

```powershell
$item = @{
  nome = "Teste"; superficie_nome = "0"; incluir_nome = $true; texto_nome = "Ana Souza"
  nome_mm = 10; nome_x = 0; nome_y = 40
  superficie_logo = "1"; incluir_logo = $true; logo = "logos/<sua-logo>.svg"; logo_mm = 25; logo_x = 0; logo_y = 0
  superficie_qr = "0"; incluir_qr = $true; qr = "https://exemplo.com"; qr_mm = 40; qr_x = 0; qr_y = -30
} | ConvertTo-Json -Compress
@{ parametros = @{ escala = 100; relevo_mm = 0.6; resolucao_relevo_px_por_mm = 6 }; item = ($item | ConvertFrom-Json) } |
  ConvertTo-Json -Depth 6 -Compress | Set-Content -Encoding ascii preview_personalizado.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/importado_minha_peca/preview -H "Content-Type: application/json" --data-binary "@preview_personalizado.json"
```

- Na resposta do preview, confira `preview.vista3d`: `tipo` `"malha"`, `faces` com metadados (`indice`,
  `rotulo`, `normal`, `centro`, `area`) e `ids_faces` com o mesmo tamanho de `triangulos` (índice da face
  ou `-1`); `info` deve mostrar `Face selecionada` para as faces usadas e `logo (rente)` para a logo;
  `verso` é o render por baixo mostrando o inlay (continua no payload, mas a interface mostra só o 3D).
  Para gerar com personalização, use o mesmo objeto `item` dentro de `itens` (e `indice` opcional para
  gerar só um item). Sem `"perfil"` a API usa o padrão `"abs_normal"` (ABS — Normal, template da K2 Pro
  com regras do contexto e peça centralizada na mesa); para escolher outro combo, acrescente `perfil =
  "pla_rapido"` (etc.) ou `"limpo"` (interno, sem configurações de impressão) ao corpo:

```powershell
@{ parametros = @{ escala = 100; relevo_mm = 0.6; vazado_profundidade_mm = 0.8; resolucao_relevo_px_por_mm = 6 };
   itens = @($item | ConvertFrom-Json); indice = 0; perfil = "pla_rapido" } |
  ConvertTo-Json -Depth 6 -Compress | Set-Content -Encoding ascii gerar_personalizado.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/importado_minha_peca/gerar -H "Content-Type: application/json" --data-binary "@gerar_personalizado.json"
# resposta: {"ok": true, "perfil": "pla_rapido", "perfil_nome": "PLA — Rápido",
#            "resultados": [{"arquivo": "...", "perfil": "pla_rapido", ...}], "erros": []}
# perfis antigos (k2pro_abs_v1/v2) ou inexistentes -> HTTP 400 "Perfil de impressão inválido: ..."
```

- Sem `nome_mm`/`logo_mm`/`qr_mm`, o código usa os defaults da face de cada elemento. Item mínimo (só
  para exemplo; `superficie_*` ausente cai no fallback `superficie`/`"0"`):
  `{"parametros":{"escala":100,"relevo_mm":0.6,"resolucao_relevo_px_por_mm":6},"itens":[{"nome":"Teste","superficie_nome":"0","incluir_nome":true,"texto_nome":"Ana","superficie_logo":"1","incluir_logo":true,"logo":"logos/<sua-logo>.svg","superficie_qr":"0","incluir_qr":true,"qr":"https://exemplo.com"}]}`.
  Na geração, o relevo saliente e os prismas do inlay saem pintados `"8"` (filamento 2) e o restante
  `"4"`; não há aviso genérico de corpos separados (permanecem os avisos de elemento fora da
  face/cobertura e os erros de falha booleana).
- **Fonte e acabamento vazado via API**:
  - `curl.exe -s http://127.0.0.1:8765/api/fontes` devolve `{"ok": true, "padrao": "...", "fontes":
    [{"valor", "rotulo"}, ...]}` (fontes de `fontes/` + sistema/override). No corpo de preview/gerar,
    envie `"fonte": ""` (automática) ou um `valor` retornado pela API; caminho externo é rejeitado e cai
    na fonte padrão com aviso, como em `imagem.carregar_fonte`.
  - Para nome/logo vazados (rebaixo raso), envie `"acabamento_nome": "vazado"` e/ou
    `"acabamento_logo": "vazado"` no item e, se quiser mudar a profundidade, `"vazado_profundidade_mm"`
    nos parâmetros (padrão 0,8; mínimo 0,2; limitado pela espessura local para manter 0,4 mm de parede).
    O resultado tem um rebaixo raso em vez do prisma pintado (não atravessa a peça). Exemplo mínimo:
    `{"parametros":{"escala":100,"relevo_mm":0.6,"vazado_profundidade_mm":0.8,"fonte":"","resolucao_relevo_px_por_mm":6},"item":{"incluir_nome":true,"texto_nome":"Ana","nome_mm":10,"acabamento_nome":"vazado","superficie_nome":"0"}}`.
    No preview, `info`/`Personalização` mostram `nome (vazado 0,8 mm) (...)`; a malha do preview tem o
    rebaixo (diferença booleana; se falhar, é ignorada com aviso no console). No chaveiro QR os mesmos
    campos `acabamento_nome`/`acabamento_logo` existem no item, o rebaixo é feito na face de baixo (placa
    não é furada, QR intacto) e aparece em cinza sutil na textura 3D da base; `info` mostra `(vazado 0,8
    mm — rebaixo)`. Erro claro se a espessura não comportar 0,2 mm de rebaixo + 0,4 mm de parede.
- **Perfis e ZIP via API**: `GET /api/perfis` devolve o catálogo (`padrao`, `materiais`, `qualidades`,
  `perfis`, sem `limpo`); `POST /api/zip` recebe `{"arquivos": [basenames]}` e responde
  `application/zip` (`arquivos.zip`, salvo como `chaveiros.zip` pela interface). Contratos completos em
  [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).
- **Exclusão via API** — use apenas em um modelo de teste (a chamada apaga `modelos/<id>/` de verdade):
  `curl.exe -s -X DELETE http://127.0.0.1:8765/api/modelos/importado_minha_peca` devolve
  `{"ok": true, "id": "importado_minha_peca"}`; `DELETE .../chaveiro_qr` devolve HTTP 400 (`O modelo base
  Chaveiro QR não pode ser excluído.`); id inexistente devolve HTTP 404 (`Modelo não encontrado.`).

- Esses comandos gravam arquivos `.json` temporários na raiz (apague depois), criam uma pasta em
  `modelos/` e `.3mf` em `saida/`. Para desfazer um teste de importação, use o botão **Excluir modelo**
  ou apague a pasta `modelos/importado_<slug>/` (ou chame o DELETE acima).
- Teste direto do núcleo (sem servidor e sem gravar nada): carregue `reg.obter_manifesto(id)`,
  `reg.carregar_plugin(manifest=m)` e `p.visualizar({"escala": 100}, {})`, conferindo `vista3d['tipo']`,
  `len(vista3d['triangulos'])`, `faces`, `ids_faces`, `info` e `avisos`.

### 6.6 Limitações e como transformar em modelo personalizado

Limitações da personalização automática (schema 6):
- cada elemento pode ir em uma face diferente (`superficie_nome`, `superficie_logo`, `superficie_qr`),
  mas cada um usa **uma única face por vez** e todos compartilham a mesma lógica de prisma/relevo; o
  posicionamento é por deslocamento X/Y em mm no plano da face do elemento (não há arrastar na
  pré-visualização, e clicar na face no 3D apenas escolhe a face, não posiciona o elemento);
- o relevo é em **saliência** por padrão (`embutido 0,08 mm` + `relevo_mm`) ou, **somente quando o
  prisma saliente ficaria com `z_min < -0,005 mm`** (faces viradas para baixo, ex.: `base (-Z)` em
  z = 0, ou faces laterais perto da base), em **inlay rente** automático. Não existe opção manual de
  rebaixar/gravar uma face qualquer nem de escolher a profundidade do inlay: ela é
  `max(relevo_mm, 0,40 mm)`. O inlay é gerado como bolsão (diferença booleana) e os prismas do padrão
  preenchem o bolsão **concatenados** à malha final (não são unidos de volta por união booleana); todos
  os triângulos desses prismas recebem `"8"` e o resto `"4"`;
- nome e logo têm, além disso, o acabamento `"vazado"` (`acabamento_nome`/`acabamento_logo`), que é um
  **rebaixo raso**, não um furo passante: gera um prisma-cortador de 0,5 mm para fora da face + apenas
  `profundidade_efetiva` para dentro (limitada pela espessura local ao longo da normal para manter 0,4 mm
  de parede; mínimo 0,2 mm; aviso se limitada; `ValueError` de espessura insuficiente se
  `espessura_local - 0,4 < 0,2`). A profundidade vem do parâmetro global `vazado_profundidade_mm` (padrão
  0,8; mínimo 0,2). O vazado não é pintado (`_pintar_relevo` ignora `"vazado"`) e não gera prisma
  concatenado; o QR Code não tem opção vazada e não existe opção passante. Se a operação falhar, vira
  `ValueError("Não foi possível rebaixar o vazado na peça: ...")`; no preview a falha é ignorada com aviso
  no console (`AVISO: rebaixo vazado ignorado no preview (...)`) e mantém a peça sem o rebaixo. Em face
  muito fina o erro é claro; confira o preview e o fatiador;
- a única cor aplicada é o filamento 2 (`"8"`) nos triângulos do relevo/inlay; a base fica no filamento 1
  (`"4"`). Não há escolha de cor do relevo, terceiro filamento nem textura/pintura por face;
- as faces são detectadas por componentes conexos de faces coplanares (tolerância de 1° e 0,05 mm),
  limitadas às **12 maiores**, com limiar de área `max(2 mm², 0,15% da área total)`: superfícies curvas,
  malhas muito facetadas ou com faces planas pequenas podem gerar opções pequenas/ruins ou nenhuma face
  adequada; a lista de `superficie_nome`/`superficie_logo`/`superficie_qr` no manifesto é um retrato da
  importação/migração;
- a união dos salientes e as diferenças dos vazados/inlays usam boleanos `manifold3d`: se a face for
  côncava/irregular ou a posição cair fora da área real da face, o elemento pode ficar fora da superfície
  (o preview emite os avisos de "fora da face/cobertura" para o elemento; confira a pré-visualização e o
  fatiador). Malhas abertas/auto-intersectadas podem falhar (`ValueError("Não foi possível unir o relevo
  à peça: ...")`, `ValueError("Não foi possível rebaixar o vazado na peça: ...")` ou
  `ValueError("Não foi possível rebaixar o relevo (inlay) na peça: ...")`);
- a geração não simplifica a malha e faz união/diferença na resolução escolhida (4/6/8 px/mm): modelos
  grandes podem levar alguns segundos; inlays acrescentam a diferença booleana e a concatenação dos
  prismas, e vazados acrescentam a diferença booleana do cortador;
- o preview 3D simplifica a base (até 8000 triângulos) e o relevo/inlay (orçamento de 10000 triângulos),
  usa resolução de relevo ≤ 3 px/mm, afasta os inlays 0,02 mm para fora só para exibição (anti
  z-fighting) e aplica a diferença booleana dos cortadores vazados sobre a base simplificada. A
  classificação da base para o clique usa tolerância de 0,15 mm ao plano e cobertura da face; triângulos
  fora das faces detectadas ficam com `ids_faces = -1` (sem seleção). A seleção por clique só existe em
  vista `"malha"` com `faces` e `ids_faces` — vista `"placa"` (`chaveiro_qr`) não tem a barra.
  `frente`/`verso` dependem de matplotlib (podem vir `None` sem quebrar a geração) e continuam no payload,
  mas a interface exibe somente o 3D;
- não converte unidades nem reorienta a peça: assume mm e mantém a orientação original (só translada);
  malhas abertas/não-manifold recebem apenas reparos leves e aviso; cores/materiais de um 3MF de origem
  são descartados (o 3MF é concatenado em uma malha única).

Quando é preciso editar o `gerador.py` manualmente (ir além do fluxo automático):
- rebaixos/gravação em faces que não estão viradas para baixo, controle manual da profundidade do
  rebaixo, furos/recortes, encaixes, texto curvo ou deformado, ou regras próprias de posicionamento;
- recorte vazado/gravação em outras regras além do prisma de rebaixo raso simples ou em QR Code;
- posicionar elementos arrastando na face, usar outra cor/filamento para o relevo, ou outro
  perfil/template;
- qualquer parâmetro além de escala, relevo, profundidade do vazado, fonte e resolução (dimensões da
  peça, rotação/reorientação, resolução da malha base, faces além das 12 detectadas...).

**Transformando um modelo importado em personalizado** (dentro da própria pasta dele):
1. Mantenha `modelos/importado_<slug>/base.stl` como asset: ele já está em mm, centrado em X/Y e com a
   base em z=0 (não é preciso renormalizar de novo se usar a escala 100). Você pode continuar com o
   mesmo `id`/pasta ou renomear a pasta para `modelos/<id>/` — nesse caso ajuste `"id"` e
   `"estado": "modelos/<id>/dados.json"` no `modelo.json` (o `id` deve ser igual ao nome da pasta).
2. Edite `modelo.json`: acrescente os `campos`/`parametros` desejados (seção 3), `parametros_padrao` se
   quiser que `visualizar({}, {})` funcione de primeira, e atualize `nome`/`descricao`/`icone`. Registre
   `"licenca"`/`"fonte_url"` se ainda não tiver. Mantenha `prefixo_arquivo` e as capacidades
   (`schema_modelo`, `motor`, `layout`) — ou ajuste com critério (ex.: `motor: "placa"`, `layout: "fixo"`
   para um plugin extrudado). Opcionalmente defina `miniatura` (URL; fallback quando não há foto 3D
   gerada). Não é preciso criar `template` (se um importado migrado já tiver o campo legado, pode mantê-lo
   ou removê-lo; ele não é usado pela geração via perfil).
3. Substitua o `gerador.py` wrapper por um plugin completo (contrato da seção 4):
   - carregue `base.stl` com `trimesh.load(os.path.join(AQUI, "base.stl"), file_type="stl")` (use cache
     por processo, como em `nucleo/importado.py`); se quiser manter o parâmetro `escala`, aplique
     `malha.apply_scale(escala/100.0)` e renormalize X/Y/z;
   - aplique as personalizações: boleanos com `trimesh` + `manifold3d` (gravar texto/logo em relevo,
     cortar furos/vazados, fazer rebaixos) e/ou pinte faces montando `paint` (`"4"` filamento 1, `"8"`
     filamento 2) por triângulo — por exemplo, classificando faces por posição (topo em `z` alto, dentro
     de uma região etc.) ou usando máscaras de `nucleo.imagem` (texto/logo/QR) para decidir quais faces
     recebem `"8"`; para peças planas, a abordagem de placa da seção 9 (`malha_extrusada`) também pode ser
     reutilizada; se quiser manter o relevo de nome/logo/QR e só acrescentar outra lógica, dá para
     reaproveitar `nucleo.relevo.detectar_faces_planas`/`construir_relevo` como referência (o
     `nucleo/importado.py` já faz união/diferença de salientes, vazados e inlays, concatenação e pintura
     por cima deles);
   - garanta a malha final em mm, centralizada em X/Y e com base em z=0, e grave com
     `tresmf.escrever_3mf_generico(destino, V, T, paint, caminho_template, nome_objeto=...)`;
   - no `visualizar`, devolva `vista3d` tipo `"malha"` com `cores` coerentes com `paint` (lembre da
     conversão Y-up `(x, z, -y)` usada pelo frontend; `nucleo/importado.py` mostra um exemplo pronto) e
     `frente`/`verso` próprios ou `None` (o backend continua devolvendo esses campos, mas a interface
     exibe somente o 3D).
4. Teste com os comandos do Passo 6/Passo 7 (seção 5) e revise o checklist (seção 8). Se quiser manter o
   preview/geração genéricos (inclusive o relevo automático), continue usando o wrapper e
   `nucleo.importado` — não altere `nucleo/` para customizar um modelo específico. Ao converter em
   plugin manual, **mantenha `"schema_importado": 6`** (a migração ignora modelos nesse schema) para não
   ter os campos sobrescritos na próxima inicialização do `app.py`; se renomear/remover o asset
   `base.stl`, pode remover o campo.

Exemplo mínimo de carga e pintura por face no novo `gerador.py` (trecho ilustrativo; importe `os`,
`trimesh`, `nucleo.modelos`, `nucleo.preview`, `nucleo.tresmf` etc.):

```python
AQUI = os.path.dirname(os.path.abspath(__file__))
_CACHE = {}


def _base():
    caminho = os.path.join(AQUI, "base.stl")
    st = os.stat(caminho)
    chave = (caminho, st.st_mtime_ns, st.st_size)
    if chave not in _CACHE:
        _CACHE.clear()
        _CACHE[chave] = trimesh.load(caminho, file_type="stl")
    return _CACHE[chave].copy()


def _malha(parametros):
    malha = _base()
    escala = float((parametros or {}).get("escala", 100) or 100)
    if escala != 100.0:
        malha.apply_scale(escala / 100.0)
    lo, hi = malha.bounds
    centro = (lo + hi) / 2.0
    malha.apply_translation([-centro[0], -centro[1], -lo[2]])
    # exemplo: faces do topo (z acima de 80% da altura) no filamento 2
    z = malha.triangles_center[:, 2]
    zmax = float(malha.bounds[1][2])
    paint = ["8" if zi > 0.8 * zmax else "4" for zi in z]
    return malha, paint
```

Adapte `paint`/`cores` e o preview ao seu caso; `base.stl` continua sendo a fonte da verdade.

---

## 7. Personalizações comuns e como implementá-las

As dicas abaixo valem para plugins personalizados em geral, inclusive para o `gerador.py` reescrito de um
modelo importado (seção 6.6). O fluxo automático de importação (seção 6) já aplica **nome, logo e QR Code
em relevo** numa face plana (filamento 2) e deixa o resto no filamento 1, mas **não** aplica as demais
personalizações desta seção (furos, rebaixos, outras cores/posições, regras próprias).

- **Texto / nome**: `f = imagem.carregar_fonte({"fonte": cfg.get("fonte")}, int(round(tam_mm*res)),
  avisos)` (usa a resolução segura de `nucleo.fontes`: `""`/`auto` = fonte automática; só aceita
  `fontes/`, diretórios do sistema/override; registra aviso e cai para a fonte padrão/Pillow se faltar),
  `linhas = imagem.quebrar_linhas_nome(texto, f, largura_max_px)` (respeita `\n` e quebra nos espaços),
  desenhe com `PIL.ImageDraw` em imagem `"L"` e converta `np.array(img) > 128`. Centralize com
  `anchor="mm"`. Avise se alguma linha ou o bloco sair da placa.
- **Escolha de fonte (`tipo: "fonte"`)**: declare no manifesto `{"id": "fonte", "rotulo": "Fonte do
  texto", "tipo": "fonte", "padrao": ""}` (em `parametros` ou `campos`); o frontend renderiza um
  `<select>` com `GET /api/fontes`, opção provisória para valor fora da lista e fallback para texto se o
  endpoint falhar. No plugin, leia `parametros.get("fonte")` (ou `item.get("fonte")`) e passe para
  `imagem.carregar_fonte({"fonte": valor}, tam_px, avisos)`; não abra `ImageFont.truetype(caminho)`
  direto com caminho arbitrário.
- **Logo SVG/PNG**: resolva o caminho com `caminhos.caminho_logo(item["logo"], raiz=RAIZ)` (retorna `""`
  se estiver fora de `logos/`) e então `imagem.mascara_logo(caminho, w_px, h_px)` (escolhe por extensão)
  → `imagem.svg_mask` ou `imagem.png_mask`. Limitações: SVG suporta `path/rect/circle/ellipse/polygon/
  polyline` agrupados, `fill` (atributo/estilo), `transform` e `<use>` com referência **local** a um `id`
  (`href="#id"` ou `xlink:href="#id"`, com limite de profundidade 12); **não** aplica `clip-path`, `mask`,
  gradientes (viram preto), `stroke`, `<text>`/`<image>`, `<symbol>` nem referências `<use>` circulares,
  profundas ou não locais. PNG: se houver transparência, usa a silhueta (`alpha > 128`, qualquer cor); se
  for opaco, usa pixels escuros (`média RGB < 150`). Sempre trate `m.any() == False` (logo vazia/invisível)
  e arquivo inexistente com aviso e geração sem logo.
- **QR Code**: `qr = imagem.qr_matrix(texto)` (matriz booleana, correção M, sem borda); amplie com
  `np.kron(qr, np.ones((lado, lado), bool))` e cole com `inteiro, n = imagem.colar(destino, patch, ox,
  oy)`. `inteiro=False` indica que parte saiu do canvas. Um módulo inteiro em pixels evita QR borrado; se
  quiser alinhamento perfeito ao grid, use `lado` inteiro e `ox/oy` inteiros.
- **Furos**: monte o contorno externo e os furos como polígonos em mm (y do topo) e teste com
  `matplotlib.path.Path(...).contains_points` sobre os centros dos pixels: `placa = dentro & ~furo`.
  Cuidado: `Path(pontos, closed=True)` descarta o último vértice (usa-o como marcador de fechamento);
  repita o primeiro ponto no fim (`np.vstack([poly, poly[:1]])`) ou o polígono perde um lado. Passe
  `hole` (ou lista) para `_mask` e para `malha_extrusada`/`escrever_3mf` para que a borda seja projetada
  na curva real. Mantenha o furo afastado das bordas (parede mínima). Em malhas arbitrárias, faça a
  diferença booleana com `trimesh` + `manifold3d` antes de exportar.
- **Acabamento vazado (rebaixo raso)**: no manifesto, use os campos de item `acabamento_nome` e
  `acabamento_logo` (`select` com `"filamento"`/`"vazado"`, opção vazada rotulada "Vazado (rebaixo raso)",
  padrão `"filamento"`) e o parâmetro global `vazado_profundidade_mm` ("Profundidade do vazado (mm)",
  padrão 0,8, mínimo 0,2, passo 0,1) — o exemplo do `chaveiro_qr` na seção 3 já traz esse formato.
  Normalize o valor de forma tolerante (`"vazado"`/`"vazada"` sem caixa/acentos; qualquer outro valor =
  `"filamento"`). Calcule a profundidade efetiva limitada pela espessura para manter parede mínima de
  0,4 mm (`min(solicitada, espessura_local - 0,4)`; avise se limitada e levante `ValueError` se
  `espessura_local - 0,4 < 0,2`). Em **placa**, use uma máscara `rebaixo` na face de baixo (mesmo
  espaço/espelhamento de `base`, sem pintar `"8"` nem furar a placa), gere a malha com
  `malha_extrusada(..., rebaixo_base=rebaixo & placa, profundidade_rebaixo=...)` ou
  `tresmf.escrever_3mf(..., rebaixo_base=..., profundidade_rebaixo=...)` (3 níveis de Z, paredes
  internas, watertight) e passe `rebaixo=` ao `preview.preview_verso`/`preview.textura_base_data_url`
  (cinza sutil). Em **malha**, gere um prisma fechado raso (0,5 mm para fora da face + profundidade
  efetiva para dentro, sem atravessar; `relevo._parte_vazada(..., profundidade_mm=...)`) e aplique
  `trimesh.boolean.difference([...], engine="manifold")`; no preview, use o mesmo corte com fallback
  seguro (sem rebaixo) se a operação falhar. **Não existe opção passante.**
- **Duas cores (2 filamentos)**: no padrão de placa, passe máscaras `topo`/`base` (pintam `"8"`); o resto
  recebe `"4"` automaticamente. No `vista3d` tipo `"placa"`, as texturas RGBA codificam as mesmas
  máscaras. Em malha arbitrária, monte `paint` com `"4"`/`"8"` por triângulo e `cores` coerentes no
  preview. No fluxo automático, `nucleo/importado._pintar_relevo(V, F, partes)` faz isso para os relevos
  salientes: começa tudo em `"4"`, pula partes `modo == "inlay"` e `modo == "vazado"` e marca `"8"` nos
  triângulos de cada saliente cujo centroide cai entre `t = 0,005` e `h + 0,05` mm da face e numa célula
  preenchida do footprint. Os prismas de inlay são concatenados depois e recebem `"8"` em todos os seus
  triângulos; os vazados (rebaixo raso) são subtraídos por `boolean.difference`, não ficam pintados e não
  atravessam a peça.
- **Escala / posição**: parâmetros em mm convertidos para pixels com `res` (`px = round(mm * res)`).
  Reduza com `>= 1 px` (`max(1, ...)`) para não sumir. Cuidado com arredondamentos: o tamanho efetivo em
  mm é `px / res`. Alinhe elementos ao pixel (não ao subpixel) para evitar serrilhado; para texto,
  aumente a resolução (`10 px/mm`) ou o tamanho da fonte.
- **Resolução**: `res` maior = mais detalhe, mais triângulos e arquivo maior (o `chaveiro_qr` usa 8 px/mm
  por padrão e oferece 6/8/10; a 6 px/mm o arquivo cai bastante). Ofereça um `select` de resolução como
  no `chaveiro_qr`. Evite resoluções que gerem malhas gigantes (ex.: > 1–2 milhões de triângulos) sem
  avisar.
- **Caminhos**: prefira assets dentro de `modelos/<id>/`; logos ficam em `logos/` e devem ser resolvidas
  com `nucleo.caminhos.caminho_logo`; fontes `.ttf`/`.otf` ficam em `fontes/` (ou vêm do sistema/override)
  e são resolvidas por `nucleo.fontes.resolver_fonte`/`imagem.carregar_fonte`. O estado (`dados.json`) fica
  sempre dentro da pasta do modelo (`nucleo.estado.caminho_estado`). Não referencie arquivos do usuário
  fora dessas pastas sem necessidade.

---

## 8. Checklist de qualidade / aceite

- [ ] Licença do modelo original verificada e fonte/licenção registradas.
- [ ] `modelo.json` é JSON válido (UTF-8), com `id` único `[A-Za-z0-9_-]+` igual ao nome da pasta;
      declara (ou aceita os defaults de) `schema_modelo`, `motor` (`"placa"`/`"malha"`) e `layout`
      (`"fixo"`/`"flexivel"`); `miniatura`, se usada, é uma URL válida com fallback para a foto 3D gerada e
      para o ícone.
- [ ] `campos`/`parametros` têm `id`s únicos, rótulos claros e tipos suportados; obrigatórios marcados.
- [ ] Estado salvo no formato canônico `{"parametros": {...}, "itens": [...]}` em
      `modelos/<id>/dados.json` (ou caminho relativo de `estado`, sempre dentro da pasta do modelo);
      gravação atômica e lock; o `chaveiro_qr` funciona sem `dados.json` graças a `parametros_padrao` e
      converte estado legado automaticamente; defaults ausentes do manifesto são mesclados em memória
      por `carregar_estado` sem sobrescrever valores salvos; `modelos/*/dados.json` e
      `modelos/importado_*` não são versionados.
- [ ] Se o modelo usa fonte/texto: campo/parâmetro `tipo: "fonte"` com `padrao: ""` (ou valor de
      `GET /api/fontes`), renderização como seletor na interface, resolução segura por
      `imagem.carregar_fonte`/`fontes.resolver_fonte` (nada de abrir caminho arbitrário) e fallback com
      aviso quando a fonte falta; se usa nome/logo em placa, o acabamento `filamento`/`vazado` funciona
      (padrão `filamento`) como no `chaveiro_qr` — vazado é rebaixo raso na face de baixo com
      `vazado_profundidade_mm` (padrão 0,8), limitado pela espessura, placa sem furo passante.
- [ ] `visualizar({}, {})` e `visualizar(parametros_exemplo, item_exemplo)` rodam sem exceção; item vazio
      usa padrões ou devolve `ValueError` amigável.
- [ ] Mensagens de erro e avisos são em português, claras e orientam a correção (não vazam stack trace).
- [ ] `gerar` produz um `.3mf` real em `saida/`, retorna `arquivo/verts/tris/tamanho_mb/avisos` (e `info`),
      e o nome é seguro (`slug`, sem acentos/espaços).
- [ ] Nomes duplicados geram `_2`, `_3` pelo servidor; o plugin não sobrescreve arquivos de outros itens.
- [ ] 3MF validado: zip íntegro, malha fechada (0 arestas abertas), volume > 0, bbox coerente, z começando
      em 0, centralizada, cabe na mesa. No perfil interno `limpo` há só `[Content_Types].xml`,
      `_rels/.rels` e `3D/3dmodel.model` (sem `Metadata/project_settings.config`/G-code/miniaturas,
      transform identidade); nos perfis automáticos (`abs_normal` etc.) o template final (base.3mf +
      configurações substituídas) é injetado com o perfil embutido e o `<build><item>` tem o transform que
      centraliza a peça na mesa (lido de `printable_area`/`printable_height`); peça maior que a mesa é
      centralizada sem erro (avisos do plugin mantidos).
- [ ] Perfis: `GET /api/perfis` devolve `padrao: "abs_normal"`, `materiais`, `qualidades` e os combos
      `material_qualidade` (sem `limpo`); JSONs/base/regras válidos; novo material/qualidade em JSON
      aparece sem mudar código; cache em `saida/.cache_perfis/<sha1>.3mf` invalida quando o conteúdo
      muda; `gerar` sem `perfil` usa `abs_normal`, combo válido aplica base→material→qualidade→regras com
      o contexto da peça e perfil antigo/inválido retorna HTTP 400; a resposta traz `perfil`/
      `perfil_nome` e cada resultado traz `perfil`.
- [ ] Interface: os seletores "Material" e "Qualidade" aparecem na área de geração (padrão ABS — Normal,
      persistido em `localStorage` como `${material}_${qualidade}`, fallback `limpo` com aviso se a API
      falhar), a descrição do combo aparece, os resultados mostram o perfil usado e o botão "Baixar todos
      (.zip)" chama `POST /api/zip` e baixa um ZIP válido com os `.3mf` gerados.
- [ ] `vista3d` coerente com o 3MF (dimensões, furos, cores, orientação); `frente`/`verso` legíveis (e
      continuam no payload, embora a interface mostre só o 3D).
- [ ] Texturas transparentes fora da silhueta e no tamanho exato da placa; base espelhada como impressa.
- [ ] Logo/QR/texto fora da placa geram aviso (e não corte silencioso).
- [ ] (Se importado automaticamente) `modelos/importado_<slug>/` contém `base.stl`, `modelo.json`,
      `dados.json` e `gerador.py`; `id` igual ao nome da pasta; `estado` aponta para
      `modelos/<id>/dados.json`; `base.stl` está em mm, centrado em X/Y e com base em z=0.
- [ ] (Se importado) `modelo.json` tem `tipo_peca: "importado"`, **sem `template`** (migrados antigos
      podem manter o campo legado e podem não ter `tipo_peca`), `"schema_importado": 6`, `schema_modelo:
      1`, `motor: "malha"`, `layout: "flexivel"`, campos dos grupos `Peça`/`Nome`/`Logo`/`QR Code` e
      parâmetros `escala`, `relevo_mm`, `vazado_profundidade_mm` (padrão 0,8, mínimo 0,2), `fonte` (tipo
      `"fonte"`, padrão `""`) e `resolucao_relevo_px_por_mm`, conforme as tabelas da seção 6.2; `dados.json`
      inicial tem checkboxes `false`, `superficie_*` `"0"`, `acabamento_*` `"filamento"` (itens migrados
      podem manter `superficie` e `fonte` antigos; estados sem `vazado_profundidade_mm` recebem 0,8 em
      memória).
- [ ] (Se importado) Campos dos grupos `Nome`/`Logo`/`QR Code` são condicionais no frontend (com
      `incluir_*` desmarcado ficam ocultos; valores preservados). Preview 3D (`vista3d` tipo `"malha"`
      com `faces` `{indice, rotulo, normal, centro, area}` e `ids_faces` do tamanho de `triangulos`),
      `frente`/`verso` (render por baixo, `azim=122`, `elev=-32`, mantidos no payload), escala e geração
      funcionam; avisos são compreensíveis. Sem personalização, o arquivo usa a malha completa, o perfil
      escolhido (padrão `abs_normal`; `limpo` interno aceito) e todas as faces em `"4"` (filamento 1).
- [ ] (Se importado, com personalização) `incluir_nome`/`incluir_logo`/`incluir_qr` aplicam cada elemento
      na face do seu seletor, com fallback para item antigo com só `superficie`; salientes saem
      fechados/embutidos 0,08 mm e unidos à base; em face virada para baixo o elemento vira inlay rente
      (bolsão com profundidade `max(relevo_mm, 0,40)`, prismas em `"8"`; base em `"4"`) com z >= 0; avisos
      de elemento fora da face aparecem quando aplicável (sem aviso genérico de corpos separados). O
      preview mostra relevo/inlay em `#243447` (inlay deslocado 0,02 mm) e o destaque das faces; a
      interface exibe somente o 3D.
- [ ] (Se importado, com acabamento vazado) `"vazado"` gera um cortador **raso** (0,5 mm fora da face +
      `profundidade_efetiva` para dentro, sem atravessar; padrão 0,8 mm, mínimo 0,2, limitado por
      `espessura_local - 0,4` com aviso; erro claro se a espessura não permitir) e `boolean.difference`
      na geração; a malha final não tem pintura `"8"` no rebaixo; o preview mostra o rebaixo (ou ignora
      com aviso no console se falhar); `info`/resumo mostram `(vazado 0,8 mm)`; QR Code nunca vira
      vazado; `"filamento"` mantém saliente/inlay. Migrações 4→5 e 5→6 preservam `dados.json`.
- [ ] (Se importado, interação 3D) A barra mostra só os destinos com campo `superficie_*` (Nome azul,
      Logo violeta, QR âmbar) e o botão "Selecionar face"; o modo padrão é girar e clicar nunca altera a
      face. Só no modo "Selecionando face (Esc cancela)" um clique sem arrastar (<=3 px, <350 ms, sem
      segundo ponteiro/botão, sem giro/zoom do OrbitControls) aplica a face ao destino ativo, atualiza o
      seletor, salva e atualiza o preview; ao aplicar volta a girar; clique sem face mantém o modo ativo;
      `Esc` cancela; reset ao trocar item/modelo/cena/overlay; `chaveiro_qr` (vista `"placa"`) não mostra
      a barra nem o modo.
- [ ] (Se personalizado a partir de importado, indo além do schema 6) `base.stl` preservado, `modelo.json`
      com os novos campos e `gerador.py` próprio testado com `visualizar({}, {})` e geração de `.3mf`;
      `schema_importado: 6` mantido (para a migração ignorar o manifesto) ou asset renomeado.
- [ ] Exclusão: `DELETE /api/modelos/<id>` remove `modelos/<id>/` e retorna `{"ok": true, "id"}`;
      `chaveiro_qr` (e qualquer modelo com `"protegido": true`) retorna HTTP 400 e continua intacto; id
      inexistente retorna 404; o botão **Excluir modelo** pede confirmação e recarrega a galeria; caches
      de plugins/malhas são invalidados.
- [ ] Segurança: POSTs com `Content-Type: application/json`, `Host`/`Origin` validados (403 quando
      inválidos), logos restritas a `logos/`, fontes a `fontes/` + sistema/override, estado dentro da
      pasta do modelo, limite de logo 10 MB; `python -m pytest` e `python -m ruff check .` passam.
- [ ] `perfis/k2pro/base.3mf`, `perfis/materiais/*.json`, `perfis/qualidades/*.json`, `perfis/regras.json`,
      `app.py`, `nucleo/` e outros modelos intactos; `chaveiro_qr` sem regressão; cache gravado só em
      `saida/.cache_perfis/`.
- [ ] Modelo aparece sozinho na galeria; Salvar, Previsualizar e Gerar funcionam pela interface.

---

## 9. Exemplo esqueleto copiável: `placa_nome`

Placa retangular extrudada com nome na face de cima, logo opcional na face de baixo (espelhada, como no
chaveiro) e furo opcional. Crie `modelos/placa_nome/modelo.json` e `modelos/placa_nome/gerador.py`.

**`modelos/placa_nome/modelo.json`**

```json
{
  "id": "placa_nome",
  "nome": "Placa com Nome",
  "descricao": "Placa retangular com nome na frente, logo opcional no verso e furo opcional.",
  "icone": "🪪",
  "schema_modelo": 1,
  "motor": "placa",
  "layout": "fixo",
  "tipo_peca": "chaveiro",
  "prefixo_arquivo": "placa",
  "licenca": "Modelo original do projeto (MIT)",
  "parametros_padrao": {"largura": 80, "altura": 30, "espessura": 3, "furo_diam": 4, "resolucao_px_por_mm": 8},
  "campos": [
    {"id": "nome", "rotulo": "Nome", "tipo": "texto", "multilinha": true, "obrigatorio": true,
     "placeholder": "Ex.: Ana Souza", "ajuda": "Quebra linha automaticamente; use \\n para forçar."},
    {"id": "logo", "rotulo": "Logo (verso)", "tipo": "logo", "obrigatorio": false,
     "ajuda": "SVG ou PNG. Deixe vazio para gerar sem logo."},
    {"id": "arquivo", "rotulo": "Nome do arquivo (opcional)", "tipo": "texto", "obrigatorio": false,
     "placeholder": "Automático"}
  ],
  "parametros": [
    {"id": "largura", "rotulo": "Largura (mm)", "tipo": "numero", "min": 20, "max": 180, "passo": 0.5},
    {"id": "altura", "rotulo": "Altura (mm)", "tipo": "numero", "min": 10, "max": 100, "passo": 0.5},
    {"id": "espessura", "rotulo": "Espessura (mm)", "tipo": "numero", "min": 1, "max": 10, "passo": 0.5},
    {"id": "nome_mm", "rotulo": "Altura da fonte (mm)", "tipo": "numero", "min": 2, "max": 30, "passo": 0.5},
    {"id": "logo_mm", "rotulo": "Tamanho da logo (mm)", "tipo": "numero", "min": 2, "max": 80, "passo": 0.5},
    {"id": "furo_diam", "rotulo": "Diâmetro do furo (mm)", "tipo": "numero", "min": 0, "max": 12, "passo": 0.5,
     "ajuda": "0 = sem furo. Furo no canto superior esquerdo."},
    {"id": "fonte", "rotulo": "Fonte do texto", "tipo": "fonte", "padrao": ""},
    {"id": "espelhar_base", "rotulo": "Espelhar logo no verso", "tipo": "checkbox"},
    {"id": "resolucao_px_por_mm", "rotulo": "Resolução da malha", "tipo": "select", "opcoes": [
      {"valor": 6, "rotulo": "6 px/mm — arquivo menor"},
      {"valor": 8, "rotulo": "8 px/mm — padrão"},
      {"valor": 10, "rotulo": "10 px/mm — mais detalhe"}
    ]}
  ]
}
```

**`modelos/placa_nome/gerador.py`**

```python
# -*- coding: utf-8 -*-
"""Modelo: Placa com Nome (placa extrudada, nome na frente e logo no verso)."""
import os

import numpy as np
from PIL import Image, ImageDraw
from matplotlib.path import Path as MPath

from nucleo import caminhos, imagem, modelos, preview, tresmf

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = modelos.RAIZ
PADRAO = {"largura": 80, "altura": 30, "espessura": 3, "nome_mm": 8, "logo_mm": 16,
          "furo_diam": 4, "fonte": "", "espelhar_base": True, "resolucao_px_por_mm": 8}


def _cfg(parametros):
    cfg = dict(PADRAO)
    for k, v in (parametros or {}).items():
        if v is not None and v != "":
            cfg[k] = v
    return cfg


def _contorno(cfg):
    W, H = float(cfg["largura"]), float(cfg["altura"])
    outline = np.array([(0, 0), (W, 0), (W, H), (0, H)], dtype=float)
    fd = float(cfg.get("furo_diam") or 0)
    if fd <= 0:
        return outline, None
    fx, fy, r = 6.0, 6.0, fd / 2.0          # furo com centro em (6, 6) mm do topo/esquerda
    if fx - r < 1.5 or fy - r < 1.5 or fx + r > W - 1.5 or fy + r > H - 1.5:
        raise ValueError("furo_diam grande demais para a placa (use no maximo %.1f mm)" % (2 * min(W, H) / 5.0))
    hole = np.array([(fx + r * np.cos(t), fy + r * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 48, endpoint=False)])
    return outline, hole


def _desenhar(cfg, item, res):
    rotulo = item.get("nome") or item.get("arquivo") or "?"
    nome = str(item.get("nome") or "").strip()
    if not nome:
        raise ValueError("[%s] preencha o campo 'nome'." % rotulo)
    W, H = int(round(float(cfg["largura"]) * res)), int(round(float(cfg["altura"]) * res))
    outline, hole = _contorno(cfg)
    yy, xx = np.mgrid[0:H, 0:W]
    pts = np.column_stack([((xx + 0.5) / res).ravel(), ((yy + 0.5) / res).ravel()])
    # Path(..., closed=True) ignora o ultimo vertice; repita o primeiro para fechar o poligono
    placa = MPath(np.vstack([outline, outline[:1]]), closed=True).contains_points(pts).reshape(H, W)
    if hole is not None:
        placa &= ~MPath(np.vstack([hole, hole[:1]]), closed=True).contains_points(pts).reshape(H, W)
    topo = np.zeros((H, W), dtype=bool)
    base = np.zeros((H, W), dtype=bool)
    avisos = []

    # Nome na face de cima (legivel de cima)
    tam_px = max(1, int(round(float(cfg["nome_mm"]) * res)))
    fonte = imagem.carregar_fonte({"fonte": cfg.get("fonte")}, tam_px, avisos)
    largura_max = float(cfg["largura"]) * 0.86 * res
    linhas = imagem.quebrar_linhas_nome(nome, fonte, largura_max)
    passo = tam_px * 1.08
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    cy = float(cfg["altura"]) * res / 2.0
    y0 = cy - (len(linhas) - 1) * passo / 2.0
    for k, linha in enumerate(linhas):
        draw.text((W / 2.0, y0 + k * passo), linha, font=fonte, fill=255, anchor="mm")
        if fonte.getlength(linha) > largura_max + 1:
            avisos.append("[%s] linha maior que a placa -> '%s'; reduza nome_mm ou use \\n" % (rotulo, linha))
    if len(linhas) * passo > H * 0.9:
        avisos.append("[%s] o nome ocupa mais que a altura da placa; reduza nome_mm" % rotulo)
    topo |= np.array(img) > 128

    # Logo na face de baixo (opcional)
    logo = str(item.get("logo") or "").strip()
    if logo:
        caminho = caminhos.caminho_logo(logo, raiz=RAIZ)
        if not caminho:
            avisos.append("[%s] logo fora de logos/ -> %s; gerado sem logo" % (rotulo, logo))
        elif os.path.isfile(caminho):
            lado = max(1, int(round(float(cfg["logo_mm"]) * res)))
            try:
                m = imagem.mascara_logo(caminho, lado, lado)
            except Exception as erro:
                m = None
                avisos.append("[%s] erro ao ler a logo -> %s (%s); gerado sem logo" % (rotulo, caminho, erro))
            if m is not None and not m.any():
                avisos.append("[%s] logo vazia ou invisivel -> %s; gerado sem logo" % (rotulo, caminho))
            elif m is not None:
                inteiro, _ = imagem.colar(base, m, int(round(W / 2 - lado / 2)), int(round(H / 2 - lado / 2)))
                if not inteiro:
                    avisos.append("[%s] logo ultrapassa a placa; reduza logo_mm" % rotulo)
        else:
            avisos.append("[%s] logo nao encontrada -> %s; gerado sem logo" % (rotulo, caminho))

    if cfg.get("espelhar_base", True):
        base = base[:, ::-1]                 # espelhada no mundo; preview_verso desespelha
    topo_final, base_final = topo & placa, base & placa
    if int((topo & ~placa).sum()):
        avisos.append("[%s] parte do nome foi cortada pela borda ou pelo furo" % rotulo)
    if int((base & ~placa).sum()):
        avisos.append("[%s] parte da logo foi cortada pela borda ou pelo furo" % rotulo)
    return placa, topo_final, base_final, outline, hole, avisos


def _info(cfg, item):
    return ["Peça: %s x %s x %s mm" % (cfg["largura"], cfg["altura"], cfg["espessura"]),
            "Furo: %s mm" % (cfg["furo_diam"] or "sem"),
            "Nome: %s" % (item.get("nome") or "(vazio)"),
            "Logo: %s" % (item.get("logo") or "(nenhuma)")]


def visualizar(parametros, item):
    item = dict(item or {})
    cfg = _cfg(parametros)
    res = float(cfg["resolucao_px_por_mm"])
    placa, topo, base, outline, hole, avisos = _desenhar(cfg, item, res)
    vista3d = {
        "tipo": "placa",
        "largura": float(cfg["largura"]), "altura": float(cfg["altura"]), "espessura": float(cfg["espessura"]),
        "contorno": np.round(outline, 4).tolist(),
        "furos": [np.round(hole, 4).tolist()] if hole is not None else [],
        "textura_topo": preview.textura_topo_data_url(placa, topo),
        "textura_base": preview.textura_base_data_url(placa, base),
    }
    nome = item.get("arquivo") or item.get("nome") or "placa"
    return {
        "frente": preview.preview_frente(placa, topo),
        "verso": preview.preview_verso(placa, base),
        "vista3d": vista3d,
        "info": _info(cfg, item),
        "avisos": avisos,
        "arquivo_sugerido": "placa_%s.3mf" % modelos.slug(nome, "placa"),
    }


def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):
    item = dict(item or {})
    cfg = _cfg(parametros)
    res = float(cfg["resolucao_px_por_mm"])
    placa, topo, base, outline, hole, avisos = _desenhar(cfg, item, res)
    os.makedirs(dir_saida, exist_ok=True)
    if not nome_arquivo:
        nome_arquivo = "placa_%s.3mf" % modelos.slug(item.get("arquivo") or item.get("nome") or "placa", "placa")
    if not nome_arquivo.lower().endswith(".3mf"):
        nome_arquivo += ".3mf"
    destino = os.path.join(dir_saida, nome_arquivo)
    nv, nt = tresmf.escrever_3mf(destino, placa, topo, base, res, float(cfg["espessura"]),
                                 outline, hole, caminho_template, nome_objeto="Placa")
    return {"arquivo": nome_arquivo, "caminho": destino, "verts": nv, "tris": nt,
            "tamanho_mb": round(os.path.getsize(destino) / 1e6, 2),
            "avisos": avisos, "info": _info(cfg, item)}
```

Para declarar acabamento vazado no esqueleto, acrescente ao manifesto os campos `select` e o parâmetro
global `vazado_profundidade_mm` no formato da seção 3/7 e, em `_desenhar`, siga a personalização de
"Acabamento vazado (rebaixo raso)" da seção 7: máscara `rebaixo` na face de baixo espelhada junto com a
base, sem pintar `"8"` e sem furar a placa, `tresmf.escrever_3mf(..., rebaixo_base=rebaixo & placa,
profundidade_rebaixo=profundidade)` e `rebaixo=` em `preview.preview_verso`/
`preview.textura_base_data_url`. Em malha, use `relevo._parte_vazada(..., profundidade_mm=...)` e
`trimesh.boolean.difference(..., engine="manifold")`. Não existe opção passante.

Para um modelo baseado em malha (STL/OBJ/3MF), troque `_desenhar`/`escrever_3mf` por: carregar a malha base,
aplicar as personalizações (boleanos/cores), ajustar para mm, centralizar em X/Y com base em z = 0 e
chamar `tresmf.escrever_3mf_generico(destino, V, T, paint, caminho_template, nome_objeto=...)`; no
`visualizar`, devolva `vista3d` com `"tipo": "malha"` e `frente`/`verso` como `None` (ou renders próprios).
Se a malha base veio de uma importação automática, `modelos/importado_<slug>/base.stl` já está normalizado
nesse formato e pode ser reaproveitado diretamente (veja a seção 6.3 para o preview/geração genéricos e a
seção 6.6 para o passo a passo de conversão em modelo personalizado).

---

## 10. Solução de problemas comuns (plugins e importação)

| Sintoma | Causa provável / solução |
|---|---|
| `ImportError: Falta instalar qrcode` ou `RuntimeError: Falta instalar svg.path` | Rode `python -m pip install -r requirements.txt` (ou `python -m pip install qrcode svg.path`). Logo SVG exige `svg.path`; sem ele o PNG continua funcionando. |
| `ImportError` de `trimesh`, `manifold3d`, `lxml`, `networkx` ou `fast-simplification` | O projeto lista essas dependências em `requirements.txt` (necessárias para importação de STL/3MF, simplificação do preview, leitura de 3MF e boleanos). Rode `python -m pip install -r requirements.txt`. Para plugins próprios, trate ausência com `ValueError`/`ImportError` amigável ("instale com python -m pip install ..."). `cadquery`/`OCP` continuam opcionais só para STEP. |
| `POST /api/importar` → `Formato não suportado`, `Arquivo muito grande (maximo de 60 MB).` ou `Arquivo vazio`/`inválido` | A importação aceita só `.stl` e `.3mf`; o cliente recusa acima de 50 MB, o servidor acima de 60 MB e o corpo JSON acima de 90 MB. Confira extensão, tamanho e se o `conteudo` é base64/data URL válido (não vazio). Erros de malha (sem faces/vértices, corrompida, NaN/infinito) também voltam HTTP 400 com `erro`. |
| Modelo importado fica na escala errada ou "não está fechado (watertight)" | Esperado: a importação trata as coordenadas como mm e **não** redimensiona (só avisa se > 300 mm, < 5 mm, volume zero, unidade 3MF diferente de mm ou malha aberta). Ajuste `escala` (%) na interface ou trate a malha no `gerador.py` (boleanos/reparo); confira a peça no fatiador. |
| Preview de modelo importado falha com `Malha muito grande para pré-visualizar` | A simplificação para ~8000 triângulos falhou (normalmente falta `fast-simplification`) e a malha tem mais de 20000 triângulos. Rode `python -m pip install -r requirements.txt` ou use uma malha menor. A geração não é afetada pela simplificação. |
| Modelo importado não mostra nome/logo/QR ou não muda de cor | No schema 6, marque `incluir_nome`, `incluir_logo` e/ou `incluir_qr` no item (todos começam desligados) e escolha a face de cada um em `superficie_nome`, `superficie_logo` e `superficie_qr` (ou pelo modo “Selecionar face” no visualizador 3D). O relevo saliente e os prismas de inlay saem em `"8"` (filamento 2); a base em `"4"` (filamento 1); com `acabamento_nome`/`acabamento_logo: "vazado"` o nome/logo vira um **rebaixo raso** (profundidade `vazado_profundidade_mm`, padrão 0,8 mm, sem pintura nem furo passante). Se o manifesto ainda estiver em schema antigo, reinicie o `app.py` para migrar (ou apague e reimporte). Item antigo com só `superficie` usa fallback; para ir além (rebaixo manual em outras faces, outra cor, furos), converta conforme a seção 6.6. |
| Aviso "Elemento '...' pode ficar fora da face selecionada (Face ...)" | O tamanho/posição X/Y projetou o elemento para fora da área real da face do seletor daquele elemento (`superficie_nome`/`superficie_logo`/`superficie_qr`). Reduza `nome_mm`/`logo_mm`/`qr_mm`, ajuste `*_x`/`*_y` (0 = centro), escolha outra face no seletor do grupo ou aumente `relevo_mm`. Em faces côncavas/irregulares, teste no fatiador. |
| `ValueError: Não foi possível unir o relevo à peça: ...` / "A união do relevo com a peça não gerou uma malha válida." / `Não foi possível rebaixar o vazado na peça: ...` / `Não foi possível rebaixar o relevo (inlay) na peça: ...` / "O rebaixo do relevo (inlay) não gerou uma malha válida." | A união (salientes) ou a diferença (vazados/inlays) booleana com `manifold3d` falhou — malha base aberta/auto-intersectada, relevo/inlay/cortador fora da superfície ou `manifold3d` ausente. Instale `manifold3d` (`requirements.txt`), teste a base sem personalização (se falhar, repare a malha), reposicione/reduza o elemento, escolha outra face no seletor do grupo ou use o modelo em outra escala. No preview 3D o corte vazado que falha é ignorado com `AVISO: rebaixo vazado ignorado no preview (...)`. |
| 3MF gerado saiu sem perfil de impressão ou sem configurações do fatiador | Esperado apenas no perfil interno `limpo` (não listado; 3MF só com geometria/`paint_color`/OPC básico, sem `Metadata/project_settings.config`, transform identidade). O padrão é `abs_normal` (ABS — Normal): escolha Material e Qualidade na interface, envie `"perfil": "pla_rapido"` (etc.) no corpo de `/gerar` ou use `python gerar_chaveiro.py --perfil pla_rapido`. Os combos disponíveis vêm de `GET /api/perfis`. O `.3mf` sai pronto para abrir no Creality Print 07.03.03.6461; não há G-code. |
| `Perfil de impressão inválido: ...` (HTTP 400) | O `id` no campo `perfil` (ou em `--perfil`) não existe no catálogo ou é um perfil antigo (`k2pro_abs_v1`, `k2pro_abs_v2`). Use um dos combos `material_qualidade` retornados por `GET /api/perfis` (ex.: `abs_normal`, `petg_rapido`, `pla_qualidade`) ou o interno `limpo`. Para material/qualidade novos, crie `perfis/materiais/<id>.json` ou `perfis/qualidades/<id>.json` (id válido igual ao nome do arquivo, `nome`, `descricao`, `ordem`, `ajustes` objeto; formato em `docs/ARQUITETURA.md`) e rode/recarregue o app; para regras, edite `perfis/regras.json`. Se um JSON de material/qualidade estiver inválido, ele é ignorado com AVISO no console (veja o log). |
| `Baixar todos (.zip)` falha ou ZIP vazio | `POST /api/zip` só inclui arquivos existentes em `saida/` cujos nomes sejam basename simples (sem `/`, `\`, `..` etc.); nomes inválidos dão HTTP 400 `Nome de arquivo invalido: ...`, e se nenhum existir dá `Nenhum arquivo encontrado na pasta de saida.`. Gere os `.3mf` primeiro (o botão usa os arquivos do resultado atual) e confira se não foram apagados/movidos. A resposta é `application/zip` com `arquivos.zip`; a interface salva como `chaveiros.zip`. |
| Campos de um grupo Nome/Logo/QR Code ficaram ocultos no formulário | Nos importados, os campos dependentes do grupo ficam ocultos enquanto o checkbox `incluir_nome`/`incluir_logo`/`incluir_qr` do grupo está desmarcado (o título e o checkbox continuam visíveis). Marque o checkbox para mostrar; os valores já preenchidos são preservados (`eControleInclusao`/`gruposCondicionais` em `web/js/modelo.js`; `atualizarCamposCondicionaisFormulario` em `web/js/componentes/itens.js`). O `chaveiro_qr` não tem esses checkboxes e o mecanismo vale para qualquer checkbox `incluir_*` do mesmo grupo. |
| Miniatura não aparece no cartão da galeria | O cartão e o cabeçalho usam primeiro a foto 3D gerada no navegador (`gerarMiniaturasFaltantes`/`agendarMiniaturaDoPreview` em `miniaturas.js`, cache `localStorage` `centroDeModelos.miniaturas3d`), depois o campo opcional `miniatura` do `modelo.json` (URL aceita por `urlSegura`, ex.: `/logos/foo.png`) e por fim o `icone`. Se o modelo tem itens e a foto ainda não foi gerada (ex.: WebGL indisponível ou cota do `localStorage` cheia), o fallback é `miniatura`/`icone`. Confira `miniatura` em `GET /api/modelos`; `listar_manifestos` não cria miniaturas de arquivo automaticamente. |
| `python gerar_chaveiro.py` gera 3MF sem perfil | O padrão do CLI é `abs_normal` (ABS — Normal); se saiu sem configurações, verifique se foi passado `--perfil limpo` (interno). Use `--perfil petg_rapido`/`pla_qualidade` etc. para outro combo. O script imprime `Perfil de impressao: <id> - <nome>` e lê os itens de `modelos/chaveiro_qr/dados.json` (se o arquivo não existir, o chaveiro usa `parametros_padrao`, mas não há itens para gerar; salve itens pela interface ou crie o JSON). |
| Geração de modelo importado personalizado demora alguns segundos | Esperado: união dos salientes e/ou diferença dos vazados/inlays booleana é feita na malha completa, sem simplificação, na resolução do relevo; inlays ainda concatenam os prismas e vazados fazem a diferença do cortador. Reduza `resolucao_relevo_px_por_mm` (4), a `escala`, o tamanho dos elementos ou a quantidade de elementos para acelerar. |
| `DELETE /api/modelos/chaveiro_qr` retorna 400 ou botão Excluir desabilitado | Comportamento esperado: `chaveiro_qr` é o modelo base e não pode ser excluído (`O modelo base Chaveiro QR não pode ser excluído.`). Qualquer modelo com `"protegido": true` no manifesto retorna 400 `Este modelo é protegido e não pode ser excluído.`; para remover outros modelos, use o botão **Excluir modelo** ou o DELETE; id inexistente retorna 404. |
| Manifesto importado foi sobrescrito/migrado ao iniciar o `app.py` | `schema_importado` estava ausente/abaixo de 6. Para schemas 0–3, `atualizar_modelos_importados()` recalcula `campos`/`parametros` no formato atual, garante `schema_modelo: 1`/`motor: "malha"`/`layout: "flexivel"` e reescreve `dados.json` (schema 3→4 preserva valores e cria `superficie_nome`/`logo`/`qr` herdando `superficie`; a chave antiga pode permanecer). Para schema 4, apenas o manifesto é ajustado (ganha `acabamento_nome`/`acabamento_logo`, `fonte` vira tipo `"fonte"` com padrão `""` e `nome_mm` vira "Tamanho do texto (mm)"; `dados.json` fica intacto) e o schema vira 5; em seguida 5→6 acrescenta `vazado_profundidade_mm` e atualiza os textos dos acabamentos para rebaixo raso (também só no manifesto, `dados.json` intacto) e o schema vira 6. Se o schema já era 6 mas faltavam as capacidades, só os três campos de capacidade foram gravados. Se o modelo é manual com `base.stl`, mantenha `"schema_importado": 6` (ou renomeie o asset) para ser ignorado; se é importado, mantenha `schema_importado: 6` e personalize só os valores/limites que a migração não preserva. |
| Profundidade do vazado limitada ou erro de espessura insuficiente | O vazado é um rebaixo raso (não atravessa) e a profundidade efetiva é `min(solicitada, espessura_local - 0,4)`: se limitada, aparece aviso com o valor efetivo; se `espessura_local - 0,4 < 0,2 mm`, a geração levanta `ValueError` claro ("Espessura insuficiente na face para rebaixo vazado..." nos importados; "[rótulo] espessura insuficiente para rebaixo vazado..." no chaveiro). Aumente a espessura/escala, reduza `vazado_profundidade_mm` ou use acabamento `"filamento"`. Não existe opção passante. |
| Modelo importado sem opções de face (só "Superfície automática") | Nenhum grupo de faces coplanares conexas atingiu `max(2 mm², 0,15% da área total)`; a peça é curva/muito facetada ou pequena. O relevo não será aplicado (aviso no preview) e `faces`/`ids_faces` ficam vazios/`-1`, sem seleção no 3D. Aumente a escala, use face plana maior ou converta para plugin manual (seção 6.6). |
| Barra "Clique em uma face..." não aparece ou o clique no 3D não aplica a face | A seleção só existe em vista `"malha"` com `faces` e `ids_faces` não vazios no visualizador 3D (o `chaveiro_qr`, vista `"placa"`, não tem barra). Confira se o manifesto tem os campos `superficie_*` e se o destino ativo (Nome/Logo/QR) é o desejado; ative "Selecionar face" e clique sem arrastar (<= 3 px e < 350 ms — arrastar gira o OrbitControls). Região sem face (`ids_faces = -1`) mostra "Nenhuma face detectada neste ponto." e não altera; o mesmo valor já salvo só mostra o toast. Se a cena/preview ainda está atualizando, aguarde o novo preview. |
| Elemento na face de baixo/base ficou rebaixado (inlay) em vez de saliente | Comportamento esperado: quando o prisma saliente teria `z_min < -0,005 mm` (ex.: `base (-Z)` em z=0), o elemento vira inlay rente — bolsão por diferença booleana com profundidade `max(relevo_mm, 0,40 mm)` e prismas do padrão preenchidos/pintados `"8"`. A impressão fica com z >= 0; o preview afasta o inlay 0,02 mm só para exibição e, girando o 3D até a base (ou no render `verso` do backend, não exibido na interface), o padrão aparece. Para um rebaixo manual em face não virada para baixo ou outra profundidade/cor, é preciso plugin manual (seção 6.6). |
| Nome/logo vazado ficou mais claro/rebaixado, mas não atravessou a peça | Comportamento esperado: `"vazado"` é um **rebaixo raso** (não é furo passante; não há opção passante). A profundidade vem de "Profundidade do vazado (mm)" (`vazado_profundidade_mm`, padrão 0,8 mm, mínimo 0,2, passo 0,1), limitada pela espessura para manter 0,4 mm de parede (aviso se limitada; erro claro se a espessura não permitir). No `chaveiro_qr` o rebaixo é na face de baixo (placa não é furada, QR no topo intacto; avisos indicam >60% da placa, fora da placa, ultrapassa/encosta borda/furo) e a textura 3D da base mostra cinza sutil (`COR_REBAIXO`); `info` mostra `(vazado 0,8 mm — rebaixo)`. Nos importados, `_parte_vazada` gera um cortador raso (0,5 mm fora + profundidade efetiva dentro), `boolean.difference` e preview com fallback seguro (aviso no console se falhar); `info` mostra `(vazado 0,8 mm)`; o QR Code continua sempre saliente/inlay. Para voltar ao preenchimento colorido use `"filamento"` (padrão). |
| Clique no 3D não seleciona a face / seleção acidental ao girar | O modo padrão é **girar**: clicar/soltar nunca altera a face. Ative o botão **“Selecionar face”** na barra do 3D (passa a “Selecionando face (Esc cancela)”, `aria-pressed=true`, cursor `crosshair` e dica contextual) e clique sem arrastar (>3 px), com duração <350 ms, sem segundo ponteiro/botão e sem mudança de ângulos/distância do OrbitControls numa face detectada. Ao aplicar, o modo volta sozinho para girar; clique fora de face/em `-1` mantém o modo ativo e mostra "Nenhuma face detectada neste ponto."; `Esc` cancela; o modo é resetado ao trocar de item, modelo, cena ou overlay. O `chaveiro_qr` (vista `"placa"`) não tem barra. |
| Campo `tipo: "fonte"` não lista fontes ou vira caixa de texto | A lista vem de `GET /api/fontes` (fontes `.ttf`/`.otf` em `fontes/`, diretórios do sistema e `CENTRO_MODELOS_FONTES_DIRS`). Se o endpoint falhar e o campo não tiver `opcoes`, o frontend usa um `<input type="text">` como fallback. Um valor salvo fora da lista aparece como `"Fonte atual (não instalada): ..."`; ao gerar, `resolver_fonte` rejeita caminhos externos e `carregar_fonte` usa a fonte padrão com aviso. Coloque fontes com licença em `fontes/` ou escolha uma `valor` retornada pela API. |
| `Template 3MF inválido...` ao gerar com perfil | O `3MF` base/gerado está corrompido/alterado ou não tem `3D/3dmodel.model` com blocos `<resources>`/`<build>` únicos e XML bem formado (ou `Metadata/project_settings.config` inválido no `base.3mf`). Verifique `perfis/k2pro/base.3mf`, `perfis/materiais/*.json`, `perfis/qualidades/*.json` e `perfis/regras.json` (erros de regras/config viram `Validacao` 400 com mensagem). Apague o cache `saida/.cache_perfis/` se suspeitar de arquivo corrompido; ele será regerado. O perfil interno `limpo` não usa template (`None`). |
| `Modelo é protegido` / não consigo excluir outro modelo | Além do `chaveiro_qr`, qualquer modelo com `"protegido": true` no `modelo.json` é bloqueado (HTTP 400). Remova a chave do manifesto se o modelo for seu e puder ser excluído. |
| `python -m pytest` ou `python -m ruff check .` falham / dependências de teste | Instale `python -m pip install -r requirements-dev.txt` (inclui runtime + pytest + ruff); o CI roda em Ubuntu/Windows com Python 3.12/3.13. Se alterou `perfis/`, veja `tests/test_perfis_impressao.py`; para vazado/rebaixo, `tests/test_chaveiro_vazado.py`, `tests/test_importado_vazado.py` e `tests/test_malha_rebaixo.py`. |
| Item antigo com `superficie` única aplica os três elementos na mesma face | Esperado no fallback: se `superficie_nome`/`superficie_logo`/`superficie_qr` estiverem ausentes ou vazios, `relevo._valor_superficie` usa `item["superficie"]` (ou `"0"`). Após a migração 3→4 as chaves novas já vêm preenchidas com a face antiga; para separar, escolha outra face nos seletores de cada grupo ou clique no 3D. |
| `vista3d` sem `faces`/`ids_faces` ou com `ids_faces` cheio de `-1` | `faces` só é preenchido quando `detectar_faces_planas` encontra ao menos uma face plana acima do limiar; `ids_faces` fica `-1` em triângulos fora dos clusters (faces curvas, degraus, detalhes). Em vista `"placa"` esses metadados não existem. Verifique se o preview é de um modelo importado no schema 6 com `base.stl` válido e se a malha tem superfícies planas suficientes. |
| 3MF com configuração de outro perfil/regra ou cache antigo | O template final fica em `saida/.cache_perfis/<sha1>.3mf` e a chave inclui perfil + contexto canônico + hash do conteúdo de `base.3mf`, material, qualidade e regras; mudanças nos JSONs invalidam automaticamente. Confirme o `perfil` enviado em `/gerar`/CLI e o contexto da peça (`servicos.regras_impressao.contexto_peca`: `tipo_peca`, `multicor`, dimensões/esbeltez, overhang, contato na mesa). Para limpar, apague a pasta `saida/.cache_perfis/` com o app parado. |
| Item do mesmo modelo saiu com configuração diferente do outro | Esperado: o template é gerado **por item** conforme o contexto da peça (ex.: um item multicor usa torre de purga e outro monocor/vazado não; o brim muda com altura/esbeltez/contato). Cada resultado traz seu `perfil` e o plugin recebe o caminho do template final daquele item. |
| Modelo importado some ou dá erro de estado | Confira se a pasta continua em `modelos/importado_<slug>/` (ou com sufixo `_2`, `_3`), se `id` no `modelo.json` é igual ao nome da pasta e se `estado` é `"modelos/<id>/dados.json"`. Apagar a pasta (ou usar **Excluir modelo**/DELETE) remove o modelo da galeria. |
| Modelo não aparece na galeria | Não há `modelos/<id>/modelo.json`; JSON inválido (veja o AVISO no console do `app.py`); `id` com caractere inválido ou diferente do esperado; falta `gerador.py` (aí aparece, mas falha ao abrir). Reinicie/recarregue após criar. |
| `Plugin sem gerador.py` / `Modelo nao encontrado` | Confira o nome da pasta versus `id` e se `obter_manifesto` recebeu o id exato. |
| `KeyError` em `visualizar` ou `gerar` | Parâmetro não enviado (ex.: `cfg["largura"]`). Use `_cfg` com padrões (`cfg.get("largura", 40)`) e valide; `visualizar({}, {})` deve funcionar. |
| Item sem campo obrigatório | A interface só marca visualmente; o plugin precisa validar e levantar `ValueError("[rótulo] preencha o campo 'x'.")`. O `/gerar` devolve isso em `erros[]`. |
| Logo não aparece | Caminho deve ser `logos/<arquivo>` (ou relativo/absoluto dentro de `logos/`) e resolvido com `nucleo.caminhos.caminho_logo(logo, raiz=RAIZ)`; caminhos fora de `logos/` são rejeitados com aviso. Veja os AVISOS. SVG com `clip-path`/`mask`/gradiente/`stroke`/`<text>`/`<symbol>` ou `<use>` não local/circular/profundo pode sair vazio ou preto; PNG opaco claro não gera máscara (use PNG transparente). |
| `[WinError 3]`/arquivo não encontrado ao abrir asset | Caminho relativo errado. `RAIZ` correto = três `dirname` a partir de `gerador.py`, ou use `nucleo.modelos.RAIZ`. |
| Orientação Y invertida no preview 3D ou na malha | Nas máscaras e em `contorno`/`furos`, `y` cresce **para baixo** (a partir do topo). `malha_extrusada` já converte para Y para cima; se você montar `V` manualmente, inverta: `y_malha = H/2 - y_mm` (ou equivalente centralizado). |
| Textura 3D com fundo preto/opaco em vez de transparente | Não use `Image.new("RGB")` nem converta para RGB; use `preview.mascara_rgba`/`textura_*_data_url`, que deixam alpha 0 fora de `placa`. Garanta `textura_topo`/`textura_base` exatamente com `(H, W)` da placa. |
| `verso` espelhado errado (render 2D do payload) | `base` deve ficar espelhada no mundo (`base[:, ::-1]`); `preview_verso` desespelha para o render de baixo (o backend continua devolvendo `verso`, embora a interface mostre só o 3D); `textura_base` recebe `base` já espelhada. Não espelhe duas vezes. |
| Estado não salvo | A API (`servicos.estado`/`servicos.geracao`) salva em `POST /api/modelos/<id>/estado` e antes de gerar, com escrita atômica e lock por modelo (`nucleo/estado.py`). Verifique se o campo `estado` é relativo e não escapa da pasta do modelo (caminhos absolutos/`..` são rejeitados) e se `carregar_estado`/`salvar_estado` do plugin (se existirem) gravam no caminho temporário recebido e no formato canônico. Erros de leitura aparecem em `erro` na resposta de `/api/modelos`. |
| Nomes duplicados / sobrescrita | Não é bug: `nomes_arquivos` gera `_2`, `_3`. Se quiser evitar, oriente o usuário a preencher o campo `arquivo`; o plugin nunca deve renomear por conta própria. |
| Malha com arestas abertas ou "Mascara da placa vazia" | Máscara sem pixels (dimensões/resolução zeradas ou contorno fora da área) ou buraco encostando na borda. Valide dimensões (`min/max`), garanta `max(1, px)` e use o validador do Passo 7. |
| 3MF não abre no fatiador | Verifique se o `paint`/malha são válidos e se gravou com `escrever_3mf_generico`/`escrever_3mf`. O modo limpo (`template=None`) gera um 3MF OPC mínimo válido do zero (build identidade); o modo com perfil exige um `base.3mf`/template final íntegro (confira `perfis/k2pro/base.3mf` e os JSONs; o template gerado é validado antes de usar). Em plugins manuais, não esqueça de repassar `caminho_template` (inclusive `None`). O `.3mf` com perfil é para abrir no Creality Print 07.03.03.6461; ele não contém G-code. |

---

## 11. Dependências

O projeto mantém a lista completa em `requirements.txt` (versões fixadas) e as ferramentas de
desenvolvimento em `requirements-dev.txt` (pytest e ruff, que inclui `-r requirements.txt`). Instale tudo com:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt   # para testes e lint
```

**Núcleo básico (obrigatórias para tudo):** `numpy`, `pillow` (também descobre o nome das fontes em
`nucleo/fontes.py`), `matplotlib` (usado via `matplotlib.path.Path` e no render isométrico dos modelos
importados), `qrcode` e `svg.path` (esta última só para logos SVG; `nucleo/imagem.py` a importa de forma
tolerante).

**Importação automática de STL/3MF e modelos 3D avançados (também em `requirements.txt`):**

- `trimesh` — carregar/manipular STL, OBJ, 3MF; análise (fechamento, volume, normais); usado por
  `nucleo/importar.py` (importação e detecção de faces na migração), `nucleo/importado.py` (carga da
  `base.stl` com cache LRU/escala, preview, classificação dos triângulos da base por plano/cobertura da
  face para `ids_faces`, união dos salientes, diferença dos vazados rasos/inlays e pintura),
  `nucleo/relevo.py` (faces planas e prismas de relevo/inlay/vazado raso) e
  `servicos/regras_impressao.py` (análise da `base.stl` para dimensões, overhang e contato na mesa).
- `fast-simplification` — simplificação quadrática da malha para o preview 3D (~8000 triângulos da base +
  orçamento de 10000 para o relevo); sem ela, malhas acima de 20000 triângulos não pré-visualizam (a
  geração continua usando a malha completa). O preview também tenta simplificar cada parte do relevo
  quando passa do orçamento.
- `lxml` e `networkx` — dependências do trimesh para ler 3MF (XML) e cenas/grafos de cena.
- `manifold3d` — boleanos robustos (união/diferença/intersecção) com o trimesh; **obrigatório na prática**
  para gerar modelos importados com personalização: união dos relevos salientes
  (`trimesh.boolean.union(..., engine="manifold")`), diferença dos cortadores vazados rasos (rebaixo) e
  dos inlays (`trimesh.boolean.difference(..., engine="manifold")`), inclusive no preview dos vazados.
  Disponível para plugins manuais (texto/logo em relevo, furos, rebaixos). O motor de perfis
  (`nucleo/perfis_impressao.py`, `nucleo/tresmf.py`) usa apenas biblioteca padrão (`zipfile`, `json`,
  `hashlib`, `tempfile`, `threading`, `xml`), sem dependências extras.
- `zipfile`/`json`/`argparse` — biblioteca padrão (usados em `POST /api/zip`, estado/manifestos e CLI
  `--perfil`; nenhuma dependência extra).

**Opcionais, apenas para formatos/funcionalidades específicas:**

- `cadquery` / `OCP` — ler STEP e gerar geometria paramétrica precisa.
- `openscad` — executável externo (não é pacote pip) para renderizar `.scad` via `subprocess`.

Os plugins personalizados devem degradar com mensagem amigável quando faltar algo
(`try: import trimesh except ImportError: raise ValueError("Este modelo precisa de trimesh: ...")`); a
importação automática já faz isso em `nucleo/importar.py` (erro amigável pedindo `trimesh`) e
`nucleo/importado.py` (`ValueError` orientando instalar `fast-simplification`).
