# Guia para agentes — adicionar modelos ao Centro de Modelos

Este documento explica, de ponta a ponta, como adicionar um novo modelo personalizável à galeria do
**Centro de Modelos** (`<pasta-do-projeto>\Gerador`). Vale para um agente LLM ou para uma
pessoa. O exemplo de referência completo é o plugin `modelos/chaveiro_qr/`.

Há dois caminhos para adicionar um modelo:

- **Automático (STL/3MF)** — pela interface (botão **Importar STL / 3MF**) ou por `POST /api/importar`.
  O núcleo cria sozinho `modelos/importado_<slug>/` com `base.stl` normalizado, manifesto, estado inicial
  e um `gerador.py` fino que delega para `nucleo/importado.py`. O modelo já entra na galeria com preview 3D
  interativo, escala percentual e personalização opcional de **nome, logo e QR Code**, cada elemento na
  sua própria face (escolhida em seletor ou pelo modo explícito **“Selecionar face”** no 3D), com **inlay
  rente automático** quando o relevo saliente ultrapassaria z < 0, além de **acabamento vazado** (agora
  um **rebaixo raso**, não mais furo passante) para nome/logo, com profundidade global
  `vazado_profundidade_mm` (padrão 0,8 mm), **fonte** escolhida via `/api/fontes` e rótulo "Tamanho do
  texto (mm)" (schema **6**, `nucleo/relevo.py`, `nucleo/importado.py`, `nucleo/importar.py`). Detalhes na
  **seção 6**.
- **Manual (plugin personalizado)** — criar `modelos/<id>/modelo.json` + `gerador.py` seguindo as seções
  2 a 5 e 7 a 9. Também é o caminho para recursos além da personalização automática (furos, rebaixos
  manuais, posições/lógicas próprias; seção 6.6), para formatos além de STL/3MF (OBJ, STEP, SCAD) e para
  lógica paramétrica própria.

> **Atualizações desta rodada (perfis automáticos K2 Pro, vazado = rebaixo raso, seleção de face explícita):**
> o código é separado em camadas `servidor/` (HTTP) → `servicos/` (casos de uso) → `nucleo/` (domínio) e o
> frontend em módulos ES em `web/js/` (`web/app.js` é só o entrypoint).
>
> - **Perfis de impressão automáticos (Creality K2 Pro):** a estrutura antiga de `perfis/<id>/perfil.json`
>   + `template*.3mf` foi removida (`k2pro_abs_v1`, `k2pro_abs_v2`, `limpo` físico, `template.3mf`,
>   `template_perfil_v1.3mf`, `template_qualidade_100.3mf`). A nova estrutura é
>   `perfis/k2pro/base.3mf`, `perfis/materiais/{abs,petg,pla}.json`, `perfis/qualidades/{rapido,normal,qualidade}.json`
>   e `perfis/regras.json`. O motor puro é `nucleo/perfis_impressao.py` (catálogo material × qualidade,
>   regras declarativas, cache de template), o contexto da peça é `servicos/regras_impressao.py`, o serviço
>   é `servicos/perfis.py` e o fluxo de geração é `servicos/geracao.py`. São 9 perfis `material_qualidade`
>   (padrão **`abs_normal`** = ABS — Normal; `PERFIL_PADRAO` em `nucleo/constantes.py`); o id interno
>   `limpo` continua aceito (template `None`, 3MF sem configurações) mas não é listado; perfis antigos
>   retornam HTTP 400. O template final é gerado por item conforme o contexto da peça e cacheado em
>   `saida/.cache_perfis/<sha1>.3mf` (`cfg.perfis_cache_dir`). O `3MF` sai centralizado em X/Y na mesa e
>   apoiado em Z=0 (transform no `<build>` do `3dmodel.model`). Não há fatiamento/G-code.
> - **Vazado = rebaixo raso (baixo relevo):** `acabamento_nome`/`acabamento_logo = "vazado"` não fura mais
>   a peça. Novo parâmetro global `vazado_profundidade_mm` ("Profundidade do vazado (mm)", padrão 0,8 mm,
>   mínimo 0,2, passo 0,1), limitado pela espessura para manter parede mínima de 0,4 mm. No `chaveiro_qr`
>   o rebaixo é um bolsão na face de baixo (`malha_extrusada(..., rebaixo_base=..., profundidade_rebaixo=...)`
>   com 3 níveis de Z, paredes internas e malha watertight; QR no topo intacto); nos importados
>   `relevo._parte_vazada(..., profundidade_mm=0.8)` gera um cortador raso (não atravessa), limitado pela
>   espessura local. Preview mostra o rebaixo em cinza sutil (`COR_REBAIXO`). **Não há opção passante.**
>   Schema de importados **6** (migração 5→6 e 4→5→6 só no manifesto, sem reescrever `dados.json`);
>   `nucleo/estado.py::carregar_estado` mescla defaults do manifesto em memória sem sobrescrever valores
>   salvos (para `vazado_profundidade_mm` aparecer 0,8 em `dados.json` antigo).
> - **Seleção de face no 3D:** modo explícito **“Selecionar face”** na barra do 3D (somente vista `"malha"`
>   com `faces`/`ids_faces`). O modo padrão é girar e clicar nunca altera a face; só no modo selecionar
>   conta um clique sem arrasto (>3 px), duração <350 ms, sem segundo ponteiro/botão e sem mudança de
>   ângulos/distância do OrbitControls; ao aplicar a face volta ao modo girar; clique sem face mantém o
>   modo ativo; `Esc` cancela; reset ao trocar aba/item/modelo/cena/overlay.
> - **Manifesto/estado:** `chaveiro_qr` e novos importados não têm mais `"template"` no manifesto (o campo
>   legado continua aceito por `caminho_template`); ganharam `"tipo_peca"` (`"chaveiro"`/`"importado"`).
>   Fontes `.ttf`/`.otf` continuam vindo de `fontes/` + sistema via `GET /api/fontes`. O estado
>   `modelos/*/dados.json` e as pastas `modelos/importado_*/` são dados locais ignorados pelo Git; o
>   `chaveiro_qr` funciona sem `dados.json` graças a `parametros_padrao`. Testes/lint:
>   `python -m pip install -r requirements-dev.txt`, `python -m pytest` (**114 passam, 1 skip**) e
>   `python -m ruff check .`.
>
> Regra de ouro: **não altere** `app.py`, `nucleo/`, `perfis/` (incluindo `perfis/k2pro/base.3mf` e os JSONs
> de material/qualidade/regras) nem arquivos de outros modelos sem necessidade. Para mudar comportamento de
> impressão, prefira editar `perfis/materiais/*.json`, `perfis/qualidades/*.json` ou `perfis/regras.json`
> (dados, sem tocar em código). Um modelo novo (manual ou importado) vive isolado em `modelos/<id>/`
> (manifesto + plugin + assets + estado).

---

## 1. Visão geral da arquitetura

| Caminho | Papel |
|---|---|
| `servidor/` | Camada HTTP: `http.py` (`Handler` fino + roteador por tabela, validação de `Host`/`Origin`/`Content-Type`, `ServidorCentro`, `criar_servidor`), `rotas/` por domínio (`modelos`, `perfis`, `logos`, `importacao`, `fontes`, `arquivos`; tabela em `rotas/__init__.py`), `respostas.py` (`Resposta`, JSON/arquivo/MIME) e `erros.py` (mapeamento de exceções → HTTP 400/403/404/409/415/500). |
| `servicos/` | Casos de uso: `config.py` (`Configuracao`/`cfg`: raiz, diretórios, `perfis_cache_dir` padrão `<saida_dir>/.cache_perfis`, limites `LIMITE_JSON=90 MB`, `LIMITE_IMPORTACAO=60 MB`, `LIMITE_LOGO=10 MB`), `catalogo.py` (listar/obter/excluir), `estado.py`, `perfis.py` (contrato de `/api/perfis`, template neutro e template final por contexto), `regras_impressao.py` (contexto determinístico da peça), `geracao.py` (API `/gerar` e CLI, template final por item), `importacao.py` (importar + migrar), `logos.py`, `arquivos.py` (estáticos, saída, ZIP) e `fontes.py`. |
| `nucleo/` | Biblioteca compartilhada sem HTTP: `constantes.py` (`PERFIL_LIMPO="limpo"`, `PERFIL_PADRAO="abs_normal"`), `erros.py`, `util.py`, `caminhos.py` (`safe_join`, `caminho_logo`, `slug`, `id_valido`), `cache.py` (LRU thread-safe), `validacao.py`/`contratos.py`, `manifestos.py`, `perfis.py` (fachada; `limpo` interno não listado), `perfis_impressao.py` (motor puro material × qualidade + regras declarativas + montagem de config + cache de template `.3mf`), `plugins.py` (registry com cache por mtime/tamanho + contrato), `estado.py` (escrita atômica + lock por modelo + merge de defaults do manifesto em `carregar_estado`), `fontes.py` (descoberta/resolução segura), `modelos.py` (fachada de compatibilidade da API antiga), `imagem.py` (máscaras, texto, QR, `carregar_fonte` segura), `preview.py` (`COR_REBAIXO`, `rebaixo=` opcional), `malha.py` (`malha_extrusada(..., rebaixo_base, profundidade_rebaixo)` com 3 níveis de Z), `tresmf.py` (3MF limpo ou com template, validação do template e posicionamento automático na mesa no `<build>`), `importar.py` (STL/3MF, schema **6** e migração versionada, `tipo_peca: "importado"`, sem `template` nos novos), `importado.py` (plugin compartilhado: preview/geração, escala, relevo/inlay/vazado raso, faces), `relevo.py` (faces planas, prismas saliente/inlay, cortador de rebaixo raso `_parte_vazada(profundidade_mm=0.8)`, fallback de face antiga e avisos). |
| `modelos/<id>/` | Um plugin por pasta: `modelo.json` (manifesto), `gerador.py` (código), **`dados.json` (estado canônico `{"parametros","itens"}`; dado local ignorado pelo Git)**, assets opcionais (`base.stl`, miniatura referenciada por `miniatura`, ...). Modelos importados automaticamente usam `modelos/importado_<slug>/` (também local, ignorado pelo Git). |
| `perfis/` | Dados de impressão automáticos da K2 Pro: `k2pro/base.3mf` (3MF base da máquina, somente leitura), `materiais/{abs,petg,pla}.json`, `qualidades/{rapido,normal,qualidade}.json` (cada um com `id`, `nome`, `ordem`, `descricao`, `ajustes`) e `regras.json` (regras declarativas `{versao, regras: [{id, descricao, quando, ajustes}]}`). O template final e o cache ficam fora de `perfis/`, em `saida/.cache_perfis/<sha1>.3mf`. |
| `fontes/` | Fontes `.ttf`/`.otf` versionadas do projeto (tratadas como binárias pelo `.gitattributes`), descobertas automaticamente por `GET /api/fontes`; `fontes/README.md` explica licenças. |
| `requirements.txt` / `requirements-dev.txt` / `pyproject.toml` | Dependências fixadas de runtime (`numpy`, `pillow`, `matplotlib`, `qrcode`, `svg.path`, `trimesh`, `manifold3d`, `fast-simplification`, `lxml`, `networkx`); dependências de desenvolvimento (`pytest`, `ruff`, que inclui `-r requirements.txt`); configuração de pytest/ruff. `zipfile`/`json` são da biblioteca padrão. |
| `app.py` | Entrada **fina** do servidor local (`python app.py`, padrão `http://127.0.0.1:8765`): lê `--host`/`--port`/`--no-browser`, cria `Configuracao(raiz=AQUI)`, chama `servicos.importacao.atualizar_modelos_importados(cfg)` (que delega para `nucleo.importar.atualizar_modelos_importados`) e sobe o servidor com `servidor.http.criar_servidor`. Não contém mais rotas nem handlers `_post_*`; a API vive em `servidor/rotas/` e os casos de uso em `servicos/`. |
| `web/` | Galeria/interface **modular**: `index.html` (importmap do Three.js local), `style.css`, `app.js` (só entrypoint) e `js/` com 19 módulos ES sem bundler (`main.js`, `api.js` — único cliente HTTP —, `estado.js`, `dom.js`, `util.js`, `config.js`, `modelo.js` e `componentes/` com `avisos`, `persistencia`, `logos`, `fontes`, `campos`, `itens`, `galeria`, `importacao`, `preview`, `visor3d`, `perfis`, `geracao`). Formulário dinâmico (campos + parâmetros, grupos, campos condicionais por qualquer checkbox `incluir_*`), seletor de fonte (`/api/fontes`), miniatura no cartão, botão Excluir, modo explícito “Selecionar face” no 3D, seletores Material/Qualidade (perfis automáticos), resultados com perfil e botão ZIP. |
| `modelos/chaveiro_qr/dados.json` | Estado **local** do `chaveiro_qr`: `{"parametros": {...}, "itens": [...]}` (ex.: 21 parâmetros salvos e 5 itens no estado atual do autor, com `logo_mm: 16`, `resolucao_px_por_mm: 10`; `vazado_profundidade_mm` ausente é mesclado como 0,8 em memória por `carregar_estado`). É ignorado pelo Git; o manifesto tem `parametros_padrao` completos (22 parâmetros) e **não** declara `estado` (usa o padrão `modelos/<id>/dados.json`) nem `template`. Sem `dados.json`, o chaveiro funciona com os padrões e lista de itens vazia. |
| `variantes_backup_v1.json` | Backup exato do antigo `variantes.json` no formato plano (21 parâmetros na raiz + lista `variantes` com 5 itens). Não é o estado ativo; serve de fallback de leitura se `dados.json` faltar (também ignorado pelo Git). |
| ~~`template.3mf`~~, ~~`template_perfil_v1.3mf`~~, ~~`template_qualidade_100.3mf`~~ | **Removidos nesta rodada**, junto com `perfis/k2pro_abs_v1/`, `perfis/k2pro_abs_v2/` e `perfis/limpo/`. O único 3MF versionado agora é `perfis/k2pro/base.3mf` (base da máquina, sem perfil de qualidade antigo). O template final é gerado em `saida/.cache_perfis/`. **Não recrie os antigos.** |
| `logos/` | Logos de exemplo e enviadas pela interface (`/api/logos`); plugins só aceitam logos dentro dessa pasta (`caminhos.caminho_logo`). |
| `saida/` | Arquivos `.3mf` gerados, origem dos arquivos compactados por `/api/zip` e cache de templates de perfil em `saida/.cache_perfis/<sha1>.3mf`; ignorada pelo Git (exceto `saida/.gitkeep`). |
| `tests/` / `docs/` / `.github/` | Testes pytest (**114 passam, 1 skip** no Windows); documentação técnica (`docs/ARQUITETURA.md`); CI em `.github/workflows/ci.yml` (ruff + pytest em Ubuntu/Windows, Python 3.12/3.13). |
| `gerar_chaveiro.py` | CLI do `chaveiro_qr`: delega para `servicos.geracao.resolver_perfil`/`gerar_do_estado`; aceita `--perfil` (padrão `abs_normal`, ex.: `pla_qualidade`; `limpo` ainda aceito internamente), imprime o perfil usado e gera um `.3mf` por item salvo em `modelos/chaveiro_qr/dados.json` com o template final ajustado ao contexto. |

Rotas principais (definidas em `servidor/rotas/` e agregadas em `ROTAS` por `servidor/rotas/__init__.py`; todas validam `Host`, POST/DELETE validam `Origin` quando presente, e todo POST exige `Content-Type: application/json` — senão HTTP 415; erros: 400 validação, 403 `Host`/`Origin`, 404 não encontrado, 409 conflito, 415 mídia, 500 internos):

- `GET /api/modelos` — lista os manifestos (sem chaves `_...`, com defaults de `schema_modelo`/`motor`/`layout` preenchidos em memória) com `estado` carregado; se o estado falhar, devolve `erro`. Inclui `miniatura` quando declarada no manifesto.
- `GET /api/perfis` — devolve `{"ok": true, "padrao": "abs_normal", "materiais": [{"id", "nome", "descricao"}], "qualidades": [{"id", "nome", "descricao"}], "perfis": [{"id", "nome", "descricao", "material", "qualidade"}]}` com os 9 combos `material_qualidade` lidos de `perfis/materiais/*.json` × `perfis/qualidades/*.json` (nomes “Material — Qualidade”; `limpo` **não** é listado). Implementado em `servicos.perfis.listar_perfis` → `nucleo.perfis_impressao.listar_catalogo_publico`.
- `GET /api/logos` — lista logos em `logos/` (extensões da allowlist `.svg`, `.png`, `.jpg`, `.jpeg`, `.webp`).
- `POST /api/logos` — corpo `{"nome": "marca.svg", "conteudo": "<base64 ou dataURL>"}`; valida extensão/limite de **10 MB decodificados**, grava atomicamente em `logos/` e retorna `{"ok", "nome", "caminho": "logos/<arquivo>", "url"}`.
- `GET /api/fontes` — devolve `{"ok": true, "padrao": "<valor>", "fontes": [{"valor", "rotulo"}, ...]}`; descobre `.ttf`/`.otf` em `fontes/` e nos diretórios do sistema (Windows/Linux/macOS; override `CENTRO_MODELOS_FONTES_DIRS` separado por `os.pathsep`). `valor` é caminho absoluto normalizado com `/`; `padrao` prefere fonte empacotada, depois Arial Bold/DejaVu/Liberation Bold, depois a primeira disponível.
- `POST /api/importar` — corpo `{"nome_arquivo": "peca.stl", "conteudo": "<base64 ou dataURL>", "nome": "opcional"}`; aceita `.stl` e `.3mf` até 60 MB (limite do cliente: 50 MB; corpo JSON máximo: 90 MB). Cria `modelos/importado_<slug>/` no **schema 6** via `nucleo.importar.importar_modelo` (chamado por `servicos.importacao.importar`) e retorna `{"ok": true, "id", "info", "avisos", "dimensoes": {"x", "y", "z"}, "faces", "vertices"}`; erros de validação → HTTP 400 com `{"ok": false, "erro"}`.
- `POST /api/modelos/<id>/estado` — corpo `{"parametros": {...}, "itens": [...]}`; salva no estado canônico (atômico + lock por modelo) e retorna `{"ok", "estado"}`.
- `POST /api/modelos/<id>/preview` — corpo `{"parametros": {...}, "item": {...}}`; chama `plugin.visualizar` e devolve `{"ok", "preview"}` (exceção do plugin → HTTP 400 com a mensagem; manifesto/plugin inválido ao carregar pode virar 500). Em importados (schema 6), `preview.vista3d` tipo `"malha"` inclui `faces` (metadados `indice`, `rotulo`, `normal`, `centro`, `area`) e `ids_faces` (um índice de face por triângulo, ou `-1`), usados pelo modo “Selecionar face” no 3D; `preview.verso` é o render visto por baixo (`azim=122`, `elev=-32`). Com acabamento vazado, o preview aplica a diferença booleana do cortador de rebaixo raso sobre a base simplificada (fallback seguro sem rebaixo se falhar).
- `POST /api/modelos/<id>/gerar` — corpo `{"parametros": {...}, "itens": [...], "indice": opcional, "perfil": opcional}`; `perfil` ausente/vazio → `"abs_normal"` (`PERFIL_PADRAO`); resolvido por `servicos.geracao.resolver_perfil` → `servicos.perfis`/`servicos.geracao` (`nucleo.perfis_impressao`; id antigo/inválido → HTTP 400 `{"ok": false, "erro": "Perfil de impressão inválido: ..."}`; `limpo` segue aceito internamente). Salva o estado, calcula nomes únicos e, **para cada item**, calcula o contexto da peça (`servicos.regras_impressao.contexto_peca`), gera/reutiliza o template final (`servicos.perfis.template_para_geracao`, cache em `cfg.perfis_cache_dir`) e chama `plugin.gerar(parametros, item, cfg.saida_dir, template, nome_arquivo=...)` (template = `None` no `limpo`, ou o `.3mf` final já com base+material+qualidade+regras); devolve `{"ok": len(erros) == 0, "perfil", "perfil_nome", "resultados": [...], "erros": [...]}` (HTTP 200 com `ok: false` se algum item falhar); cada resultado/erro também traz `"perfil"`.
- `POST /api/zip` — corpo `{"arquivos": ["chaveiro_Ana.3mf", ...]}`; valida os nomes como **basename** (rejeita path traversal, separadores `/`/`\`, `.`/`..`, caracteres inválidos ou lista vazia com HTTP 400; ignora nomes inexistentes/duplicados e, se nenhum válido restar, HTTP 400 `Nenhum arquivo encontrado na pasta de saida.`), grava o ZIP (`ZIP_DEFLATED`) em **arquivo temporário do sistema** (`tempfile.mkstemp`), responde em streaming com HTTP 200 `application/zip`, `Content-Disposition: attachment; filename="arquivos.zip"` e remove o temporário ao final (`limpar_arquivo`). A interface salva o blob como `chaveiros.zip`.
- `DELETE /api/modelos/<id>` — remove recursivamente `modelos/<id>/` (manifesto, estado, `base.stl`, `gerador.py`, assets) e devolve `{"ok": true, "id"}`. O modelo base `chaveiro_qr` é protegido: HTTP 400 com `{"ok": false, "erro": "O modelo base Chaveiro QR não pode ser excluído."}`. Qualquer modelo com `"protegido": true` no manifesto também é bloqueado: HTTP 400 `Este modelo é protegido e não pode ser excluído.`. Id inexistente → HTTP 404 (`Modelo não encontrado.`); caminho fora de `modelos/` → HTTP 400 (`Modelo inválido.`). Só a pasta do modelo é apagada (sob lock) e os caches de plugins e de malhas do caminho são invalidados — logos, `saida/` (o estado agora vive sempre dentro da pasta do modelo) e outros modelos não são tocados. Modelos importados podem ser excluídos normalmente.
- `GET /saida/<arquivo>` — download de arquivo gerado em `saida/` (com `Content-Disposition: attachment`); `GET /logos/<arquivo>` — serve a logo (SVG recebe `Content-Security-Policy: sandbox`). Ambos usam `safe_join` e rejeitam path traversal com 404.

Na inicialização, `app.py` executa `servicos.importacao.atualizar_modelos_importados(cfg)` (antes de subir o servidor), que chama `nucleo.importar.atualizar_modelos_importados(modelos_dir=cfg.modelos_dir)` e imprime os ids migrados, se houver (veja a seção 6.4). Na interface, o botão **Excluir modelo** (`#btn-excluir-modelo`) fica no cabeçalho do modelo selecionado, é desabilitado quando `modelo.protegido === true` ou `id === 'chaveiro_qr'` (`modeloProtegido` em `web/js/modelo.js`, com fallback de constante em `config.js`), pede confirmação, chama `DELETE /api/modelos/<id>`, limpa a seleção/preview e recarrega a galeria; em caso de erro, o modelo permanece e o toast mostra a mensagem.

**Perfis de impressão automáticos (`perfis/`, `nucleo/perfis_impressao.py`, `nucleo/perfis.py`, `servicos/perfis.py`, `servicos/regras_impressao.py`; fachada `nucleo/modelos.py`)** — o `.3mf` gerado sai por padrão **pronto para imprimir** com o perfil da Creality K2 Pro embutido; o perfil interno **`limpo`** (só geometria, `paint_color` e OPC mínimo, template `None`) continua aceito na API/CLI mas **não** aparece em `/api/perfis`. `PERFIL_PADRAO = "abs_normal"` (`nucleo/constantes.py`, exposto por `reg.PERFIL_PADRAO`; `nucleo.perfis_impressao.PERFIL_LIMPO = "limpo"`). Estrutura:
- `perfis/k2pro/base.3mf` — 3MF base da K2 Pro 0.4 mm (hardware/placa/código; **sem** perfil de qualidade antigo). Contém `Metadata/project_settings.config` (JSON) usado como base da montagem.
- `perfis/materiais/<id>.json` e `perfis/qualidades/<id>.json` — `{"id", "nome", "ordem", "descricao", "ajustes"}`; `id` válido e igual ao nome do arquivo, `nome` obrigatório, `ajustes` objeto com chaves de `project_settings.config` (valores finitos). Validação/descoberta em `nucleo.perfis_impressao._ler_definicoes`; arquivos inválidos/duplicados geram `AVISO` e são ignorados. Ordem: `ordem` numérica (nulos por último), depois nome/id. Materiais: `abs`, `petg`, `pla`; qualidades: `rapido`, `normal`, `qualidade`.
- `perfis/regras.json` — `{"versao", "descricao", "regras": [{"id", "descricao", "quando", "ajustes"}]}` (também aceita lista direta). Lido/validado por `ler_regras` (`Validacao` se JSON/estrutura inválida). Operadores suportados em `quando`: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, `entre` (`[min,max]`), `existe`; valores diretos/booleanos funcionam como igualdade; todas as chaves de `quando` são combinadas com **AND**; as últimas regras que casarem sobrescrevem as anteriores.
- **Catálogo/perfis**: `listar_catalogo_publico` devolve `materiais`, `qualidades` e `perfis` combinados (`id = "<material>_<qualidade>"`, `nome = "<Material> — <Qualidade>"`, `descricao = "<desc material> · <desc qualidade>"`, `material`, `qualidade`). `obter_definicao(id)` resolve `limpo` (interno) ou um combo; id inexistente/antigo (`k2pro_abs_v1`, `k2pro_abs_v2`, `nao_existe`) → `NaoEncontrado` (no `/gerar` vira `Validacao` → HTTP 400 `Perfil de impressão inválido: ...`). `nucleo.perfis.listar_perfis` devolve só a lista de perfis combinados; `obter_perfil` devolve o dict do perfil (ou o `PERFIL_LIMPO_INFO`); `caminho_perfil_template(id, perfis_dir=None, cache_dir=None, contexto=None)` devolve `None` para `limpo` e, para os demais, o caminho do template final cacheado via `gerar_template_cache`.
- **Montagem/cache** (`nucleo.perfis_impressao.gerar_template_cache`): ordem **base → material → qualidade → regras** (`montar_configuracao`/`aplicar_ajustes`); substitui `Metadata/project_settings.config` por JSON compacto UTF-8 **sem BOM** (`config_para_bytes`) preservando os demais blobs do `base.3mf`; assinatura sha1 = `perfil | hash(material.json) | hash(qualidade.json) | hash(base.3mf) | hash(regras.json) | contexto_canonico`; cache em `cfg.perfis_cache_dir` (padrão `<saida_dir>/.cache_perfis/<sha1>.3mf`); escrita atômica (`tempfile` no cache + `os.replace`) e lock de módulo; mudanças nos JSONs/base/regras invalidam automaticamente. `servicos.perfis.template_para_geracao(cfg, id, contexto)` é usado por item em `servicos.geracao._template_do_item`.
- **Contexto da peça** (`servicos.regras_impressao.contexto_peca(cfg, manifest, parametros, item)`): determinístico, sem IA nem fatiador. Campos: `tipo_peca` (`"chaveiro"`/`"importado"`/`"generico"`), `multicor`/`tem_relevo`/`tem_vazado`, `dimensoes`/`x`/`y`/`z`/`altura_mm`/`min_xy`/`esbeltez`, `overhang`/`overhang_ratio`/`overhang_area_mm2`, `contato_mesa_mm2`/`contato_mesa_ratio`. Chaveiro: dimensões de `largura`/`altura`/`espessura`; flags `incluir_*` default `True`; QR e nome/logo `filamento` são multicor; `vazado` não conta. Importado: dimensões de `base.stl` × `escala/100`; flags default `False`; QR sempre “8”; nome/logo “8” exceto `vazado`; overhang = triângulos com `normal.z < -0.5` e centroide acima de `max(2 mm, 2% da altura)` da base, significativo se área `>= 1 mm²` e `>= 1%` da área total (ignora face apoiada na mesa); contato na mesa = triângulos com `normal.z < -0.8` junto à base. Cache `CacheLRU(16)` registrado por `(caminho, mtime_ns, tamanho)`; falha/ausência de malha deixa o contexto neutro (regras não quebram). Regras atuais: chaveiro → `sparse_infill_density=100%`, sem suporte, brim auto; multicor → `enable_prime_tower=1`, `purge_in_prime_tower=1`; monocor (inclui vazado) → `enable_prime_tower=0`; importado com overhang → suporte `normal(auto)`, ângulo 35°, distâncias/padrões seguros; `overhang=false`/contexto vazio → suporte desligado; `z > 80`, ou `z > 30` e `esbeltez > 3`, ou `contato_mesa_ratio < 0,12` e `z > 10` → `brim_width=8`/`brim_type=auto_brim`.
- **Posicionamento automático na mesa** (`nucleo/tresmf.py::escrever_3mf_generico`): lê `printable_area` e `printable_height` de `Metadata/project_settings.config` do template (fallback `300x300x300` sem config/inválida), calcula o bbox de `V`, centraliza em X/Y e apoia em Z=0 (`tx = (bed_x - (max_x - min_x))/2 - min_x`, `ty` idem, `tz = -min_z`) e grava o transform `1 0 0 0 1 0 0 0 1 tx ty tz` no `<build><item>` de `3D/3dmodel.model`; `Metadata/model_settings.config` segue com matriz identidade; peça maior que a mesa é centralizada sem erro (avisos do plugin continuam). `limpo`/`None` mantém o build com transform identidade; kwargs `rebaixo_base`/`profundidade_rebaixo` são preservados.
- **Como adicionar material/qualidade/regras**: criar/editar os JSONs em `perfis/materiais/`, `perfis/qualidades/` ou `perfis/regras.json`. Não é preciso mudar código nem reiniciar o `app.py`; para um sinal novo de contexto, edite `servicos/regras_impressao.py::contexto_peca` e cubra em `tests/test_perfis_impressao.py`. Não há fatiamento/G-code: o `.3mf` sai com configurações prontas para abrir no Creality Print 07.03.03.6461.

**Perfil, ZIP, campos condicionais, fontes e miniatura na interface (`web/js/` e `web/index.html`)**:
- `web/js/componentes/perfis.js`: `carregarPerfis()` chama `GET /api/perfis`, normaliza com `normalizarCatalogoPerfis` (`modelo.js`: `normalizarOpcoesPerfil`, `normalizarMateriais`, `normalizarQualidades`, `derivarOpcoesDosPerfis`, `normalizarPerfis` preservando `material`/`qualidade`), guarda `state.materiais`/`state.qualidades`/`state.perfis`/`state.perfilPadrao` (padrão `abs_normal`); em falha de API cai no fallback local `limpo` (`PERFIL_LIMPO_FALLBACK`) com aviso em `#perfil-aviso`. `renderizarSeletorPerfis()` preenche os dois selects `#seletor-material` e `#seletor-qualidade` (dentro de `.perfil-campos`, grid 2 colunas; 1 coluna em telas estreitas), compõe `id = ${material}_${qualidade}` e, sem grade/legado, lista os perfis no primeiro select com o segundo desabilitado. Preferência: alteração explícita na sessão > valor salvo em `localStorage` (`centroDeModelos.perfilImpressao`) > `padrao` da API (`abs_normal`) > `limpo` > primeiro; preferência inválida usa perfil válido. `#perfil-descricao` mostra a descrição do combo (ou `descricao material · descricao qualidade`); `nomeDoPerfil(id, nomeInformado)` mostra “ABS — Normal”.
- `web/js/componentes/geracao.js`: ao gerar, o cliente salva o estado, envia `"perfil": perfilId` (payload inalterado) no corpo de `POST /api/modelos/<id>/gerar` e exibe nos resultados `Perfil: <nome>` (do campo `perfil_nome`/`perfil` da resposta; se algum resultado trouxer perfil diferente do cabeçalho, mostra também no cartão). O botão `#btn-baixar-zip` ("Baixar todos (.zip)") aparece se houver resultados com `arquivo`, envia `POST /api/zip {"arquivos":[...]}` com os nomes do resultado atual, mostra "Preparando ZIP…" enquanto baixa e salva o blob como `chaveiros.zip` (toast com a quantidade de arquivos). `GET /saida/...` continua servindo o download individual.
- `web/js/modelo.js` (`normalizarModelo`) e `web/js/componentes/galeria.js`: `miniatura` (string aparada) é lida e `urlSegura(modelo.miniatura, '')` valida a URL; se houver URL, cria `<img class="cartao-miniatura" loading="lazy">` dentro do ícone do cartão e, no evento `error`, remove a imagem e volta ao `icone`/emoji. Sem `miniatura`, mostra o ícone direto.
- Campos condicionais: **qualquer** checkbox com id começando por `incluir_` (`PREFIXO_CONTROLE_INCLUSAO` em `web/js/config.js`; `eControleInclusao` em `web/js/modelo.js`) e com `grupo` controla a visibilidade dos demais campos do mesmo grupo (`gruposCondicionais(modelo)` em `modelo.js`; `atualizarCamposCondicionaisFormulario` em `componentes/itens.js`). Ao mudar o checkbox, só a visibilidade muda na hora (o formulário não é recriado), `aoEditarItem` agenda salvamento/preview e os valores do item não são apagados. O `chaveiro_qr` não tem checkboxes `incluir_*` e não é afetado.
- Fontes: `web/js/componentes/fontes.js` chama `GET /api/fontes` no início (`carregarFontes`), guarda `state.fontes`/`state.fontePadrao` e trata valor vazio (seleciona o padrão sem gravar), valor fora da lista (opção provisória `"Fonte atual (não instalada): <valor>"`) e ausência de opções (fallback para input de texto). `componentes/campos.js` renderiza `tipo: "fonte"` como `<select>` e `main.js` chama `renderizarCamposFonteAtuais()` quando a lista chega.

---

## 2. Estrutura obrigatória de um modelo novo

```
modelos/
  <id>/
    modelo.json      # obrigatório: manifesto + esquema de campos/parâmetros
    gerador.py       # obrigatório: plugin com visualizar() e gerar()
    dados.json       # criado automaticamente pelo servidor (estado padrão)
    base.stl         # opcional: assets do modelo (malha base, miniatura, etc.)
```

> Modelos criados pelo fluxo automático (seção 6) já vêm com essa estrutura em
> `modelos/importado_<slug>/`, com `estado: "modelos/<id>/dados.json"` explícito no manifesto, `base.stl`
> normalizado, `schema_modelo: 1`, `motor: "malha"`, `layout: "flexivel"` e um `gerador.py` fino que
> chama `nucleo.importado.visualizar_importado` / `gerar_importado`.

### Como o registro funciona (`nucleo/manifestos.py`, `nucleo/plugins.py`, `nucleo/estado.py`; fachada `nucleo/modelos.py`)

- `nucleo.manifestos.listar_manifestos()` percorre `modelos/*/`, em ordem alfabética, e lê `modelos/<pasta>/modelo.json`.
  Se o JSON for inválido, imprime um AVISO e ignora a pasta. Se faltar `"id"`, usa o nome da pasta.
  Preenche **em memória** (sem gravar os arquivos) os defaults de capacidade quando faltam:
  `schema_modelo = 1`; `motor = "malha"` se existir `base.stl` na pasta, senão `"placa"`; e
  `layout = "flexivel"` se `motor == "malha"`, senão `"fixo"`. O manifesto é validado por
  `nucleo.validacao.validar_manifesto` (tipos de campo em `TIPOS_CAMPO`, ids, `select` com `opcoes` etc.);
  manifestos inválidos são ignorados com AVISO.
- O `id` em `modelo.json` deve ser igual ao nome da pasta e casar com `[A-Za-z0-9_-]+`
  (sem acentos, espaços ou pontos). `obter_manifesto(id)` valida isso.
- `nucleo.plugins.carregar_plugin()` importa `modelos/<id>/gerador.py` com um nome de módulo próprio,
  garante a raiz do `Gerador` no `sys.path` e mantém um **registry com cache** por
  `(caminho absoluto, mtime_ns, tamanho)`: o módulo só é reexecutado quando o arquivo muda. O contrato
  `visualizar`/`gerar` é validado (funções existentes e chamáveis; senão `PluginInvalido`).
  `invalidar_cache_plugins(prefixo)` é chamado na exclusão do modelo. Ainda assim, evite estado global
  mutável no módulo do plugin (o módulo pode ser compartilhado entre requisições enquanto não muda).
- `estado`: campo opcional do manifesto, sempre resolvido **dentro da pasta do modelo** por
  `nucleo.estado.caminho_estado`: ausente/vazio → `<pasta>/dados.json`; `"modelos/<id>/dados.json"` (legado)
  é mapeado para `<pasta>/dados.json`; caminhos absolutos, com drive ou com `..` são rejeitados
  (`Validacao`); outros relativos usam `safe_join(pasta, rel)`. O estado é sempre gravado no **formato
  canônico** `{"parametros": {...}, "itens": [...]}` com **escrita atômica** (temporário no mesmo
  diretório + `os.replace`) e **lock (`RLock`) por pasta de modelo**. Sem arquivo salvo, o núcleo devolve
  `{"parametros": dict(manifest.get("parametros_padrao") or {}), "itens": []}` — por isso o
  `chaveiro_qr` tem `parametros_padrao` e funciona em um clone novo sem `dados.json`.
- **Defaults em estados antigos**: `carregar_estado(manifest)` sempre mescla os defaults do manifesto
  (`parametros_padrao` e, em `parametros[]`, `default`/`padrao`) com o estado carregado via
  `_defaults_manifesto`/`_com_defaults_manifesto`, **sem sobrescrever** valores já salvos e sem reescrever o
  arquivo. É o que faz `vazado_profundidade_mm` (padrão 0,8) aparecer em `dados.json` antigo do chaveiro e
  dos importados.
- **Estado legado**: `carregar_estado(manifest)` aceita o objeto canônico ou o formato plano antigo
  (`{...parâmetros, "variantes": [...]}` → `parametros` = demais chaves, `itens` = `variantes`). Se o
  `dados.json` canônico não existir, procura candidatos legados apenas para os modelos listados em
  `LEGADO_POR_MODELO` (`chaveiro_qr` → `variantes_backup_v1.json` e `variantes.json` na raiz), normaliza,
  **grava no caminho canônico** e retorna; falha em legado inválido vira AVISO e tenta o próximo.
  `salvar_estado` sempre grava `{"parametros", "itens"}` (via hooks do plugin se existirem, senão JSON
  direto). O `chaveiro_qr` foi migrado de `variantes.json` para `modelos/chaveiro_qr/dados.json`
  (ex.: 5 itens e 21 parâmetros preservados no estado local: `logo_mm: 16`, `resolucao_px_por_mm: 10`
  etc.; `vazado_profundidade_mm` é acrescentado como default 0,8 em memória por `carregar_estado` até o
  próximo salvamento); o antigo `variantes.json` virou o backup exato `variantes_backup_v1.json`. Tanto
  `dados.json` quanto `variantes_backup_v1.json` são dados locais ignorados pelo Git.
- `template`: campo **legado/opcional**; o `chaveiro_qr` e os novos importados **não** o declaram mais
  (manifestos importados antigos podem conservá-lo; a migração não o remove). `nucleo.manifestos.caminho_template(manifest)`
  (também exposto por `nucleo.modelos`) ainda resolve o caminho relativo à raiz para chamadas diretas/testes.
  **Na interface/API/CLI**, o template de geração vem sempre do **perfil escolhido** (seção 1): para cada
  item, `servicos.geracao` calcula o contexto da peça e gera/reutiliza o template final cacheado em
  `cfg.perfis_cache_dir` (`saida/.cache_perfis/`); o perfil interno `limpo` passa `None` (3MF limpo). O
  plugin precisa aceitar `caminho_template=None` e não deve montar/ler template por conta própria.
- `tipo_peca` (opcional, string): `"chaveiro"` ou `"importado"`. O `chaveiro_qr` declara
  `"tipo_peca": "chaveiro"` e os importados novos `"tipo_peca": "importado"`; se ausente,
  `servicos.regras_impressao.classificar_tipo_peca` infere por id/motor (`chaveiro_qr`/`motor: "placa"` →
  `"chaveiro"`; `motor: "malha"` → `"importado"`; senão `"generico"`). Usado pelas regras declarativas.
- `prefixo_arquivo`: prefixo dos arquivos gerados (padrão: o `id`; último recurso `"modelo"`).
- Nomes de arquivo: `nomes_arquivos()` monta `<prefixo>_<slug(item.arquivo ou item.nome ou nome do modelo)>.3mf`.
  O `slug()` remove acentos, troca o que não for `[A-Za-z0-9_-]` por `_` e usa um padrão se ficar vazio.
  Nomes repetidos (sem diferenciar maiúsculas) recebem `_2`, `_3`, ...: `chaveiro_Ricardo_Maroquio_2.3mf`.
- O mesmo módulo de plugin fica em cache enquanto o arquivo não muda; não guarde estado global mutável
  no módulo do plugin.

---

## 3. Esquema do `modelo.json`

Campos de topo:

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | string | Identificador único (`[A-Za-z0-9_-]+`), igual ao nome da pasta. |
| `nome` | string | Nome exibido na galeria. |
| `descricao` | string | Texto curto exibido no cartão do modelo. |
| `icone` | string | Emoji ou texto curto do ícone (usado como fallback quando não há miniatura). |
| `miniatura` | string (opcional) | URL da imagem usada como miniatura no cartão da galeria (ex.: `"/logos/foo.png"` ou `https://...`); o frontend aceita caminhos iniciados por `/` (exceto `//`) ou `http(s)://` via `urlSegura`, mostra `<img class="cartao-miniatura">` com `loading="lazy"` e volta ao `icone` se estiver vazia, inválida ou não carregar. |
| `schema_modelo` | inteiro (opcional) | Versão do formato do modelo (atual **1**). `listar_manifestos()` assume `1` quando ausente (sem gravar o arquivo); os manifestos atuais (`chaveiro_qr` e importados) declaram explicitamente. |
| `motor` | string (opcional) | Motor de geração: `"placa"` (extrusão em camadas, preview `vista3d` tipo `"placa"`, ex.: `chaveiro_qr`) ou `"malha"` (malha arbitrária/importados). Se ausente, `listar_manifestos()` usa `"malha"` quando existe `base.stl` na pasta e `"placa"` caso contrário. |
| `layout` | string (opcional) | Organização dos campos: `"fixo"` (ex.: `chaveiro_qr`, sem checkboxes condicionais) ou `"flexivel"` (importados, com `incluir_nome`/`incluir_logo`/`incluir_qr` e seletores de face). Se ausente, `"flexivel"` para `motor == "malha"` e `"fixo"` para `"placa"`. |
| `estado` | string (opcional) | Caminho do JSON de estado; padrão `modelos/<id>/dados.json` (relativo à raiz quando informado). O conteúdo é sempre canônico `{"parametros", "itens"}`. |
| `template` | string (opcional/legado) | 3MF base no manifesto, usado apenas por `caminho_template(manifest)` em chamadas diretas. **Não** é mais declarado pelo `chaveiro_qr` nem pelos novos importados; a geração via interface/API/CLI usa o template final do **perfil** escolhido (montado por item com as regras da peça; `None` para o perfil interno `limpo`). |
| `tipo_peca` | string (opcional) | `"chaveiro"` ou `"importado"`; orienta `servicos.regras_impressao.classificar_tipo_peca` e as regras declarativas. O `chaveiro_qr` e os novos importados declaram explicitamente. |
| `prefixo_arquivo` | string (opcional) | Prefixo dos `.3mf` gerados. |
| `protegido` | booleano (opcional) | `true` impede a exclusão do modelo pela interface/API (`DELETE /api/modelos/<id>` → HTTP 400 "Este modelo é protegido e não pode ser excluído."). O `chaveiro_qr` declara `true` e também é protegido pelo id base. |
| `parametros_padrao` | objeto (opcional) | Valores iniciais dos parâmetros quando ainda não há estado salvo (`chaveiro_qr` declara os 22 parâmetros completos, incluindo `vazado_profundidade_mm: 0.8`, permitindo funcionar sem `dados.json`). Defaults ausentes em estados antigos são mesclados em memória por `carregar_estado`. |
| `schema_importado` | inteiro (opcional) | Versão do formato dos modelos importados (atual **6**). Presente em `importado_*`; `atualizar_modelos_importados()` aplica passos versionados (`_PASSOS_MIGRACAO`): schemas 0–3 recalculam `campos`/`parametros` e migram `dados.json` (herdando `superficie`), schema 4→5 e schema 5→6 só ajustam o manifesto (4→5 acrescenta `acabamento_nome`/`acabamento_logo`, atualiza `nome_mm` e transforma `fonte` em tipo `"fonte"` com padrão `""`; 5→6 acrescenta `vazado_profundidade_mm` e atualiza os textos dos acabamentos para rebaixo raso), **sem reescrever `dados.json`**, e garantem `schema_modelo: 1`, `motor: "malha"` e `layout: "flexivel"`. Plugins manuais que usam `base.stl` devem declarar `"schema_importado": 6` para a migração ignorá-los (seção 6.4). |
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
| `grupo` | (opcional) nome da seção do formulário. O frontend (`anexarCamposAgrupados` em `web/js/componentes/campos.js`) percorre os campos em ordem e insere um subtítulo `<h4 class="grupo-campos">` sempre que `grupo` muda de valor; campos sem `grupo` (ou com o mesmo grupo do anterior) ficam sem novo subtítulo. |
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

Exemplo do manifesto do `chaveiro_qr` (resumido; o real está em `modelos/chaveiro_qr/modelo.json`,
tem 6 campos — 4 no grupo `Peça` e 2 no grupo `Acabamento` — e 22 parâmetros, incluindo `fonte` tipo
`"fonte"`, `vazado_profundidade_mm` e `parametros_padrao` completos; `protegido: true`, `tipo_peca:
"chaveiro"` e **sem** `"template"`):

```json
{
  "id": "chaveiro_qr",
  "nome": "Chaveiro QR",
  "descricao": "Chaveiro com QR Code na frente e logo + nome na face de baixo. Corpo quadrado de 40 x 40 mm com aba chanfrada e furo.",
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
`"template"`; como tem `parametros_padrao`, funciona em um clone novo sem `dados.json`, e o estado antigo
recebe `vazado_profundidade_mm = 0.8` em memória pelo merge de defaults de `carregar_estado`. O
`dados.json` local (5 itens e parâmetros salvos, incluindo `logo_mm: 16` e `resolucao_px_por_mm: 10`) é
ignorado pelo Git, assim como o backup `variantes_backup_v1.json` do antigo `variantes.json`.
`modelos/*/dados.json` e `modelos/importado_*` não devem ser versionados.

**Compatibilidade do `chaveiro_qr` no `gerador.py`**: `carregar_estado` aceita o formato canônico e o
formato plano antigo, e `salvar_estado` grava sempre o canônico; `_normalizar_item` aceita o alias
`texto_nome` quando `nome` está vazio/ausente (além de `qr` e `logo`, convertidos para string), as flags
opcionais `incluir_nome`, `incluir_logo`, `incluir_qr` (quando **ausentes** valem `True`; quando `False`,
o elemento correspondente é pulado; strings `"1"/"true"/"sim"/"s"/"yes"/"on"` valem `True`) e
`acabamento_nome`/`acabamento_logo` (`"vazado"`/`"vazada"` sem diferenciar caixa/acentos → `"vazado"`
rebaixo raso; qualquer outro valor → `"filamento"`). O `chaveiro_qr` aceita `caminho_template=None` e gera
3MF limpo nesse caso (com perfil, recebe o template final gerado pelo motor de perfis); `fonte`
vazia/`auto` usa a fonte automática via `GET /api/fontes`/`nucleo.fontes`.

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
  zero; quando não for `None`, é o caminho absoluto do **template final** `.3mf` do perfil escolhido, já
  ajustado ao contexto daquele item e cacheado em `saida/.cache_perfis/` (seção 1). A camada de serviço
  (`servicos.geracao._template_do_item` → `servicos.regras_impressao.contexto_peca` →
  `servicos.perfis.template_para_geracao` → `nucleo.perfis_impressao.gerar_template_cache`) ignora o campo
  `template` do manifesto para escolher/montar o template. O plugin não deve ler `template.3mf` nem montar
  template por conta própria.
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

- Erros esperados (campo obrigatório vazio, medida inválida, arquivo base ausente) devem virar
  `ValueError("mensagem amigável em português")`. `servicos.geracao.previsualizar` converte exceções do
  plugin em `Validacao` (HTTP 400) com a mensagem; `servicos.geracao.gerar_modelos` captura falhas por
  item em `erros[]` (HTTP 200 com `ok: false`); manifesto/plugin inválido ao carregar pode virar 500.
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

O formato canônico é sempre `{"parametros": {...}, "itens": [...]}` em `modelos/<id>/dados.json`
(ou no caminho relativo de `estado`, sempre resolvido dentro da pasta do modelo). O `chaveiro_qr`
implementa esses hooks para aceitar o formato plano legado (parâmetros na raiz + chave `variantes`, como
em `variantes_backup_v1.json`) na leitura e **sempre gravar o canônico**. Se o seu modelo não precisa de
compatibilidade, **não implemente**: o núcleo grava/lê o canônico sozinho (escrita atômica + lock por
modelo; `escrever_json_atomico`/`escrita_atomica` em `nucleo/estado.py`) e ainda converte automaticamente
um estado legado (formato plano com `variantes`) quando o `dados.json` canônico falta para os modelos em
`LEGADO_POR_MODELO` (hoje só `chaveiro_qr`), salvando-o no caminho canônico (seção 2). Hooks
`carregar_estado` são chamados quando o arquivo existe; `salvar_estado` recebe o estado já normalizado
`{"parametros", "itens"}` e deve gravar no caminho temporário recebido (o núcleo troca por `os.replace`).

### Retorno de `visualizar`

| Chave | Obrigatória? | Conteúdo |
|---|---|---|
| `frente` | opcional | data URL PNG da face de cima (ou `None`). |
| `verso` | opcional | data URL PNG da face de baixo (ou `None`). |
| `vista3d` | **obrigatória** para modelos 3D | Um dos dois formatos abaixo. |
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
  visualizador converte para a cena 3D. `contorno`/`furos` só servem para desenhar a silhueta precisa;
  a geometria real vem das máscaras.
- As texturas têm exatamente o tamanho da placa em pixels (`W = round(largura*res)`,
  `H = round(altura*res)`) e **transparência fora da silhueta** (inclusive dentro dos furos).
- `texto_topo`: tinta = 2º filamento visto de cima. `textura_base`: passe a máscara `base` **como está no
  mundo** (espelhada em X no caso do chaveiro) — o helper não desespelha; quem desespelha é
  `preview.preview_verso` (faz `base[:, ::-1]`), para o verso aparecer legível ao virar a peça.

#### Formato (b): `vista3d` do tipo `"malha"` (geometria arbitrária)

```python
vista3d = {
  "tipo": "malha",
  "vertices": [[x, y, z], ...],           # mm, mesma malha do 3MF
  "triangulos": [[a, b, c], ...],         # índices em vertices
  "cores": ["#rrggbb", ...],              # uma cor por triângulo (mesma ordem)
  # opcionais (usados pela seleção de face por clique no 3D nos importados):
  "faces": [{"indice": 0, "rotulo": "Face 1 — topo (+Z) · ...", "normal": [0, 0, 1],
             "centro": [x, y, z], "area": 123.4}, ...],
  "ids_faces": [0, -1, 0, ...],           # mesmo tamanho de triangulos; face ou -1
}
```

Use-o para modelos não extrudados (STL/OBJ/3MF importados, peças paramétricas, boleanos). Derive as cores
do `paint` (`"4"` → cor do filamento 1, `"8"` → cor do filamento 2) ou de atributos da malha. Converta
arrays NumPy para listas Python antes de retornar. A barra de seleção de face e o destaque no 3D só
aparecem se `faces` e `ids_faces` existirem e não forem vazios (e houver campos `superficie_*`); sem eles,
o modelo funciona normalmente sem clique em face.

### Helpers do núcleo

- **Caminhos/segurança** (`nucleo.caminhos`): `safe_join(base, rel)` resolve um caminho relativo dentro de
  `base` rejeitando traversal/percent-encoding/absolutos/barras invertidas; `caminho_logo(rel, logos_dir=...,
  raiz=...)` aceita `logos/<arquivo>`, `<arquivo>` ou absoluto dentro de `logos/` e retorna `""` se for
  proibido; `id_valido`, `slug`, `esta_dentro`, `caminho_relativo`.
- **Fontes** (`nucleo.fontes`): `listar_fontes(cfg)` → `[{"valor", "rotulo"}]`; `listar_com_padrao(cfg)` →
  `(lista, padrao)`; `fonte_padrao(cfg)`; `resolver_fonte(valor, cfg)` → caminho seguro ou `None` (aceita
  `""`/`None`/`"auto"`); cache thread-safe por diretórios + assinatura dos arquivos; diretórios extras por
  `cfg.fontes_dirs_override`/`fontes_dirs_sistema` ou `CENTRO_MODELOS_FONTES_DIRS` (separado por
  `os.pathsep`). `nucleo.imagem.carregar_fonte(cfg, tamanho, avisos=None)` já aplica a resolução segura e
  cai para a fonte padrão com aviso.
- **Utilidades** (`nucleo.util`): `fmt(x, nd=2)` (vírgula decimal), `coerce_bool`/`para_bool`,
  `json_limpo`, `garantir_extensao`.
- **Estado/cache** (`nucleo.estado`, `nucleo.cache`, `nucleo.plugins`): `escrever_json_atomico(caminho, dados)`,
  `escrita_atomica(caminho, escritor)`, `obter_lock`, `CacheLRU`/`registrar_cache`/`invalidar_caminho`,
  `invalidar_cache_plugins(prefixo)`.
- `nucleo.preview.mascara_rgba(placa, tinta=None, cor_placa=..., cor_tinta=..., rebaixo=None, cor_rebaixo=COR_REBAIXO)` → `PIL.Image` RGBA; `COR_REBAIXO = (212, 212, 208)` pinta o miolo de rebaixos rasos em cinza sutil (`placa & rebaixo`), abaixo da tinta se houver sobreposição. `rebaixo` é opcional; sem ele o resultado é idêntico ao anterior.
- `preview.imagem_data_url(img, max_lado=None, nitido=False)` → `"data:image/png;base64,..."`.
- `preview.preview_frente(placa, topo, max_lado=640)` → data URL da face de cima.
- `preview.preview_verso(placa, base, max_lado=640, rebaixo=None)` → data URL da face de baixo legível (desespelha X; espelha `rebaixo` junto).
- `preview.textura_topo_data_url(placa, topo)` / `preview.textura_base_data_url(placa, base, rebaixo=None)` → texturas RGBA em resolução cheia para o visualizador 3D.
- `nucleo.malha.malha_extrusada(placa, topo, base, res, espessura, outline, hole, rebaixo_base=None, profundidade_rebaixo=0.0)`
  → `(V, T, paint)`. Gera uma placa extrudada a partir das máscaras booleanas: malha **em mm, centralizada
  em X/Y, z de 0 a `espessura`**, com o eixo Y já invertido (y da máscara para baixo → y da malha para
  cima), faces de topo/base e paredes laterais fechadas. `topo`/`base` verdadeiros pintam `"8"` (2º
  filamento); falso pinta `"4"` (1º). `outline`/`hole` (polígonos em mm, y do topo) são usados para
  projetar os vértices da borda no contorno real (cantos lisos). Levanta `ValueError` se a máscara estiver
  vazia. Com `rebaixo_base` (máscara booleana H,W) e `profundidade_rebaixo > 0`, as células marcadas
  (presentes em `placa`) têm a face inferior elevada para `z = profundidade_rebaixo` (3 níveis de Z: 0,
  profundidade e espessura), paredes internas do bolsão fechadas e malha watertight; válida dimensões da
  máscara e `profundidade_rebaixo < espessura` (`ValueError`). Sem rebaixo, a malha é idêntica à extrusão
  anterior.
- `nucleo.tresmf.escrever_3mf(destino, placa, topo, base, res, espessura, outline, hole, template=None, nome_objeto="Modelo", rebaixo_base=None, profundidade_rebaixo=0.0)`
  → atalho que chama `malha_extrusada` + `escrever_3mf_generico`; retorna `(n_verts, n_tris)`.
- `nucleo.tresmf.escrever_3mf_generico(destino, V, T, paint, template=None, nome_objeto="Modelo")` → grava
  qualquer malha `(V, T)` em mm com `paint` por triângulo (`"4"` = filamento 1, `"8"` = filamento 2;
  outros valores podem não ser reconhecidos pelo fatiador). O cabeçalho/atributo `paint_color` é escrito
  nos triângulos. Dois modos:
  - **`template` falsy (`None`/`""`/`False`) → 3MF limpo**: gera o pacote OPC/3MF mínimo do zero com
    apenas `[Content_Types].xml`, `_rels/.rels` e `3D/3dmodel.model` (um objeto id `1` com a malha,
    `unit="millimeter"`, `paint_color` por triângulo e `<build>` com `item objectid="1"
    transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"`). **Não** inclui `Metadata/project_settings.config`,
    G-code nem miniaturas — é o formato do perfil interno `limpo`;
  - **`template` caminho válido → com perfil embutido**: lê todos os arquivos do template, substitui a
    malha em `3D/Objects/object_3.model` (objeto id `1`, agora com `<build/>` vazio para não gerar aviso
    no trimesh ao abrir/validar), religa `3D/3dmodel.model` com um objeto id `3`/componente apontando para
    `/3D/Objects/object_3.model` com transform identidade e grava o build com o item `objectid="3"` e o
    **transform de posicionamento automático na mesa** (`_transform_build`: lê `printable_area`/
    `printable_height` de `Metadata/project_settings.config` do template, fallback `300x300x300`; centraliza
    em X/Y e apoia a base em Z=0 com `"1 0 0 0 1 0 0 0 1 tx ty tz"`, arredondado por `_num_3mf`; peça
    maior que a mesa é centralizada sem erro). Reescreve `Metadata/model_settings.config` com o nome do
    objeto/parte e **matriz identidade**. O perfil (`project_settings.config`, demais blobs) vem do
    template. Se o template for informado e não existir, levanta `ValueError("Template 3MF não encontrado: ...")`.
    O template é validado antes de usar: ZIP legível, `3D/3dmodel.model` presente e UTF-8 com exatamente um
    bloco `<resources>` e um `<build>` substituível, e XML final bem formado (senão `ValueError("Template
    3MF inválido...")`).
  **A malha deve ficar centralizada na origem em X/Y e começar em z = 0** (no modo com template, o
  transform do build a posiciona na mesa; no limpo o transform é identidade). Retorna `(len(V), len(T))`.
- **Nunca altere** `perfis/k2pro/base.3mf` (3MF base da máquina, somente leitura) nem grave dentro de
  `perfis/` em tempo de execução: o cache/templates finais ficam em `cfg.perfis_cache_dir`
  (`saida/.cache_perfis/`). Para mudar material/qualidade/regras, edite/crie os JSONs em
  `perfis/materiais/`, `perfis/qualidades/` e `perfis/regras.json` (seção 1). `escrever_3mf_generico` no
  modo com template depende da estrutura interna do `base.3mf` (objeto id 3/componente, `object_3.model`,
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
  fechada/manifold? escala em
  mm? base plana em z = 0? orientação correta? espessura mínima de parede (≥ ~0,8–1,0 mm para 0,4 mm de
  bico)? tamanho cabe na mesa da K2 Pro e no volume desejado?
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
  global `vazado_profundidade_mm` (exemplo na seção 7). Defina
  `parametros_padrao` se quiser que `visualizar({}, {})` funcione de primeira. Declare
  `"schema_modelo": 1`, `"motor": "placa"|"malha"` e `"layout": "fixo"|"flexivel"` (se omitir, o registro
  assume os defaults de acordo com a existência de `base.stl`); opcionalmente `"tipo_peca":
  "chaveiro"|"importado"` (para as regras de impressão automáticas; se omitir, é inferido por id/motor),
  `"miniatura": "<URL>"` para aparecer no cartão da galeria e `"protegido": true` para impedir exclusão.
  Não é necessário declarar `"estado"` (o padrão é `modelos/<id>/dados.json`, sempre dentro da pasta do
  modelo) nem `"template"` (o template de geração vem do perfil automático; o campo só permanece por
  compatibilidade com chamadas diretas).

### Passo 5 — Implementar `gerador.py`
- Importe `from nucleo import imagem, preview, tresmf` (e `malha`/`modelos`/`caminhos`/`fontes` se
  precisar). Calcule a raiz com `RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))`
  ou use `nucleo.modelos.RAIZ`; resolva assets do modelo com `os.path.join(RAIZ, caminho)`, mas resolva
  **logos** com `caminhos.caminho_logo(caminho, raiz=RAIZ)` (restrito a `logos/`) e **fontes** com
  `imagem.carregar_fonte({"fonte": cfg.get("fonte")}, tam_px, avisos)` ou `fontes.resolver_fonte` (restrito
  a `fontes/` + diretórios do sistema/override; `""` = automática). Não procure mais
  `C:/Windows/Fonts/arialbd.ttf` diretamente: a fonte padrão é descoberta automaticamente e há fallback
  com aviso.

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
# sem "perfil" a API usa o padrão abs_normal (ABS — Normal); use "perfil":"pla_rapido" (etc.) para outro combo
# "perfil":"limpo" ainda é aceito internamente e gera 3MF sem configurações; perfis antigos -> HTTP 400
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
  limpo a malha continua centralizada na origem). No perfil interno `limpo` o zip tem só `[Content_Types].xml`,
  `_rels/.rels` e `3D/3dmodel.model` e **não** tem `Metadata/project_settings.config` nem
  G-code/miniaturas; nos perfis novos (`abs_normal`, `petg_rapido`, `pla_qualidade`...) o template final
  cacheado em `saida/.cache_perfis/` é copiado/injetado com `Metadata/project_settings.config` substituído
  (base + material + qualidade + regras da peça) e o `<build>` com transform de centralização na mesa
  (confira `transform` no `<item>` e `printable_area` no config).
- Revise `frente`, `verso` e `vista3d` (olhe as imagens retornadas por `visualizar`): texto legível, nada
  cortado, furos no lugar, texturas com transparência correta.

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
saliente cairia abaixo de z = 0, **acabamento vazado** de nome/logo como **rebaixo raso** — não mais furo
passante — e fonte via `/api/fontes`). A importação grava o manifesto no **schema 6**
(`schema_importado: 6`, **22 campos**, **5 parâmetros**: `escala`, `relevo_mm`, `vazado_profundidade_mm`,
`fonte` tipo `"fonte"` e `resolucao_relevo_px_por_mm`, `tipo_peca: "importado"` e **sem `template`**);
manifestos antigos são migrados na inicialização do `app.py` (seção 6.4). Para excluir um modelo da
galeria, use o botão **Excluir modelo** ou `DELETE /api/modelos/<id>` (seção 1; `chaveiro_qr` e modelos
com `protegido: true` são bloqueados).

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
  - salva edições pendentes dos outros modelos, recarrega a galeria via `GET /api/modelos` e seleciona o
    novo `id`;
  - mostra um toast de sucesso com nome, dimensões e número de faces, e outro com os `avisos` (se houver).
- O modelo entra com ícone 📦 e o mesmo formulário dinâmico dos demais (campos/parâmetros do manifesto);
  os campos com `grupo` aparecem em seções (`Peça`, `Nome`, `Logo`, `QR Code`). Cada grupo de
  personalização começa pelo seu seletor de face (`Face do nome`, `Face da logo`, `Face do QR Code`),
  seguido dos demais campos do grupo, incluindo `"Tamanho do texto (mm)"` (`nome_mm`) e os seletores de
  acabamento (`acabamento_nome` no grupo `Nome`, `acabamento_logo` no grupo `Logo`). O parâmetro global
  `fonte` (`tipo: "fonte"`, padrão `""` = automático) é renderizado como seletor de fontes via
  `GET /api/fontes`. Nos importados, os campos de um grupo ficam ocultos enquanto o checkbox `incluir_*`
  do grupo está desmarcado (o título e o checkbox continuam visíveis; valores preservados) — veja os
  campos condicionais na seção 3. O cartão da galeria mostra a miniatura se o manifesto tiver `miniatura`
  (senão, o ícone).
- **Seleção de face no 3D — modo explícito “Selecionar face”** (somente vista `"malha"` com `faces` e
  `ids_faces`): na aba **3D** aparece a barra `#visor3d-barra` com os destinos **Nome / Logo / QR**
  (`#visor3d-destinos`, só os que têm campo `superficie_*` no manifesto) e o botão alternador
  `#visor3d-modo-face` (em `#visor3d-modos`) com o texto `Selecionar face` ↔
  `Selecionando face (Esc cancela)` (`aria-pressed`). O modo padrão é **girar**: clicar/soltar nunca
  altera a face. Com o modo ativo (cursor `crosshair`, dica contextual), só conta como clique se não houve
  arrasto (>3 px), duração <350 ms, sem segundo ponteiro/botão e sem mudança de ângulos/distância do
  OrbitControls; ao aplicar a face o modo ativo (padrão `qr`, persistido em `localStorage` na chave
  `centroDeModelos.destinoFace3d`) recebe o índice da face clicada e o modo volta automaticamente para
  girar; clique sem face mantém o modo ativo; `Esc` cancela; o modo é resetado ao trocar de aba, item,
  modelo, cena ou overlay. A dica do visor fica `Arraste para girar · role para ampliar · ative
  ‘Selecionar face’ para escolher uma face` (ou `Clique em uma face para aplicar · arraste para girar ·
  Esc cancela` no modo ativo), e o formulário mostra `#dica-face-form`. Detalhes de interação/destaque na
  seção 6.3; o `chaveiro_qr` (vista `"placa"`) não mostra a barra.
- A aba **Verso** (`web/js/componentes/preview.js`) limpa a imagem ao trocar de modelo (não mostra
  resíduo do anterior) e exibe o aviso **Verso indisponível** quando o preview devolve `verso` vazio. Para
  importados, o verso é o render visto por baixo/do lado oposto (`azim=122`, `elev=-32`), então
  normalmente há imagem e mostra também relevos/inlays/recortes vazados da base; modelos `"placa"`
  continuam usando `preview_verso` (desespelhado), com o vazado aparecendo transparente.

### 6.2 O que é gerado em `modelos/importado_<slug>/`

| Arquivo | Conteúdo |
|---|---|
| `base.stl` | Malha normalizada em STL binário: mm, centrada em X/Y, base em z=0, orientação preservada. |
| `modelo.json` | Manifesto com `id`, `nome`, `descricao`, `icone` (`"📦"`), `estado`, `tipo_peca: "importado"`, `prefixo_arquivo`, **`schema_modelo: 1`**, **`motor: "malha"`**, **`layout: "flexivel"`**, **`schema_importado: 6`**, `campos` (**22 campos** agrupados por `grupo`: `Peça`, `Nome`, `Logo`, `QR Code`) e `parametros` (**5**: `escala`, `relevo_mm`, `vazado_profundidade_mm`, `fonte`, `resolucao_relevo_px_por_mm`; e opcionalmente `miniatura`). **Não** tem `template` nos novos (o template vem do perfil; manifestos antigos migrados podem conservá-lo). |
| `dados.json` | Estado inicial canônico (dado **local**, ignorado pelo Git): `parametros` com `escala: 100`, `relevo_mm: 0.6`, **`vazado_profundidade_mm: 0.8`**, **`fonte: ""`** e `resolucao_relevo_px_por_mm: 6`; `itens` com um item contendo todos os campos de personalização (checkboxes `false`, textos vazios, `superficie_nome`/`superficie_logo`/`superficie_qr`: `"0"`, `acabamento_nome`/`acabamento_logo`: `"filamento"` e tamanhos nos defaults calculados para a face padrão). Itens migrados podem manter a chave antiga `superficie` e valores anteriores de `fonte`, e estados antigos sem `vazado_profundidade_mm` recebem 0,8 em memória via `nucleo.estado.carregar_estado`. |
| `gerador.py` | Wrapper fino que chama `nucleo.importado.visualizar_importado` / `gerar_importado`. O `caminho_template` recebido (`None` no perfil interno `limpo` ou o template final do perfil escolhido, já com base+material+qualidade+regras do contexto) é repassado ao plugin. |

**Nome, id e prefixo** (`nucleo/importar.py`):
- `nome_modelo` vazio/ausente → nome amigável derivado do nome do arquivo (troca `_`/`-` por espaço,
  capitaliza a primeira letra; fallback `"Modelo importado"`).
- `id`: `reg.slug(nome ou stem)`; se já começar com `importado_`, usa como está, senão prefixa
  `importado_`; corta em 64 caracteres. Colisão de pasta gera `_2`, `_3`, ... (verificado sob lock).
- `prefixo_arquivo`: `modelo_<slug>` com o slug cortado em 24 caracteres (fallback `modelo_importado`).
- `descricao`: `"Modelo importado de <arquivo> (<STL|3MF>). Dimensões: X × Y × Z mm."`
- `estado`: gravado explicitamente como `"modelos/<id>/dados.json"` no manifesto (o padrão atual sem o
  campo também seria `modelos/<id>/dados.json`, pois `caminho_estado()` usa a pasta do modelo). O estado
  é sempre canônico `{"parametros", "itens"}`.
- **Capacidades**: o manifesto grava `"schema_modelo": 1`, `"motor": "malha"` e `"layout": "flexivel"`.
- **Faces no manifesto**: depois de normalizar, `importar_modelo` chama
  `relevo.detectar_faces_planas(malha)` e usa a mesma lista de opções nos três seletores
  (`superficie_nome`, `superficie_logo`, `superficie_qr`) e os defaults numéricos
  (`relevo._defaults_para_face(faces[0])`). O manifesto guarda um retrato das faces no momento da
  importação/migração; a geometria real do relevo é sempre recalculada sobre a `base.stl` (na escala atual).

**Campos do item (schema 6, 22 campos)**, gerados por `_campos_importado(faces, padroes)` (os mesmos 22 campos do schema 5; mudaram as opções/ajudas dos acabamentos):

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

Não existe mais o campo único `superficie` no manifesto schema 5/6: os três seletores usam a mesma lista
`opcoes`, cada um no início do seu grupo, e cada elemento resolve a própria face em `relevo.py`. Todos os
campos gerados têm `default` e `padrao` com o mesmo valor; os checkboxes começam `false`, então o item
pode combinar nome, logo e QR livremente (só um, vários ou nenhum), inclusive em faces diferentes. Os três
tamanhos padrão (`nome_mm`, `logo_mm`, `qr_mm`) vêm de `_defaults_para_face(face)` com base nas dimensões
`u`×`v` da primeira face: nome ≈ 9% da altura (limitado a 3–10 mm e a 80% da altura), logo ≈ 25% do menor
lado (limitada a 5–25 mm e a 90% do menor lado) e QR ≈ 45% do menor lado (limitado a 6–40 mm e a 90% do
menor lado), tudo arredondado a 1 casa. Ex.: no `importado_obj_1_Body21` (faces de 11432,9 mm²) os defaults
ficaram `nome_mm: 10.0`, `logo_mm: 25.0`, `qr_mm: 40.0`; em faces pequenas (menor lado ~4 mm) os
defaults caem para `nome_mm: 3.0`, `logo_mm: 3.0`, `qr_mm: 4.0`. No `relevo.py`, se o item não trouxer o
tamanho, usa-se o default calculado para a face **daquele elemento**. O QR Code não tem acabamento vazado
(não há `acabamento_qr`): continua sempre saliente ou inlay.

**Parâmetros globais**, gerados por `_parametros_importado()`:

| id | tipo | Faixa / opções | Padrão |
|---|---|---|---|
| `escala` | numero | 10–500 (%) | 100 |
| `relevo_mm` | numero | 0,2–2 mm (passo 0,1); no `relevo.py` é limitado a 0,2–2 | 0,6 |
| `vazado_profundidade_mm` | numero | 0,2–5 mm (passo 0,1); rótulo **"Profundidade do vazado (mm)"**; no `relevo.py` mínimo 0,2 e limitado pela espessura local (`espessura_local - 0,4 mm`) | 0,8 |
| `fonte` | fonte | fonte `.ttf`/`.otf` de `fontes/`, do sistema ou de `CENTRO_MODELOS_FONTES_DIRS` (`GET /api/fontes`); valor absoluto com `/`; `""` = automática | `""` |
| `resolucao_relevo_px_por_mm` | select | 4, 6 ou 8 px/mm (o `relevo.py` aceita 2–12; no preview usa no máximo 3) | 6 |

Exemplo resumido de um `modelo.json` de importado no schema 6 (cada seletor real tem 12 opções — aqui
ficam 3 por seletor; os campos também trazem `placeholder`, `min/max/passo` etc. conforme a tabela acima;
os 22 campos estão todos listados):

```json
{
  "id": "importado_obj_1_Body21",
  "nome": "obj_1_Body21",
  "descricao": "Modelo importado de obj_1_Body21.stl (STL). Dimensões: 122,85 × 206,75 × 12 mm.",
  "icone": "📦",
  "estado": "modelos/importado_obj_1_Body21/dados.json",
  "tipo_peca": "importado",
  "prefixo_arquivo": "modelo_obj_1_Body21",
  "schema_modelo": 1,
  "motor": "malha",
  "layout": "flexivel",
  "schema_importado": 6,
  "campos": [
    {"id": "nome", "grupo": "Peça", "rotulo": "Nome da peça (identificação)", "tipo": "texto", "default": "", "padrao": ""},
    {"id": "arquivo", "grupo": "Peça", "rotulo": "Nome do arquivo (opcional)", "tipo": "texto", "default": "", "padrao": ""},
    {"id": "superficie_nome", "grupo": "Nome", "rotulo": "Face do nome", "tipo": "select",
     "opcoes": [
       {"valor": "0", "rotulo": "Face 1 — topo (+Z) · 11432,9 mm²"},
       {"valor": "1", "rotulo": "Face 2 — base (-Z) · 11432,9 mm²"},
       {"valor": "2", "rotulo": "Face 3 — topo (+Z) · 2234,5 mm²"}
     ],
     "ajuda": "Onde o nome será aplicado. Clique na face no 3D para escolher.",
     "default": "0", "padrao": "0"},
    {"id": "incluir_nome", "grupo": "Nome", "rotulo": "Incluir nome na peça", "tipo": "checkbox", "default": false, "padrao": false},
    {"id": "texto_nome", "grupo": "Nome", "rotulo": "Texto do nome", "tipo": "texto", "multilinha": true, "default": "", "padrao": ""},
    {"id": "nome_mm", "grupo": "Nome", "rotulo": "Tamanho do texto (mm)", "tipo": "numero", "min": 1, "max": 50, "passo": 0.5, "default": 10.0, "padrao": 10.0},
    {"id": "nome_x", "grupo": "Nome", "rotulo": "Nome: posição X (mm)", "tipo": "numero", "min": -500, "max": 500, "passo": 0.5, "default": 0, "padrao": 0},
    {"id": "nome_y", "grupo": "Nome", "rotulo": "Nome: posição Y (mm)", "tipo": "numero", "min": -500, "max": 500, "passo": 0.5, "default": 0, "padrao": 0},
    {"id": "acabamento_nome", "grupo": "Nome", "rotulo": "Acabamento do nome", "tipo": "select",
     "opcoes": [
       {"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
       {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}
     ],
     "ajuda": "Vazado faz um rebaixo raso na face (não é furo passante): o nome fica no próprio filamento da peça, com profundidade definida em 'Profundidade do vazado (mm)'. Filamento preenche o nome com outro filamento.",
     "default": "filamento", "padrao": "filamento"},
    {"id": "superficie_logo", "grupo": "Logo", "rotulo": "Face da logo", "tipo": "select",
     "opcoes": [
       {"valor": "0", "rotulo": "Face 1 — topo (+Z) · 11432,9 mm²"},
       {"valor": "1", "rotulo": "Face 2 — base (-Z) · 11432,9 mm²"},
       {"valor": "2", "rotulo": "Face 3 — topo (+Z) · 2234,5 mm²"}
     ],
     "ajuda": "Onde a logo será aplicada. Clique na face no 3D para escolher.",
     "default": "0", "padrao": "0"},
    {"id": "incluir_logo", "grupo": "Logo", "rotulo": "Incluir logo na peça", "tipo": "checkbox", "default": false, "padrao": false},
    {"id": "logo", "grupo": "Logo", "rotulo": "Logo", "tipo": "logo", "default": "", "padrao": ""},
    {"id": "logo_mm", "grupo": "Logo", "rotulo": "Tamanho da logo (mm)", "tipo": "numero", "min": 2, "max": 150, "passo": 0.5, "default": 25.0, "padrao": 25.0},
    {"id": "logo_x", "grupo": "Logo", "rotulo": "Logo: posição X (mm)", "tipo": "numero", "min": -500, "max": 500, "passo": 0.5, "default": 0, "padrao": 0},
    {"id": "logo_y", "grupo": "Logo", "rotulo": "Logo: posição Y (mm)", "tipo": "numero", "min": -500, "max": 500, "passo": 0.5, "default": 0, "padrao": 0},
    {"id": "acabamento_logo", "grupo": "Logo", "rotulo": "Acabamento da logo", "tipo": "select",
     "opcoes": [
       {"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
       {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}
     ],
     "ajuda": "Vazado faz um rebaixo raso na face (não é furo passante): a logo fica no próprio filamento da peça, com profundidade definida em 'Profundidade do vazado (mm)'. Filamento preenche a logo com outro filamento.",
     "default": "filamento", "padrao": "filamento"},
    {"id": "superficie_qr", "grupo": "QR Code", "rotulo": "Face do QR Code", "tipo": "select",
     "opcoes": [
       {"valor": "0", "rotulo": "Face 1 — topo (+Z) · 11432,9 mm²"},
       {"valor": "1", "rotulo": "Face 2 — base (-Z) · 11432,9 mm²"},
       {"valor": "2", "rotulo": "Face 3 — topo (+Z) · 2234,5 mm²"}
     ],
     "ajuda": "Onde o QR Code será aplicado. Clique na face no 3D para escolher.",
     "default": "0", "padrao": "0"},
    {"id": "incluir_qr", "grupo": "QR Code", "rotulo": "Incluir QR Code na peça", "tipo": "checkbox", "default": false, "padrao": false},
    {"id": "qr", "grupo": "QR Code", "rotulo": "Link do QR Code", "tipo": "texto", "default": "", "padrao": ""},
    {"id": "qr_mm", "grupo": "QR Code", "rotulo": "Tamanho alvo do QR (mm)", "tipo": "numero", "min": 5, "max": 150, "passo": 0.5, "default": 40.0, "padrao": 40.0},
    {"id": "qr_x", "grupo": "QR Code", "rotulo": "QR Code: posição X (mm)", "tipo": "numero", "min": -500, "max": 500, "passo": 0.5, "default": 0, "padrao": 0},
    {"id": "qr_y", "grupo": "QR Code", "rotulo": "QR Code: posição Y (mm)", "tipo": "numero", "min": -500, "max": 500, "passo": 0.5, "default": 0, "padrao": 0}
  ],
  "parametros": [
    {"id": "escala", "rotulo": "Escala (%)", "tipo": "numero", "min": 10, "max": 500, "passo": 1, "default": 100, "padrao": 100},
    {"id": "relevo_mm", "rotulo": "Altura do relevo (mm)", "tipo": "numero", "min": 0.2, "max": 2, "passo": 0.1, "default": 0.6, "padrao": 0.6},
    {"id": "vazado_profundidade_mm", "rotulo": "Profundidade do vazado (mm)", "tipo": "numero", "min": 0.2, "max": 5, "passo": 0.1, "default": 0.8, "padrao": 0.8,
     "ajuda": "Profundidade do rebaixo para nome/logo com acabamento vazado. É limitada automaticamente pela espessura da peça para sobrar parede (mínimo 0,4 mm)."},
    {"id": "fonte", "rotulo": "Fonte do texto", "tipo": "fonte", "ajuda": "Fonte usada para desenhar o nome.", "default": "", "padrao": ""},
    {"id": "resolucao_relevo_px_por_mm", "rotulo": "Resolução do relevo", "tipo": "select", "opcoes": [
      {"valor": 4, "rotulo": "4 px/mm — arquivo menor"},
      {"valor": 6, "rotulo": "6 px/mm — padrão"},
      {"valor": 8, "rotulo": "8 px/mm — mais detalhe (arquivo maior)"}
    ], "default": 6, "padrao": 6}
  ]
}
```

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

Itens migrados de schemas antigos podem manter a chave antiga `superficie` (e valores como `fonte:
"C:/Windows/Fonts/arialbd.ttf"`), que continuam válidos/aceitos pela resolução segura; as migrações 4→5 e
5→6 acrescentam ao manifesto `acabamento_nome`/`acabamento_logo`, `fonte` tipo `"fonte"` e
`vazado_profundidade_mm` (além de atualizar os textos dos acabamentos), mas **não reescrevem** o
`dados.json` (o plugin trata o acabamento ausente como `"filamento"`, a fonte vazia/ausente como
automática e `vazado_profundidade_mm` ausente como 0,8 — o estado carregado recebe o default do manifesto
em memória via `carregar_estado`).
Observações do manifesto:
- Não há `parametros_padrao`: o estado inicial vem de `dados.json` (`_parametros_iniciais()` e
  `_item_inicial(faces)`); em estados antigos, os defaults de `parametros[]` (`default`/`padrao`) são
  mesclados em memória por `nucleo.estado.carregar_estado`.
- `campos` e `parametros` vêm de `_campos_importado(faces, padroes)` / `_parametros_importado()` em
  `nucleo/importar.py` (as antigas constantes `CAMPOS_PADRAO`/`PARAMETROS_PADRAO` do schema 1/2 ficaram
  para trás). O manifesto novo não inclui `template`; `tipo_peca: "importado"` orienta as regras.
- O campo `nome` é opcional e serve para identificação/nome do arquivo; `arquivo` sobrescreve o nome do
  arquivo gerado; `escala` é percentual (10–500; valores fora da faixa geram aviso no preview).
- `superficie_nome`, `superficie_logo` e `superficie_qr` são independentes; itens antigos com apenas
  `superficie` continuam válidos (fallback no `relevo.py`) e a chave antiga pode permanecer em
  `dados.json` após a migração — ela só é usada quando a chave nova correspondente está ausente ou vazia.
- Manifestos antigos podiam ter o campo `template` (`"template.3mf"`), que permanece apenas por
  compatibilidade com chamadas diretas (`reg.caminho_template(manifest)`); os novos manifestos **não** o
  declaram. Na geração pela interface/API/CLI o template vem do **perfil** escolhido (template final
  cacheado `saida/.cache_perfis/<sha1>.3mf` montado com o contexto da peça, ou `None` para o perfil
  interno `limpo`). O `gerar_importado` repassa esse `caminho_template` ao
  `tresmf.escrever_3mf_generico` (que centraliza a peça na mesa), então o mesmo modelo pode sair limpo ou
  com qualquer combo material × qualidade.
- O manifesto não tem `miniatura` por padrão; você pode acrescentar `"miniatura": "<URL>"` depois (é
  preservado e exibido no cartão).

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
- **Não redimensiona**: as coordenadas são tratadas como milímetros. Avisa quando:
  - a malha não é watertight, ou o winding está inconsistente (quando watertight);
  - o volume calculado é ~zero;
  - a maior dimensão passa de **300 mm**;
  - a menor dimensão (mínimo entre dx, dy, dz) fica abaixo de **5 mm**;
  - o 3MF declara unidade diferente de mm (`metadata["units"]` diferente de millimeter/mm) — as
    coordenadas continuam tratadas como mm.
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
  linha `Face selecionada: <rótulo>` para cada face distinta usada e uma linha
  `Personalização: nome (Face ...), logo (rente) (Face ...), QR Code (Face ...)` (sufixos `(rente)` para
  inlay e `(vazado 0,8 mm)` — profundidade efetiva com 2 casas — para rebaixo raso; a ordem é nome, logo,
  QR).
- **`avisos`**: malha não fechada, winding inconsistente, maior dimensão > 300 mm, menor dimensão < 5 mm,
  escala fora de 10–500%, mais os avisos do relevo (seção abaixo).
- **Detecção de faces planas** (`nucleo/relevo.py` → `detectar_faces_planas(mesh, max_faces=12, area_min=None)`):
  - usa `mesh.face_adjacency` e considera coplanares as faces vizinhas com normais quase iguais
    (`dot > cos(1°)`, `_TOL_NORMAL`) e mesmo plano (`|offset_a - offset_b| < 0,05 mm`, `_TOL_OFFSET`);
  - agrupa por componentes conexos (`trimesh.graph.connected_components`, com fallback union-find) e
    inclui faces isoladas acima do limiar; descarta grupos com área menor que
    `max(area_min ou 2 mm², 0,15% da área total)`;
  - para cada grupo calcula normal média normalizada, área somada, base ortonormal local
    `u` (direita) e `v` (cima) **vistas de fora da face** (`_base_local`), origem num ponto dentro da
    região (centroide ponderado por área ou centroide do maior triângulo se o centroide cair fora) e
    limites `u_min/u_max/v_min/v_max`;
  - ordena por área decrescente; em empate, face horizontal de topo (+Z) primeiro e depois ordem
    determinística (`_chave_ordenacao`); limita a `max_faces` (12);
  - rótulo `Face N — tipo · área mm²` (vírgula decimal, ex.: `Face 1 — base (-Z) · 26,2 mm²`); `tipo` é
    `topo (+Z)`, `base (-Z)`, `frente (+Y)`, `trás (-Y)`, `direita (+X)`, `esquerda (-X)` ou `inclinada`
    conforme a normal (`> 0,95` no eixo correspondente);
  - `opcoes_faces(mesh, max_faces=12)` devolve as opções prontas para os `select` (ou
    `Superfície automática (nenhuma face plana detectada)`); `face_por_indice(faces, valor)` converte o
    valor textual com fallback para a face 0. `pontos_em_triangulos(pontos, tris2d)` é o teste 2D
    vetorizado exportado, reutilizado na classificação dos triângulos da base no preview.
- **Construção do relevo por elemento** (`construir_relevo(mesh, parametros, item, faces=None, para_preview=False, logos_dir=None)`):
  - se nenhum de `incluir_nome`/`incluir_logo`/`incluir_qr` estiver ativo (`_bool` aceita booleano ou
    `"1"/"true"/"sim"/"s"/"yes"/"on"`), devolve `partes: []`, `face: None` e `altura_mm: 0`; caso
    contrário, **cada elemento resolve a própria face** por `_valor_superficie(item, chave)` +
    `face_por_indice`: `superficie_nome` para o nome, `superficie_logo` para a logo e `superficie_qr`
    para o QR Code. **Fallback:** se a chave nova estiver ausente, `None` ou vazia (string em branco),
    usa `item["superficie"]` (itens antigos com face única) e, se também faltar, `"0"`. Índice inválido
    ou fora da faixa → face 0. Sem faces detectadas, emite aviso `Nenhuma superfície plana adequada foi
    encontrada...` e mantém a peça sem relevo;
  - `relevo_mm`: padrão 0,6, limitado a 0,2–2 mm; `resolucao_relevo_px_por_mm`: padrão 6, limitada a
    2–12 (e a **3 no preview**, via `para_preview=True`); `fonte`: `parametros["fonte"]` (padrão moderno
    `""` = automática) resolvida por `imagem.carregar_fonte({"fonte": fonte}, tam_px, avisos)` →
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
    rasteriza com `imagem.mascara_logo` (SVG/PNG com as regras da seção 7/LEIA-ME), recorta a máscara,
    emite aviso se não houver arquivo, se a máscara for vazia ou der erro; `logo_mm` 2–150 (default da
    face da logo), `logo_x`/`logo_y` ±500 mm;
  - **QR Code**: exige `qr` não vazio; `imagem.qr_matrix` (correção M, sem borda) vira máscara booleana;
    `qr_mm` 0,5–150 (default da face do QR) é a largura total, então `cell_mm = qr_mm / n_módulos`
    (módulos em grade); `qr_x`/`qr_y` ±500 mm. QR Code não tem acabamento vazado (sempre `_parte_relevo`);
  - **acabamento**: `_acabamento(item, "nome"|"logo")` lê `acabamento_nome`/`acabamento_logo` via
    `_normalizar_acabamento` (`"vazado"`/`"vazada"` sem caixa/acentos → `"vazado"`; qualquer outro valor →
    `"filamento"`). Nome/logo `"vazado"` usam `_parte_vazada(...)` em vez de `_parte_relevo`; o restante
    (`filamento` e QR) segue a regra abaixo;
  - **prisma saliente ou inlay** (`_parte_relevo` + `_malha_prismatica(mask, cell_mm, u0, v_top, h, face, embutido=EMBUTIDO_MM)`):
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
    solicitada, 0,2), espessura_local - 0,4)`; se limitada e `avisos` for passado, acrescenta "Profundidade
    do vazado limitada a ... mm no ... para manter 0,4 mm de parede." Retorna `modo = "vazado"`,
    `altura_mm = h_externo + profundidade` e `profundidade_mm = profundidade`. O parâmetro global
    `vazado_profundidade_mm` (padrão 0,8, mínimo 0,2) é lido em `construir_relevo` e repassado;
  - **resumo/sufixos** (`_sufixo_modo`): inlay → ` (rente)`; vazado → ` (vazado 0,8 mm)` (profundidade
    efetiva); saliente → vazio;
  - avisos de posicionamento (`_avisar_fora`): se a caixa do footprint sair dos limites
    `u_min/u_max/v_min/v_max` da face ou se mais de 2% dos pontos amostrados da máscara caírem fora dos
    triângulos reais da face (teste 2D, usando até 3000 triângulos maiores), emite
    `Elemento '<Nome|Logo|QR Code>' pode ficar fora da face selecionada (<Face N — tipo>); ajuste a posição ou o tamanho.`;
  - cada parte retornada é `{"elemento", "rotulo", "face_indice", "face", "malha", "footprint", "modo",
    "altura_mm"}`; `modo` é `"saliente"`, `"inlay"` ou `"vazado"`; o retorno geral é
    `{"partes", "avisos", "face", "resumo", "altura_mm"}` (a chave `face` é a face da primeira parte, por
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
    (anti z-fighting; no 3MF o inlay fica rente). As partes `modo == "vazado"` com malha são aplicadas como
    cortadores: `trimesh.boolean.difference([malha_prev] + cortadores, engine="manifold")` sobre a base
    simplificada; se a diferença falhar ou devolver malha vazia, imprime
    `AVISO: rebaixo vazado ignorado no preview (...)` e mantém a base sem o rebaixo (fallback seguro).
    Partes `modo == "vazado"` não são concatenadas (o rebaixo já está na base); os vértices das demais
    (salientes/inlay deslocado) são concatenados aos da base. As cores por triângulo são base `#c9ced6`
    e relevo/inlay `#243447`;
  - **classificação da base para clique** (`_classificar_triangulos_base(malha_prev, faces,
    malha_original, tol_plano=0,15 mm)`): percorre as faces em ordem e atribui a cada triângulo ainda sem
    id o índice da primeira face cujo plano está a até 0,15 mm do centroide, cujos limites
    `u_min/u_max/v_min/v_max` (tolerância 1e-4) contêm a projeção `(u,v)` e cuja área coberta pelos
    triângulos do cluster original contém o ponto (`pontos_em_triangulos` sobre `_tris_face_2d`, até 3000
    triângulos maiores). Triângulos sem correspondência ficam com `-1`. Cada triângulo das partes de
    relevo/inlay recebe `parte["face_indice"]`;
  - `vista3d`: `{"tipo": "malha", "vertices": [...], "triangulos": [...], "cores": [...], "faces":
    [...], "ids_faces": [...]}`; vértices convertidos para o padrão Y-up do Three.js `(x, z, -y)` e
    arredondados em 4 casas; `cores` tem uma cor por triângulo. `faces` vem de `_meta_faces(faces)`: lista
    de `{"indice", "rotulo", "normal": [x,y,z], "centro": [x,y,z], "area"}` (normal e centro = origem da
    face, arredondados em 4 casas; área em 2 casas). `ids_faces` tem o mesmo tamanho de `triangulos`:
    índice inteiro da face detectada por triângulo, ou `-1` (sem face). Se `ids_faces` faltar/for inválido,
    `_vista3d` devolve tudo `-1`;
  - `frente`: render isométrico PNG (matplotlib Agg, transparente, elev=32, azim=-58), data URL ou `None`
    se o matplotlib falhar; **`verso`**: render visto por baixo/do lado oposto (`azim=122, elev=-32`), que
    exibe também inlays/relevos/rebaixos da base (continua `None` só se o matplotlib falhar);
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
      (boleanos `manifold3d`). Se devolver `Scene`, concatena as geometrias; falha vira
      `ValueError("Não foi possível unir o relevo à peça: ...")` e malha vazia/inválida vira
      `ValueError("A união do relevo com a peça não gerou uma malha válida.")`. O resultado (`trabalho`)
      tem volume forçado a positivo;
    - **vazados**: `trimesh.boolean.difference([trabalho] + [p.malha for p in vazados],
      engine="manifold")` (se não houver salientes, `trabalho` é a própria base). Se devolver `Scene`,
      concatena as geometrias; falha vira `ValueError("Não foi possível rebaixar o vazado na peça: ...")`
      e resultado vazio/inválido vira `ValueError("Não foi possível rebaixar o vazado na peça: a
      operação não gerou uma malha válida.")`. O cortador de `_parte_vazada` é raso (0,5 mm fora da face
      + a profundidade efetiva para dentro, limitada pela espessura local para manter 0,4 mm de parede),
      então o vazado é um rebaixo, não um furo passante;
    - **inlays**: abre os bolsões com
      `trimesh.boolean.difference([trabalho] + [p.malha for p in inlays], engine="manifold")` (se não
      houver salientes/vazados, `trabalho` é a própria base). Se devolver `Scene`, concatena as
      geometrias; falha vira `ValueError("Não foi possível rebaixar o relevo (inlay) na peça: ...")` e
      resultado vazio/inválido vira `ValueError("O rebaixo do relevo (inlay) não gerou uma malha válida.")`.
      Como o prisma do inlay tem topo em `t = 0` e base em `t = -profundidade`, o bolsão tem exatamente a
      forma do padrão e profundidade `max(relevo_mm, 0,40)`; a impressão permanece com z >= 0;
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
  - **sem aviso de corpos separados**: a geração atual **não** compara mais a contagem de corpos do
    resultado com a da base e **não** emite o antigo aviso `A união gerou N corpos separados; ...`
    (os helpers `_contar_corpos`/`_corpos_base` ainda existem no módulo, mas não são chamados por
    `gerar_importado`). Permanecem apenas os avisos de elemento fora da face/cobertura emitidos pelo
    relevo e os erros de falha booleana. O `info` é recalculado sobre a malha final concatenada;
  - sem partes, `paint` fica todo `"4"` e a malha é gravada como antes (também passa por
    `_separar_vertices_coincidentes`);
  - valida o template só quando `caminho_template` é informado (falsy/`None` = perfil limpo, sem
    template): `if caminho_template: ... isfile(...) senão ValueError("Template 3MF não encontrado: ...")`;
  - grava com `nucleo.tresmf.escrever_3mf_generico(destino, V, F, paint, caminho_template,
    nome_objeto=nome_modelo)` (o helper escapa o nome para XML e valida o template): se
    `caminho_template` for `None`/falsy (perfil interno `limpo`), gera um **3MF limpo** só com
    geometria/`paint_color` e estrutura OPC mínima; se for o template final de um perfil
    (`abs_normal`, `pla_rapido`...), copia os arquivos do template, injeta a malha mantendo o perfil
    embutido e posiciona a peça na mesa pelo transform do build (seção 1 e 4). A malha fica centralizada
    em X/Y com base em z=0 (no modo com template o build centraliza na mesa; no 3MF limpo o build usa
    transform identidade). Como união e diferenças booleanas trabalham na malha inteira em resolução
    cheia, a geração pode demorar alguns segundos em modelos grandes; inlays acrescentam a diferença
    booleana e a concatenação dos prismas, e vazados acrescentam a diferença booleana do cortador raso;
  - retorno no formato do contrato (`arquivo`, `caminho`, `verts`, `tris`, `tamanho_mb`, `avisos`, `info`).
- **Seleção de face no frontend (`web/js/componentes/visor3d.js`, `web/js/config.js`, `web/index.html`)**:
  (o entrypoint `web/app.js` só importa `js/main.js`; os destinos, o modo explícito, a cena, o raycast, o
  destaque e a barra `#visor3d-barra` vivem em `visor3d.js`/`config.js`):
  - `construirMalha(dados)` monta um `BufferGeometry` **não indexado** (3 vértices por triângulo,
    `vertexColors`) com `dados.vertices/triangulos/cores` e guarda `idsPorTriangulo` a partir de
    `ids_faces`, na mesma ordem dos triângulos válidos. Como a geometria é não indexada, o `faceIndex`
    retornado pelo `Raycaster` do Three.js coincide com o índice `k`. O mapa `facesPorIndice` vem de
    `faces` (`indice` → `rotulo`). `interacao = {facesPorIndice, idsPorTriangulo, totalFaces}` só existe
    se houver os dois (vista `"malha"`); `vistaTemFaces(vista)` exige `tipo === "malha"`, `faces` e
    `ids_faces` não vazios;
  - destinos em `DESTINOS_FACE`: `nome` → campo `superficie_nome`, rótulo "Nome", cor `#3b82f6` (azul);
    `logo` → `superficie_logo`, "Logo", `#8b5cf6` (violeta); `qr` → `superficie_qr`, rótulo "QR", cor
    `#f59e0b` (âmbar). Só aparecem os destinos cujo campo existe em `modelo.campos`
    (`destinosDisponiveis`). O destino padrão é `qr` (`DESTINO_FACE_PADRAO`); o último escolhido fica no
    `localStorage` na chave `centroDeModelos.destinoFace3d`
    (`CHAVE_DESTINO_FACE`/`lerDestinoFace`/`escolherDestinoFace`);
  - **modo explícito “Selecionar face”**: `visor.modoSelecao` começa `false` (modo padrão **girar**;
    clicar nunca altera a face). `atualizarBarra3D()` mostra `#visor3d-barra` somente na aba `3d`, com a
    cena 3D pronta, vista com faces e destinos disponíveis; dentro dela, `#visor3d-destinos` tem os
    botões de destino (com `aria-pressed`) e `#visor3d-modos` recebe o botão `#visor3d-modo-face`
    (`.visor3d-modo-face`), alternado por `alternarModoSelecao()`/`definirModoSelecao(ativo)`. O rótulo
    alterna **`Selecionar face` ↔ `Selecionando face (Esc cancela)`**, com `aria-pressed`, classe `ativa`,
    `title`, cursor `crosshair` no canvas (`sincronizarModoSelecaoUI`), `aria-label` atualizado e dica
    contextual: `Arraste para girar · role para ampliar · ative ‘Selecionar face’ para escolher uma face`
    (modo girar) ou `Clique em uma face para aplicar · arraste para girar · Esc cancela` (modo ativo); a
    barra mostra `Escolha o campo e ative “Selecionar face” para aplicar uma face a:` ou `Clique em uma
    face do modelo para aplicá-la a:`; `#dica-face-form` no formulário lista os destinos disponíveis.
    `aoKeyDown3D` cancela com `Esc`/`Escape`; o modo é desligado em `limparCenaVisor()`, ao reconstruir a
    cena (`renderizar3DSeNecessario`), quando a barra deixa de ser visível (`atualizarBarra3D`: troca de
    aba, modelo sem faces, overlay/mensagem) e em `itens.js` ao trocar/editar item;
  - **clique válido**: `pointerdown` no canvas + `pointerup` na janela (mais `pointercancel`). No modo
    padrão (girar), `aoPointerUp3D` retorna sem selecionar. No modo selecionar, só conta se: botão
    primário (mouse esquerdo ou toque); sem segundo ponteiro/botão (`aoPointerDownJanela3D` cancela o
    acompanhamento); deslocamento `<= 3 px` (`LIMITE_CLIQUE_PX`) e duração `< 350 ms` (`LIMITE_CLIQUE_MS`);
    soltou dentro do canvas; e `controlesMudaramDesde(inicio)` é falso (flag `controlesMudaram` do evento
    `change` do OrbitControls + comparação de azimute/polar/distância com tolerâncias). Arrastar continua
    girando sem selecionar. No clique válido, `tratarCliqueFace3D` faz
    `raycaster.intersectObject(visor.malha, false)` e mapeia `intersection.faceIndex` →
    `idsPorTriangulo[faceIndex]`. Sem interseção, não altera nada; com `-1` mostra
    `Nenhuma face detectada neste ponto.` e não altera (o modo permanece ativo). Com face válida,
    `aplicarFaceNoItem` grava `String(faceId)` no campo `superficie_*` do destino ativo, re-renderiza o
    formulário (o seletor reflete o novo valor), chama `aoEditarItem` (salvamento automático +
    pré-visualização) e mostra o toast `<Destino>: <rótulo da face>`; se o valor já era o mesmo, não
    salva nem reprocessa, só informa. Quando aplicou uma face, `aoPointerUp3D` chama
    `definirModoSelecao(false)` (volta ao modo girar);
  - destaque: `atualizarDestaque3D()` cria o grupo `DestaqueFaces` com um mesh translúcido por seleção
    (todos os triângulos cujo `idsPorTriangulo[k] === faceId`), na cor do destino, com opacidade `0.5`
    no destino ativo e `0.18` nos demais, `depthWrite: false`, `polygonOffset` e `raycast` desativado
    para não interferir no clique. É atualizado quando o item/face muda pelo seletor, quando muda o
    destino ativo e ao reconstruir a cena; é removido por `removerDestaque3D()`/`limparCenaVisor()` ao
    trocar de modelo, sair da aba 3D, receber preview sem dados/novo preview, excluir o modelo ou
    quando não há contexto de interação. O destaque é só visual e não vai para o 3MF. Modelos com vista
    `"placa"` (o `chaveiro_qr`) não têm `faces`/`ids_faces` e nunca mostram a barra nem o modo.

### 6.4 Migração de manifestos importados antigos (`atualizar_modelos_importados`)

- `app.py` chama `servicos.importacao.atualizar_modelos_importados(cfg)` no início de `main()`, antes de
  subir o servidor; o serviço delega para `nucleo.importar.atualizar_modelos_importados(modelos_dir=...)`.
  Se houver modelos migrados, imprime `Modelos importados atualizados: <ids>`; se a migração falhar por
  completo, imprime `AVISO: não foi possível migrar modelos importados: ...` e o servidor sobe mesmo assim.
- `SCHEMA_IMPORTADO = 6` e `_PASSOS_MIGRACAO` mapeia passos versionados aplicados em sequência:
  `0..3 → _migrar_legado_ate_4`, `4 → _migrar_4_para_5` e `5 → _migrar_5_para_6`. A função percorre
  `modelos/*/` em ordem alfabética e só considera pastas que tenham `base.stl` e `modelo.json`. Modelos já
  no schema **6** (ou maior) sem as capacidades (`schema_modelo == 1`, `motor == "malha"`,
  `layout == "flexivel"`) recebem **apenas** esses três campos, sem tocar em
  `campos`/`parametros`/`dados.json`; modelos já no schema 6 e com as capacidades não são tocados — a
  operação é idempotente.
- **Schema 4 → 5** (`_migrar_4_para_5` → `_migrar_manifesto_4_para_5`): altera **apenas o manifesto**, sem
  reescrever `dados.json`:
  - insere `acabamento_nome` no fim do grupo `Nome` e `acabamento_logo` no fim do grupo `Logo` (se ainda
    não existirem), com opções `filamento`/`vazado` e padrão `filamento`;
  - atualiza o campo `nome_mm` para o rótulo `"Tamanho do texto (mm)"` e garante a ajuda `"Altura da fonte
    usada para desenhar o nome."`;
  - transforma o parâmetro `fonte` existente em `{"id": "fonte", "rotulo": "Fonte do texto", "tipo": "fonte",
    "ajuda": "Fonte usada para desenhar o nome.", "default": "", "padrao": ""}` (remove `placeholder`) ou o
    acrescenta se faltar;
  - garante as capacidades e grava `"schema_importado": 5`.
- **Schema 5 → 6** (`_migrar_5_para_6` → `_migrar_manifesto_5_para_6`): altera **apenas o manifesto**, sem
  reescrever `dados.json`: acrescenta o parâmetro `vazado_profundidade_mm` (padrão 0,8, mínimo 0,2, máximo
  5, passo 0,1, rótulo "Profundidade do vazado (mm)") se faltar ou atualiza a definição existente; atualiza
  os campos `acabamento_nome`/`acabamento_logo` (rótulo/opções/ajuda "Vazado (rebaixo raso)" e explicação
  de que não é furo passante); garante as capacidades e grava `"schema_importado": 6`.
- **Schemas < 4** (`_migrar_legado_ate_4`): para cada modelo antigo:
  - preserva `id`, `nome`, `descricao`, `icone`, `estado`, `template`, `prefixo_arquivo` e campos extras
    (exceto chaves iniciadas em `_`);
  - recarrega `base.stl` com trimesh, roda `relevo.detectar_faces_planas` e recalcula `campos` e
    `parametros` com `_campos_importado(faces, padroes)` / `_parametros_importado()` (já no formato atual,
    com acabamento/fonte), gravando `"schema_importado": 4`, `"schema_modelo": 1`, `"motor": "malha"` e
    `"layout": "flexivel"`; em seguida o laço aplica o passo 4→5;
  - reescreve `dados.json` partindo de `_parametros_iniciais()` / `_item_inicial(faces)`: preserva
    `parametros` existentes (`update`) e **todos** os valores já existentes do item (`combinado.update(item)`),
    inclusive a chave antiga `superficie` se estiver presente. Para `schema == 2`, campos de personalização
    ainda iguais ao `default`/`padrao` antigo documentado no manifesto passam a usar os novos defaults
    (valores diferentes são preservados; `nome`, `arquivo` e chaves `superficie*` não entram nesse reset;
    schemas 0/1 não têm extração de defaults antigos). O caso especial `importado_15cm` (quando existir,
    com schema < 3) recalibra o item para os defaults novos mantendo `nome`/`arquivo` e chaves extras;
  - **schema 3 → 4** (e também para schemas anteriores, após o eventual reset): cada elemento herda a
    face única antiga — `sup_antiga = item["superficie"]` (ou `"0"` se ausente/vazia) e, para cada chave
    de `superficie_nome`/`superficie_logo`/`superficie_qr` **ausente** no item, grava
    `str(sup_antiga)`. Se a chave nova já existir, ela é preservada; a chave antiga `superficie`
    permanece nos dados (fallback inofensivo). Ex.: no `importado_obj_1_Body21` migrado, o item tinha
    `superficie: "1"` e ganhou `superficie_nome`/`superficie_logo`/`superficie_qr`: `"1"`, mantendo
    `superficie: "1"`;
  - falhas de leitura/gravação em um modelo emitem AVISO no console e deixam aquele modelo como estava.
- O `modelos/importado_obj_1_Body21/` local (dado ignorado pelo Git) passou pelas migrações antigas até o
  schema 5; ao rodar o `app.py` atual ele é migrado para o schema 6 (ganha `vazado_profundidade_mm` no
  manifesto e textos de acabamento de rebaixo raso) preservando `dados.json`, `base.stl`, as 12 faces por
  seletor, `superficie_*`, defaults `nome_mm`/`logo_mm`/`qr_mm` e o item personalizado. Um modelo
  recém-importado já nasce no schema 6 com `fonte: ""` e `vazado_profundidade_mm: 0.8`, `tipo_peca:
  "importado"` e sem `template`. (Estados antigos sem `vazado_profundidade_mm` em `dados.json` recebem o
  default 0,8 em memória via `nucleo.estado.carregar_estado`.)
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

### 6.5 Testar a API `/api/importar` e o modelo importado (incluindo personalização e exclusão)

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
- Erros esperados (HTTP 400, `{"ok": false, "erro": "..."}`): extensão inválida
  (`Formato não suportado: '.obj'. Envie um arquivo .stl ou .3mf.`),
  `Arquivo muito grande (maximo de 60 MB).`, base64 inválido, arquivo vazio/corrompido, malha sem
  faces/vértices, JSON acima de 90 MB (`Requisicao muito grande.`).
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

- **Personalização por elemento em faces diferentes** — envie os checkboxes
  (`incluir_nome`, `incluir_logo`, `incluir_qr`), **cada seletor** (`superficie_nome`,
  `superficie_logo`, `superficie_qr`) e os campos de tamanho/posição do grupo correspondente. Este
  exemplo usa `importado_obj_1_Body21` (já existente localmente; no schema 6 após o `app.py` migrar; a
  Face 1 `"0"` é o topo +Z e a Face 2 `"1"` é a base -Z): nome e QR no topo (relevo saliente) e logo na
  base (inlay rente). Troque `superficie_logo` para `"0"` se quiser a logo também no topo; use uma logo
  existente em `logos/` (ex.: `logos/maroquio.svg`). Os campos `acabamento_nome`/`acabamento_logo`
  (`"filamento"`/`"vazado"`) são opcionais (omitidos = `"filamento"`):

```powershell
$item = @{
  nome = "Teste"
  superficie_nome = "0"
  incluir_nome = $true
  texto_nome = "Ana Souza"
  nome_mm = 10
  nome_x = 0
  nome_y = 40
  superficie_logo = "1"
  incluir_logo = $true
  logo = "logos/maroquio.svg"
  logo_mm = 25
  logo_x = 0
  logo_y = 0
  superficie_qr = "0"
  incluir_qr = $true
  qr = "https://exemplo.com"
  qr_mm = 40
  qr_x = 0
  qr_y = -30
} | ConvertTo-Json -Compress
@{ parametros = @{ escala = 100; relevo_mm = 0.6; resolucao_relevo_px_por_mm = 6 }; item = ($item | ConvertFrom-Json) } |
  ConvertTo-Json -Depth 6 -Compress | Set-Content -Encoding ascii preview_personalizado.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/importado_obj_1_Body21/preview -H "Content-Type: application/json" --data-binary "@preview_personalizado.json"
```

- Na resposta do preview, confira `preview.vista3d`: `tipo` `"malha"`, `faces` com metadados
  (`indice`, `rotulo`, `normal`, `centro`, `area`) e `ids_faces` com o mesmo tamanho de `triangulos`
  (índice da face ou `-1`). No exemplo, os triângulos da base/topo planos recebem `0`/`1` e os demais
  ficam `-1`; `info` deve mostrar `Face selecionada` para as faces 1 e 2 e `logo (rente)` para a logo;
  `verso` é o render por baixo mostrando o inlay. Para gerar com personalização, use o mesmo objeto
  `item` dentro de `itens` (e `indice` opcional para gerar só um item). Sem `"perfil"` a API usa o padrão
  `"abs_normal"` (ABS — Normal, template da K2 Pro com regras do contexto e peça centralizada na mesa);
  para escolher outro combo, acrescente `perfil = "pla_rapido"` (etc.) ou `"limpo"` (interno, sem
  configurações de impressão) ao corpo:

```powershell
@{ parametros = @{ escala = 100; relevo_mm = 0.6; vazado_profundidade_mm = 0.8; resolucao_relevo_px_por_mm = 6 };
   itens = @($item | ConvertFrom-Json); indice = 0; perfil = "pla_rapido" } |
  ConvertTo-Json -Depth 6 -Compress | Set-Content -Encoding ascii gerar_personalizado.json
curl.exe -s -X POST http://127.0.0.1:8765/api/modelos/importado_obj_1_Body21/gerar -H "Content-Type: application/json" --data-binary "@gerar_personalizado.json"
# resposta: {"ok": true, "perfil": "pla_rapido", "perfil_nome": "PLA — Rápido",
#            "resultados": [{"arquivo": "...", "perfil": "pla_rapido", ...}], "erros": []}
# perfis antigos (k2pro_abs_v1/v2) ou inexistentes -> HTTP 400 "Perfil de impressão inválido: ..."
```

- Sem `nome_mm`/`logo_mm`/`qr_mm`, o código usa os defaults da face de cada elemento. Item mínimo (só
  para exemplo; `superficie_*` ausente cai no fallback `superficie`/`"0"`):
  `{"parametros":{"escala":100,"relevo_mm":0.6,"resolucao_relevo_px_por_mm":6},"itens":[{"nome":"Teste","superficie_nome":"0","incluir_nome":true,"texto_nome":"Ana","superficie_logo":"1","incluir_logo":true,"logo":"logos/maroquio.svg","superficie_qr":"0","incluir_qr":true,"qr":"https://exemplo.com"}]}`.
  Na geração, o relevo saliente e os prismas do inlay (base da logo) saem pintados `"8"` (filamento 2)
  e o restante `"4"`; não há mais o aviso genérico de corpos separados (permanecem os avisos de elemento
  fora da face/cobertura e os erros de falha booleana).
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
    não é furada, QR intacto) e aparece em cinza sutil no Verso/textura da base; `info` mostra `(vazado
    0,8 mm — rebaixo)`. Erro claro se a espessura não comportar 0,2 mm de rebaixo + 0,4 mm de parede.
- **Perfis de impressão e ZIP via API**:

```powershell
curl.exe -s http://127.0.0.1:8765/api/perfis
# esperado: {"ok": true, "padrao": "abs_normal", "materiais": [{"id": "abs", "nome": "ABS", ...}, ...],
#            "qualidades": [{"id": "rapido", "nome": "Rápido", ...}, ...],
#            "perfis": [{"id": "abs_rapido", "nome": "ABS — Rápido", "material": "abs", "qualidade": "rapido", ...}, ...]}
# (9 combos; "limpo" não é listado)
# perfil antigo/inválido no gerar -> HTTP 400 {"ok": false, "erro": "Perfil de impressão inválido: ..."}
'{"arquivos":["modelo_obj_1_Body21_Teste.3mf"]}' | Out-File -Encoding ascii zip.json
curl.exe -s -o arquivos.zip -X POST http://127.0.0.1:8765/api/zip -H "Content-Type: application/json" --data-binary "@zip.json"
# esperado: HTTP 200 application/zip, Content-Disposition attachment; filename="arquivos.zip"
# lista vazia, nome com caminho ("../x.3mf") ou sem nenhum arquivo existente em saida/ -> HTTP 400 com "erro"
```

  Para conferir se o 3MF saiu limpo ou com perfil: o limpo tem só `[Content_Types].xml`, `_rels/.rels`
  e `3D/3dmodel.model` (sem `Metadata/project_settings.config`, transform identidade); o com perfil contém
  os arquivos do template/`base.3mf` e `Metadata/project_settings.config` com base+material+qualidade+regras
  aplicadas e o `<build><item>` do `3dmodel.model` com o transform que centraliza a peça na mesa (lido de
  `printable_area`/`printable_height`). O template final fica em `saida/.cache_perfis/<sha1>.3mf`.
  Itens do mesmo modelo podem gerar templates diferentes (o contexto muda por item, ex.: multicor ×
  monocor); o plugin recebe o caminho do template final de cada item.
- **Fallback de item antigo**: um item com apenas o campo único `superficie` (schema ≤ 3) continua
  funcionando — os três elementos usam essa face quando a chave nova falta. Para testar:
  `{"parametros":{"escala":100},"item":{"superficie":"1","incluir_logo":true,"logo":"logos/maroquio.svg","incluir_qr":true,"qr":"https://exemplo.com"}}`
  aplica logo e QR na Face 2 (`base (-Z)`), ambos como inlay; equivale a preencher os três
  `superficie_*` com `"1"`.
- **Exclusão via API** — use apenas em um modelo de teste (a chamada apaga `modelos/<id>/` de verdade):

```powershell
curl.exe -s -X DELETE http://127.0.0.1:8765/api/modelos/importado_minha_peca
# esperado: {"ok": true, "id": "importado_minha_peca"}
curl.exe -s -X DELETE http://127.0.0.1:8765/api/modelos/chaveiro_qr
# esperado: HTTP 400 {"ok": false, "erro": "O modelo base Chaveiro QR não pode ser excluído."}
curl.exe -s -X DELETE http://127.0.0.1:8765/api/modelos/nao_existe
# esperado: HTTP 404 {"ok": false, "erro": "Modelo não encontrado."}
```

- Esses comandos gravam `importar.json`, `preview.json`, `gerar.json`, `preview_personalizado.json`,
  `gerar_personalizado.json`, `zip.json` (e `arquivos.zip`) na raiz (apague depois), criam uma pasta em
  `modelos/` e `.3mf` em `saida/`. Para desfazer um teste de importação, use o botão **Excluir modelo**
  ou apague a pasta `modelos/importado_<slug>/` (ou chame o DELETE acima).
- Teste direto do núcleo (sem servidor e sem gravar nada):

```powershell
python -c "from nucleo import modelos as reg; m=reg.obter_manifesto('importado_obj_1_Body21'); p=reg.carregar_plugin(manifest=m); item={'superficie_nome':'0','incluir_nome':True,'texto_nome':'Ana','nome_mm':10,'superficie_logo':'1','incluir_logo':True,'logo':'logos/maroquio.svg','logo_mm':25,'superficie_qr':'0','incluir_qr':True,'qr':'https://exemplo.com','qr_mm':40}; r=p.visualizar({'escala':100,'relevo_mm':0.6,'resolucao_relevo_px_por_mm':6}, item); v=r['vista3d']; print(v['tipo'], len(v['triangulos']), len(v['ids_faces']), len(v['faces']), sorted(set(v['ids_faces']))[:5]); print(r['info']); print(r['avisos']); print('verso:', r['verso'] is not None)"
python -c "from nucleo import modelos as reg; m=reg.obter_manifesto('importado_obj_1_Body21'); p=reg.carregar_plugin(manifest=m); r=p.visualizar({'escala':100}, {}); v=r['vista3d']; print(v['tipo'], len(v['triangulos']), len(v['ids_faces']), len(v['faces']), r['info'], r['avisos'])"
python -c "from nucleo import modelos as reg; m=reg.obter_manifesto('importado_obj_1_Body21'); p=reg.carregar_plugin(manifest=m); r=p.visualizar({'escala':100}, {'superficie':'1','incluir_logo':True,'logo':'logos/maroquio.svg','incluir_qr':True,'qr':'https://exemplo.com'}); print([x for x in r['info'] if 'Face' in x or 'Personaliza' in x], r['avisos'])"
```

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
  fatiador). **Não há mais** a comparação da contagem de corpos com a base nem o antigo aviso genérico
  `A união gerou N corpos separados; ...`; a geração atual não o emite. Malhas
  abertas/auto-intersectadas podem falhar (`ValueError("Não foi possível unir o relevo à peça: ...")`,
  `ValueError("Não foi possível vazar o recorte vazado na peça: ...")` ou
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
  `frente`/`verso` dependem de matplotlib (podem vir `None` sem quebrar a geração);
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
   `"licenca"`/`"fonte_url"` se ainda não tiver. Mantenha `template`, `prefixo_arquivo` e as capacidades
   (`schema_modelo`, `motor`, `layout`) — ou ajuste com critério (ex.: `motor: "placa"`, `layout: "fixo"`
   para um plugin extrudado). Opcionalmente defina `miniatura` (URL).
3. Substitua o `gerador.py` wrapper por um plugin completo (contrato da seção 4):
   - carregue `base.stl` com `trimesh.load(os.path.join(AQUI, "base.stl"), file_type="stl")` (use cache
     por processo, como em `nucleo/importado.py`); se quiser manter o parâmetro `escala`, aplique
     `malha.apply_scale(escala/100.0)` e renormalize X/Y/z;
   - aplique as personalizações: boleanos com `trimesh` + `manifold3d` (gravar texto/logo em relevo,
     cortar furos/vazados, fazer rebaixos) e/ou pinte faces montando `paint` (`"4"` filamento 1, `"8"` filamento
     2) por triângulo — por exemplo, classificando faces por posição (topo em `z` alto, dentro de uma
     região etc.) ou usando máscaras de `nucleo.imagem` (texto/logo/QR) para decidir quais faces recebem
     `"8"`; para peças planas, a abordagem de placa da seção 9 (`malha_extrusada`) também pode ser
     reutilizada; se quiser manter o relevo de nome/logo/QR e só acrescentar outra lógica, dá para
     reaproveitar `nucleo.relevo.detectar_faces_planas`/`construir_relevo` como referência (o
     `nucleo/importado.py` já faz união/diferença de salientes, vazados e inlays, concatenação e pintura
     por cima deles);
   - garanta a malha final em mm, centralizada em X/Y e com base em z=0, e grave com
     `tresmf.escrever_3mf_generico(destino, V, T, paint, caminho_template, nome_objeto=...)`;
   - no `visualizar`, devolva `vista3d` tipo `"malha"` com `cores` coerentes com `paint` (lembre da
     conversão Y-up `(x, z, -y)` usada pelo frontend; `nucleo/importado.py` mostra um exemplo pronto) e
     `frente`/`verso` próprios ou `None`.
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

Exemplo para declarar escolha de fonte e acabamento no `modelo.json`:

```json
{
  "campos": [
    {"id": "acabamento_nome", "rotulo": "Acabamento do nome", "tipo": "select", "grupo": "Acabamento",
     "opcoes": [
       {"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
       {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}
     ],
     "ajuda": "Vazado faz um rebaixo raso na face (não é furo passante)...",
     "padrao": "filamento"},
    {"id": "acabamento_logo", "rotulo": "Acabamento da logo", "tipo": "select", "grupo": "Acabamento",
     "opcoes": [
       {"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
       {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}
     ],
     "ajuda": "Vazado faz um rebaixo raso na face (não é furo passante)...",
     "padrao": "filamento"}
  ],
  "parametros": [
    {"id": "fonte", "rotulo": "Fonte do texto", "tipo": "fonte", "padrao": ""},
    {"id": "vazado_profundidade_mm", "rotulo": "Profundidade do vazado (mm)", "tipo": "numero",
     "min": 0.2, "max": 5, "passo": 0.1, "padrao": 0.8}
  ]
}
```

- **Texto / nome**: `f = imagem.carregar_fonte({"fonte": cfg.get("fonte")}, int(round(tam_mm*res)), avisos)`
  (usa a resolução segura de `nucleo.fontes`: `""`/`auto` = fonte automática; só aceita `fontes/`,
  diretórios do sistema/override; registra aviso e cai para a fonte padrão/Pillow se faltar),
  `linhas = imagem.quebrar_linhas_nome(texto, f, largura_max_px)` (respeita `\n` e quebra nos espaços),
  desenhe com `PIL.ImageDraw` em imagem `"L"` e converta `np.array(img) > 128`. Centralize com
  `anchor="mm"`. Avise se alguma linha ou o bloco sair da placa.
- **Escolha de fonte (`tipo: "fonte"`)**: declare no manifesto `{"id": "fonte", "rotulo": "Fonte do texto",
  "tipo": "fonte", "padrao": ""}` (em `parametros` ou `campos`); o frontend renderiza um `<select>` com
  `GET /api/fontes`, opção provisória para valor fora da lista e fallback para texto se o endpoint falhar.
  No plugin, leia `parametros.get("fonte")` (ou `item.get("fonte")`) e passe para
  `imagem.carregar_fonte({"fonte": valor}, tam_px, avisos)`; não abra `ImageFont.truetype(caminho)` direto
  com caminho arbitrário.
- **Logo SVG/PNG**: resolva o caminho com `caminhos.caminho_logo(item["logo"], raiz=RAIZ)` (retorna `""`
  se estiver fora de `logos/`) e então `imagem.mascara_logo(caminho, w_px, h_px)` (escolhe por extensão) →
  `imagem.svg_mask` ou `imagem.png_mask`. Limitações: SVG suporta `path/rect/circle/ellipse/polygon/
  polyline` agrupados, `fill` (atributo/estilo) e `transform`; **não** aplica `clip-path`, `mask`,
  gradientes (viram preto), `stroke`, `<text>`/`<image>` nem `use`/`symbol`. PNG: se houver transparência,
  usa a silhueta (`alpha > 128`, qualquer cor); se for opaco, usa pixels escuros (`média RGB < 150`).
  Sempre trate `m.any() == False` (logo vazia/invisível) e arquivo inexistente com aviso e geração sem logo.
- **QR Code**: `qr = imagem.qr_matrix(texto)` (matriz booleana, correção M, sem borda); amplie com
  `np.kron(qr, np.ones((lado, lado), bool))` e cole com `inteiro, n = imagem.colar(destino, patch, ox, oy)`.
  `inteiro=False` indica que parte saiu do canvas. Um módulo inteiro em pixels evita QR borrado; se quiser
  alinhamento perfeito ao grid, use `lado` inteiro e `ox/oy` inteiros.
- **Furos**: monte o contorno externo e os furos como polígonos em mm (y do topo) e teste com
  `matplotlib.path.Path(...).contains_points` sobre os centros dos pixels: `placa = dentro & ~furo`.
  Cuidado: `Path(pontos, closed=True)` descarta o último vértice (usa-o como marcador de fechamento);
  repita o primeiro ponto no fim (`np.vstack([poly, poly[:1]])`) ou o polígono perde um lado.
  Passe `hole` (ou lista) para `_mask` e para `malha_extrusada`/`escrever_3mf` para que a borda seja
  projetada no círculo real. Mantenha o furo afastado das bordas (parede mínima). Em malhas arbitrárias,
  faça a diferença booleana com `trimesh` + `manifold3d` antes de exportar.
- **Acabamento vazado (rebaixo raso)**: declare os campos de item
  `{"id": "acabamento_nome", "rotulo": "Acabamento do nome", "tipo": "select", "grupo": "Acabamento",
  "opcoes": [{"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
  {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"}], "padrao": "filamento"}` (e o equivalente
  `acabamento_logo`), mais o parâmetro global `vazado_profundidade_mm` ("Profundidade do vazado (mm)",
  padrão 0,8, mínimo 0,2, passo 0,1). Normalize o valor de forma tolerante (`"vazado"`/`"vazada"` sem
  caixa/acentos; qualquer outro valor = `"filamento"`). Calcule a profundidade efetiva limitada pela
  espessura para manter parede mínima de 0,4 mm (`min(solicitada, espessura_local - 0,4)`; avise se
  limitada e levante `ValueError` se `espessura_local - 0,4 < 0,2`). Em **placa**, use uma máscara
  `rebaixo` na face de baixo (mesmo espaço/espelhamento de `base`, sem pintar `"8"` nem furar a placa),
  gere a malha com `malha_extrusada(..., rebaixo_base=rebaixo & placa, profundidade_rebaixo=...)` ou
  `tresmf.escrever_3mf(..., rebaixo_base=..., profundidade_rebaixo=...)` (3 níveis de Z, paredes internas,
  watertight) e passe `rebaixo=` ao `preview.preview_verso`/`preview.textura_base_data_url` (cinza
  sutil). Em **malha**, gere um prisma fechado raso (0,5 mm para fora da face + profundidade efetiva para
  dentro, sem atravessar; `relevo._parte_vazada(..., profundidade_mm=...)`) e aplique
  `trimesh.boolean.difference([...], engine="manifold")`; no preview, use o mesmo corte com fallback
  seguro (sem rebaixo) se a operação falhar. **Não existe opção passante.**
- **Duas cores (2 filamentos)**: no padrão de placa, passe máscaras `topo`/`base` (pintam `"8"`); o resto
  recebe `"4"` automaticamente. No `vista3d` tipo `"placa"`, as texturas RGBA codificam as mesmas máscaras.
  Em malha arbitrária, monte `paint` com `"4"`/`"8"` por triângulo e `cores` coerentes no preview. No fluxo
  automático, `nucleo/importado._pintar_relevo(V, F, partes)` faz isso para os relevos salientes: começa
  tudo em `"4"`, pula partes `modo == "inlay"` e `modo == "vazado"` e marca `"8"` nos triângulos de cada
  saliente cujo centroide cai entre `t = 0,005` e `h + 0,05` mm da face e numa célula preenchida do
  footprint. Os prismas de inlay são concatenados depois e recebem `"8"` em todos os seus triângulos; os
  vazados (rebaixo raso) são subtraídos por `boolean.difference`, não ficam pintados e não atravessam a
  peça.
- **Escala / posição**: parâmetros em mm convertidos para pixels com `res` (`px = round(mm * res)`).
  Reduza com `>= 1 px` (`max(1, ...)`) para não sumir. Cuidado com arredondamentos: o tamanho efetivo em
  mm é `px / res`. Alinhe elementos ao pixel (não ao subpixel) para evitar serrilhado; para texto,
  aumente a resolução (`10 px/mm`) ou o tamanho da fonte.
- **Resolução**: `res` maior = mais detalhe e arquivo maior (o chaveiro a 8 px/mm tem ~462 mil triângulos e
  ~3,7 MB no perfil v2; o manifesto usa 8 px/mm como padrão, o estado local pode estar em 10 px/mm, e a
  6 px/mm o arquivo cai bastante). Ofereça um `select` de resolução como no `chaveiro_qr`. Evite resoluções
  que gerem malhas gigantes (ex.: > 1–2 milhões de triângulos) sem avisar.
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
      (`"fixo"`/`"flexivel"`); `miniatura`, se usada, é uma URL válida com fallback para o ícone.
- [ ] `campos`/`parametros` têm `id`s únicos, rótulos claros e tipos suportados; obrigatórios marcados.
- [ ] Estado salvo no formato canônico `{"parametros": {...}, "itens": [...]}` em
      `modelos/<id>/dados.json` (ou caminho relativo de `estado`, sempre dentro da pasta do modelo);
      gravação atômica e lock; o `chaveiro_qr` não usa mais `variantes.json` (backup em
      `variantes_backup_v1.json`), converte estado legado automaticamente e funciona sem `dados.json`
      graças a `parametros_padrao` (22 parâmetros, incluindo `vazado_profundidade_mm: 0.8`); defaults
      ausentes do manifesto são mesclados em memória por `carregar_estado` sem sobrescrever valores salvos;
      `modelos/*/dados.json` e `modelos/importado_*` não são versionados.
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
- [ ] Perfis: `GET /api/perfis` devolve `padrao: "abs_normal"`, `materiais`, `qualidades` e os 9 combos
      `material_qualidade` (sem `limpo`); `perfis/k2pro/base.3mf`, `perfis/materiais/*.json`,
      `perfis/qualidades/*.json` e `perfis/regras.json` válidos; novo material/qualidade em JSON aparece
      sem mudar código; cache em `cfg.perfis_cache_dir` (`saida/.cache_perfis/<sha1>.3mf`) invalida quando
      o conteúdo muda; `gerar` pela API sem `perfil` usa `abs_normal`, com combo válido aplica
      base→material→qualidade→regras pelo contexto da peça, com perfil antigo/inválido retorna HTTP 400; a
      resposta traz `perfil`/`perfil_nome` e cada resultado traz `perfil`.
- [ ] Interface: os seletores "Material" e "Qualidade" aparecem na área de geração (padrão ABS — Normal,
      persistido em `localStorage` como `${material}_${qualidade}`, fallback `limpo` com aviso se a API
      falhar), a descrição do combo aparece, os resultados mostram o perfil usado e o botão "Baixar todos
      (.zip)" chama `POST /api/zip` e baixa um ZIP válido com os `.3mf` gerados.
- [ ] `vista3d` coerente com o 3MF (dimensões, furos, cores, orientação); `frente`/`verso` legíveis.
- [ ] Texturas transparentes fora da silhueta e no tamanho exato da placa; base espelhada como impressa.
- [ ] Logo/QR/texto fora da placa geram aviso (e não corte silencioso).
- [ ] (Se importado automaticamente) `modelos/importado_<slug>/` contém `base.stl`, `modelo.json`,
      `dados.json` e `gerador.py`; `id` igual ao nome da pasta; `estado` aponta para
      `modelos/<id>/dados.json`; `base.stl` está em mm, centrado em X/Y e com base em z=0.
- [ ] (Se importado) `modelo.json` tem `tipo_peca: "importado"`, **sem `template`**, `"schema_importado": 6`,
      **22 campos** agrupados (`Peça`, `Nome`, `Logo`, `QR Code`) — sem `superficie` único, com
      `superficie_nome`, `superficie_logo` e `superficie_qr` no início de cada grupo de personalização,
      cada um listando as faces detectadas (ou a opção automática se não houver face plana), mais
      `acabamento_nome`/`acabamento_logo` (`select` `filamento`/`vazado`, opção vazada rotulada "Vazado
      (rebaixo raso)", padrão `filamento`) e `nome_mm` com rótulo "Tamanho do texto (mm)" — e
      `parametros` com `escala`, `relevo_mm`, **`vazado_profundidade_mm`** (padrão 0,8, mínimo 0,2),
      `fonte` (**tipo `"fonte"`**, padrão `""` = automático) e `resolucao_relevo_px_por_mm`; `dados.json`
      tem os três checkboxes `false`, os três `superficie_*` em `"0"`, `acabamento_*` `"filamento"`,
      `vazado_profundidade_mm: 0.8` e defaults coerentes com a primeira face (itens migrados podem manter
      `superficie` e valores antigos de `fonte`; estados sem `vazado_profundidade_mm` recebem 0,8 em
      memória).
- [ ] (Se importado) `modelo.json` também declara `schema_modelo: 1`, `motor: "malha"`,
      `layout: "flexivel"`; os campos dos grupos `Nome`/`Logo`/`QR Code` são condicionais no frontend:
      com `incluir_*` desmarcado, os demais campos do grupo ficam ocultos (título e checkbox visíveis,
      valores preservados) e aparecem ao marcar. Preview 3D (`vista3d` tipo `"malha"` com `faces`
      `{indice, rotulo, normal, centro, area}` e `ids_faces` do tamanho de `triangulos`), `frente` e
      `verso` (render por baixo, `azim=122`, `elev=-32`), escala e geração funcionam; `avisos` de
      unidade/escala/malha aberta/migração são compreensíveis. Sem personalização, o arquivo gerado usa
      a malha completa, o perfil escolhido (padrão `abs_normal`; `limpo` interno também aceito) e todas
      as faces em `"4"` (filamento 1).
- [ ] (Se importado, com personalização) `incluir_nome`/`incluir_logo`/`incluir_qr` aplicam cada elemento
      na face do seu seletor (`superficie_nome`/`superficie_logo`/`superficie_qr`), com fallback para
      item antigo com só `superficie`; salientes saem fechados/embutidos 0,08 mm e unidos à base; em face
      virada para baixo (ex.: base `-Z`) o elemento vira inlay rente (bolsão por diferença booleana com
      profundidade `max(relevo_mm, 0,40)`, prismas preenchidos e todos em `"8"`; base em `"4"`) e o
      resultado mantém z >= 0. Avisos de elemento fora da face (citando a face) aparecem quando aplicável;
      **não** há mais o aviso genérico de corpos separados. O preview mostra relevo/inlay em `#243447`
      (inlay deslocado 0,02 mm), o verso renderizado e o destaque translúcido das faces atuais.
- [ ] (Se importado, com acabamento vazado) `acabamento_nome`/`acabamento_logo: "vazado"` gera um
      cortador **raso** (0,5 mm para fora da face + `profundidade_efetiva` para dentro, sem atravessar;
      padrão 0,8 mm, mínimo 0,2, limitado por `espessura_local - 0,4` com aviso; erro claro se a espessura
      não permitir) e `boolean.difference` na geração; a malha final não tem pintura `"8"` no rebaixo; o
      preview 3D mostra o rebaixo (ou ignora com aviso no console se a operação falhar); `info`/resumo
      mostram `(vazado 0,8 mm)`; QR Code nunca vira vazado; com `"filamento"` (padrão) o comportamento
      antigo (saliente/inlay) permanece. Migrações 4→5 e 5→6 preservam `dados.json` e ajustam só o
      manifesto (acabamentos/fonte e `vazado_profundidade_mm`).
- [ ] (Se importado, interação 3D) Na aba 3D, a barra mostra só os destinos com campo `superficie_*`
      (Nome azul, Logo violeta, QR âmbar) e o botão "Selecionar face"; o modo padrão é girar e clicar
      nunca altera a face. Só no modo "Selecionando face (Esc cancela)" (aria-pressed, cursor crosshair,
      dica contextual) um clique sem arrastar (>3 px), <350 ms, sem segundo ponteiro/botão e sem mudança
      de ângulos/distância do OrbitControls aplica a face ao destino ativo (persistido em `localStorage`),
      atualiza o seletor, salva e atualiza o preview; ao aplicar volta ao modo girar; clique em região sem
      face (`-1`) não altera e mantém o modo ativo; `Esc` cancela; o modo é resetado ao trocar de aba,
      item, modelo, cena ou overlay; arrastar continua girando; `chaveiro_qr` (vista `"placa"`) não mostra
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
      pasta do modelo, limite de logo 10 MB; `python -m pytest` (114 passam, 1 skip no Windows) e
      `python -m ruff check .` passam.
- [ ] `perfis/k2pro/base.3mf`, `perfis/materiais/*.json`, `perfis/qualidades/*.json`, `perfis/regras.json`,
      `app.py`, `nucleo/` e outros modelos intactos (nada de `k2pro_abs_v1/v2`, `template*.3mf` ou
      `perfis/<id>/perfil.json`); `chaveiro_qr` sem regressão; cache gravado só em `saida/.cache_perfis/`.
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

Para declarar acabamento vazado no esqueleto, acrescente ao manifesto os campos `select` (como no exemplo
da seção 7) e o parâmetro global `vazado_profundidade_mm` ("Profundidade do vazado (mm)", padrão 0,8,
mínimo 0,2, passo 0,1) e, em `_desenhar`, separe uma máscara `rebaixo` (nome/logo com acabamento
`vazado`, na face de baixo e espelhada junto com a base), sem pintar `"8"` e sem furar a placa; calcule a
profundidade efetiva limitada pela espessura (`min(solicitada, espessura - 0,4)`; avise se limitada e
levante `ValueError` se `espessura - 0,4 < 0,2`), chame
`tresmf.escrever_3mf(..., rebaixo_base=rebaixo & placa, profundidade_rebaixo=profundidade)` e passe
`rebaixo=` a `preview.preview_verso`/`preview.textura_base_data_url`. Em malha, use
`relevo._parte_vazada(..., profundidade_mm=...)` (prisma raso, sem atravessar) e
`trimesh.boolean.difference(..., engine="manifold")`. Não há opção passante.

Para um modelo baseado em malha (STL/OBJ/3MF), troque `_desenhar`/`escrever_3mf` por: carregar a malha base,
aplicar as personalizações (boleanos/cores), ajustar para mm, centralizar em X/Y com base em z = 0 e
chamar `tresmf.escrever_3mf_generico(destino, V, T, paint, caminho_template, nome_objeto=...)`; no
`visualizar`, devolva `vista3d` com `"tipo": "malha"` e `frente`/`verso` como `None` (ou renders próprios).
Se a malha base veio de uma importação automática, `modelos/importado_<slug>/base.stl` já está normalizado
nesse formato e pode ser reaproveitado diretamente (veja a seção 6.3 para o preview/geração genéricos e a
seção 6.6 para o passo a passo de conversão em modelo personalizado).

---

## 10. Solução de problemas comuns

| Sintoma | Causa provável / solução |
|---|---|
| `ImportError: Falta instalar qrcode` ou `RuntimeError: Falta instalar svg.path` | Rode `python -m pip install -r requirements.txt` (ou `python -m pip install qrcode svg.path`). Logo SVG exige `svg.path`; sem ele o PNG continua funcionando. |
| `ImportError` de `trimesh`, `manifold3d`, `lxml`, `networkx` ou `fast-simplification` | O projeto lista essas dependências em `requirements.txt` (necessárias para importação de STL/3MF, simplificação do preview, leitura de 3MF e boleanos). Rode `python -m pip install -r requirements.txt`. Para plugins próprios, trate ausência com `ValueError`/`ImportError` amigável ("instale com python -m pip install ..."). `cadquery`/`OCP` continuam opcionais só para STEP. |
| `POST /api/importar` → `Formato não suportado`, `Arquivo muito grande (maximo de 60 MB).` ou `Arquivo vazio`/`inválido` | A importação aceita só `.stl` e `.3mf`; o cliente recusa acima de 50 MB, o servidor acima de 60 MB e o corpo JSON acima de 90 MB. Confira extensão, tamanho e se o `conteudo` é base64/data URL válido (não vazio). Erros de malha (sem faces/vértices, corrompida, NaN/infinito) também voltam HTTP 400 com `erro`. |
| Modelo importado fica na escala errada ou "não está fechado (watertight)" | Esperado: a importação trata as coordenadas como mm e **não** redimensiona (só avisa se > 300 mm, < 5 mm, volume zero, unidade 3MF diferente de mm ou malha aberta). Ajuste `escala` (%) na interface ou trate a malha no `gerador.py` (boleanos/reparo); confira a peça no fatiador. |
| Preview de modelo importado falha com `Malha muito grande para pré-visualizar` | A simplificação para ~8000 triângulos falhou (normalmente falta `fast-simplification`) e a malha tem mais de 20000 triângulos. Rode `python -m pip install -r requirements.txt` ou use uma malha menor. A geração não é afetada pela simplificação. |
| Modelo importado não mostra nome/logo/QR ou não muda de cor | No schema 6, marque `incluir_nome`, `incluir_logo` e/ou `incluir_qr` no item (todos começam desligados) e escolha a face de cada um em `superficie_nome`, `superficie_logo` e `superficie_qr` (ou pelo modo “Selecionar face” na aba 3D). O relevo saliente e os prismas de inlay saem em `"8"` (filamento 2); a base em `"4"` (filamento 1); com `acabamento_nome`/`acabamento_logo: "vazado"` o nome/logo vira um **rebaixo raso** (profundidade `vazado_profundidade_mm`, padrão 0,8 mm, sem pintura nem furo passante). Se o manifesto ainda estiver em schema antigo, reinicie o `app.py` para migrar (ou apague e reimporte). Item antigo com só `superficie` usa fallback; para ir além (rebaixo manual em outras faces, outra cor, furos), converta conforme a seção 6.6. |
| Aviso "Elemento '...' pode ficar fora da face selecionada (Face ...)" | O tamanho/posição X/Y projetou o elemento para fora da área real da face do seletor daquele elemento (`superficie_nome`/`superficie_logo`/`superficie_qr`). Reduza `nome_mm`/`logo_mm`/`qr_mm`, ajuste `*_x`/`*_y` (0 = centro), escolha outra face no seletor do grupo ou aumente `relevo_mm`. Em faces côncavas/irregulares, teste no fatiador. |
| `ValueError: Não foi possível unir o relevo à peça: ...` / "A união do relevo com a peça não gerou uma malha válida." / `Não foi possível vazar o recorte vazado na peça: ...` / `Não foi possível rebaixar o relevo (inlay) na peça: ...` / "O rebaixo do relevo (inlay) não gerou uma malha válida." | A união (salientes) ou a diferença (vazados/inlays) booleana com `manifold3d` falhou — malha base aberta/auto-intersectada, relevo/inlay/cortador fora da superfície ou `manifold3d` ausente. Instale `manifold3d` (`requirements.txt`), teste a base sem personalização (se falhar, repare a malha), reposicione/reduza o elemento, escolha outra face no seletor do grupo ou use o modelo em outra escala. No preview 3D o corte vazado que falha é ignorado com `AVISO: recorte vazado ignorado no preview (...)`. |
| 3MF gerado saiu sem perfil de impressão ou sem configurações do fatiador | Esperado apenas no perfil interno `limpo` (não listado; 3MF só com geometria/`paint_color`/OPC básico, sem `Metadata/project_settings.config`, transform identidade). O padrão é `abs_normal` (ABS — Normal): escolha Material e Qualidade na interface, envie `"perfil": "pla_rapido"` (etc.) no corpo de `/gerar` ou use `python gerar_chaveiro.py --perfil pla_rapido`. Os combos disponíveis vêm de `GET /api/perfis` (`perfis/materiais/*.json` × `perfis/qualidades/*.json`, 9 perfis). O `.3mf` sai pronto para abrir no Creality Print 07.03.03.6461; não há G-code. |
| `Perfil de impressão inválido: ...` (HTTP 400) | O `id` no campo `perfil` (ou em `--perfil`) não existe no catálogo ou é um perfil antigo (`k2pro_abs_v1`, `k2pro_abs_v2`). Use um dos 9 combos `material_qualidade` retornados por `GET /api/perfis` (ex.: `abs_normal`, `petg_rapido`, `pla_qualidade`) ou o interno `limpo`. Para material/qualidade novos, crie `perfis/materiais/<id>.json` ou `perfis/qualidades/<id>.json` (id válido igual ao nome do arquivo, `nome`, `descricao`, `ordem`, `ajustes` objeto) e rode/recarregue o app; para regras, edite `perfis/regras.json`. Se um JSON de material/qualidade estiver inválido, ele é ignorado com AVISO no console (veja o log). |
| `Baixar todos (.zip)` falha ou ZIP vazio | `POST /api/zip` só inclui arquivos existentes em `saida/` cujos nomes sejam basename simples (sem `/`, `\`, `..` etc.); nomes inválidos dão HTTP 400 `Nome de arquivo invalido: ...`, e se nenhum existir dá `Nenhum arquivo encontrado na pasta de saida.`. Gere os `.3mf` primeiro (o botão usa os arquivos do resultado atual) e confira se não foram apagados/movidos. A resposta é `application/zip` com `arquivos.zip`; a interface salva como `chaveiros.zip`. |
| Campos de um grupo Nome/Logo/QR Code ficaram ocultos no formulário | Nos importados, os campos dependentes do grupo ficam ocultos enquanto o checkbox `incluir_nome`/`incluir_logo`/`incluir_qr` do grupo está desmarcado (o título e o checkbox continuam visíveis). Marque o checkbox para mostrar; os valores já preenchidos são preservados (`eControleInclusao`/`gruposCondicionais` em `web/js/modelo.js`; `atualizarCamposCondicionaisFormulario` em `web/js/componentes/itens.js`). O `chaveiro_qr` não tem esses checkboxes e o mecanismo vale para qualquer checkbox `incluir_*` do mesmo grupo. |
| Miniatura não aparece no cartão da galeria | O campo opcional `miniatura` do `modelo.json` é uma URL; o frontend só usa URLs aceitas por `urlSegura` e cai no `icone` se a imagem falhar ao carregar. Confira o valor retornado em `GET /api/modelos` (`miniatura`), use uma URL acessível (ex.: `/logos/foo.png`) e lembre que `listar_manifestos` não cria miniaturas automaticamente. |
| `variantes.json` não existe mais / estado antigo do chaveiro | O estado canônico agora é `modelos/chaveiro_qr/dados.json` (`{"parametros": {...}, "itens": [...]}`); o antigo `variantes.json` virou o backup exato `variantes_backup_v1.json`. Se `dados.json` faltar, `nucleo.modelos.carregar_estado` procura o backup/legado, converte o formato plano (`variantes`) e grava o canônico automaticamente. Não edite `variantes_backup_v1.json` esperando mudar o estado ativo. |
| `python gerar_chaveiro.py` gera 3MF sem perfil | O padrão do CLI é `abs_normal` (ABS — Normal); se saiu sem configurações, verifique se foi passado `--perfil limpo` (interno). Use `--perfil petg_rapido`/`pla_qualidade` etc. para outro combo. O script imprime `Perfil de impressao: <id> - <nome>` e lê os itens de `modelos/chaveiro_qr/dados.json` (se o arquivo não existir, o chaveiro usa `parametros_padrao`, mas não há itens para gerar; salve itens pela interface ou crie o JSON). |
| Geração de modelo importado personalizado demora alguns segundos | Esperado: união dos salientes e/ou diferença dos vazados/inlays booleana é feita na malha completa, sem simplificação, na resolução do relevo; inlays ainda concatenam os prismas e vazados fazem a diferença do cortador. Reduza `resolucao_relevo_px_por_mm` (4), a `escala`, o tamanho dos elementos ou a quantidade de elementos para acelerar. |
| `DELETE /api/modelos/chaveiro_qr` retorna 400 ou botão Excluir desabilitado | Comportamento esperado: `chaveiro_qr` é o modelo base e não pode ser excluído (`O modelo base Chaveiro QR não pode ser excluído.`). Qualquer modelo com `"protegido": true` no manifesto retorna 400 `Este modelo é protegido e não pode ser excluído.`; para remover outros modelos, use o botão **Excluir modelo** ou o DELETE; id inexistente retorna 404. |
| Manifesto importado foi sobrescrito/migrado ao iniciar o `app.py` | `schema_importado` estava ausente/abaixo de 6. Para schemas 0–3, `atualizar_modelos_importados()` recalcula `campos`/`parametros` no formato atual, garante `schema_modelo: 1`/`motor: "malha"`/`layout: "flexivel"` e reescreve `dados.json` (schema 3→4 preserva valores e cria `superficie_nome`/`logo`/`qr` herdando `superficie`; a chave antiga pode permanecer). Para schema 4, apenas o manifesto é ajustado (ganha `acabamento_nome`/`acabamento_logo`, `fonte` vira tipo `"fonte"` com padrão `""` e `nome_mm` vira "Tamanho do texto (mm)"; `dados.json` fica intacto) e o schema vira 5; em seguida 5→6 acrescenta `vazado_profundidade_mm` e atualiza os textos dos acabamentos para rebaixo raso (também só no manifesto, `dados.json` intacto) e o schema vira 6. Se o schema já era 6 mas faltavam as capacidades, só os três campos de capacidade foram gravados. Se o modelo é manual com `base.stl`, mantenha `"schema_importado": 6` (ou renomeie o asset) para ser ignorado; se é importado, mantenha `schema_importado: 6` e personalize só os valores/limites que a migração não preserva. |
| Profundidade do vazado limitada ou erro de espessura insuficiente | O vazado é um rebaixo raso (não atravessa) e a profundidade efetiva é `min(solicitada, espessura_local - 0,4)`: se limitada, aparece aviso com o valor efetivo; se `espessura_local - 0,4 < 0,2 mm`, a geração levanta `ValueError` claro ("Espessura insuficiente na face para rebaixo vazado..." nos importados; "[rótulo] espessura insuficiente para rebaixo vazado..." no chaveiro). Aumente a espessura/escala, reduza `vazado_profundidade_mm` ou use acabamento `"filamento"`. Não existe opção passante. |
| Modelo importado sem opções de face (só "Superfície automática") | Nenhum grupo de faces coplanares conexas atingiu `max(2 mm², 0,15% da área total)`; a peça é curva/muito facetada ou pequena. O relevo não será aplicado (aviso no preview) e `faces`/`ids_faces` ficam vazios/`-1`, sem seleção no 3D. Aumente a escala, use face plana maior ou converta para plugin manual (seção 6.6). |
| Barra "Clique em uma face..." não aparece ou o clique no 3D não aplica a face | A seleção só existe em vista `"malha"` com `faces` e `ids_faces` não vazios e na aba 3D (o `chaveiro_qr`, vista `"placa"`, não tem barra). Confira se o manifesto tem os campos `superficie_*` e se o destino ativo (Nome/Logo/QR) é o desejado; clique sem arrastar (<= 5 px e < 400 ms — arrastar gira o OrbitControls). Região sem face (`ids_faces = -1`) mostra "Nenhuma face detectada neste ponto." e não altera; o mesmo valor já salvo só mostra o toast. Se a cena/preview ainda está atualizando, aguarde o novo preview. |
| Elemento na face de baixo/base ficou rebaixado (inlay) em vez de saliente | Comportamento esperado: quando o prisma saliente teria `z_min < -0,005 mm` (ex.: `base (-Z)` em z=0), o elemento vira inlay rente — bolsão por diferença booleana com profundidade `max(relevo_mm, 0,40 mm)` e prismas do padrão preenchidos/pintados `"8"`. A impressão fica com z >= 0; o preview afasta o inlay 0,02 mm só para exibição e o Verso (visto por baixo) mostra o padrão. Para um rebaixo manual em face não virada para baixo ou outra profundidade/cor, é preciso plugin manual (seção 6.6). |
| Nome/logo vazado ficou mais claro/rebaixado, mas não atravessou a peça | Comportamento esperado: `"vazado"` agora é um **rebaixo raso** (não é mais furo passante; não há opção passante). A profundidade vem de "Profundidade do vazado (mm)" (`vazado_profundidade_mm`, padrão 0,8 mm, mínimo 0,2, passo 0,1), limitada pela espessura para manter 0,4 mm de parede (aviso se limitada; erro claro se a espessura não permitir). No `chaveiro_qr` o rebaixo é na face de baixo (placa não é furada, QR no topo intacto; avisos indicam >60% da placa, fora da placa, ultrapassa/encosta borda/furo) e o Verso/textura da base mostram cinza sutil (`COR_REBAIXO`); `info` mostra `(vazado 0,8 mm — rebaixo)`. Nos importados, `_parte_vazada` gera um cortador raso (0,5 mm fora + profundidade efetiva dentro), `boolean.difference` e preview com fallback seguro (aviso no console se falhar); `info` mostra `(vazado 0,8 mm)`; o QR Code continua sempre saliente/inlay. Para voltar ao preenchimento colorido use `"filamento"` (padrão). |
| Clique no 3D não seleciona a face / seleção acidental ao girar | O modo padrão é **girar**: clicar/soltar nunca altera a face. Ative o botão **“Selecionar face”** na barra do 3D (passa a “Selecionando face (Esc cancela)”, `aria-pressed=true`, cursor `crosshair` e dica contextual) e clique sem arrastar (>3 px), com duração <350 ms, sem segundo ponteiro/botão e sem mudança de ângulos/distância do OrbitControls numa face detectada. Ao aplicar, o modo volta sozinho para girar; clique fora de face/em `-1` mantém o modo ativo e mostra "Nenhuma face detectada neste ponto."; `Esc` cancela; o modo é resetado ao trocar de aba, item, modelo, cena ou overlay. O `chaveiro_qr` (vista `"placa"`) não tem barra. |
| Campo `tipo: "fonte"` não lista fontes ou vira caixa de texto | A lista vem de `GET /api/fontes` (fontes `.ttf`/`.otf` em `fontes/`, diretórios do sistema e `CENTRO_MODELOS_FONTES_DIRS`). Se o endpoint falhar e o campo não tiver `opcoes`, o frontend usa um `<input type="text">` como fallback. Um valor salvo fora da lista aparece como `"Fonte atual (não instalada): ..."`; ao gerar, `resolver_fonte` rejeita caminhos externos e `carregar_fonte` usa a fonte padrão com aviso. Coloque fontes versionadas em `fontes/` (com licença) ou escolha uma `valor` retornada pela API. |
| `Template 3MF inválido...` ao gerar com perfil | O `3MF` base/gerado está corrompido/alterado ou não tem `3D/3dmodel.model` com blocos `<resources>`/`<build>` únicos e XML bem formado (ou `Metadata/project_settings.config` inválido no `base.3mf`). Verifique `perfis/k2pro/base.3mf`, `perfis/materiais/*.json`, `perfis/qualidades/*.json` e `perfis/regras.json` (erros de regras/config viram `Validacao` 400 com mensagem). Apague o cache `saida/.cache_perfis/` se suspeitar de arquivo corrompido; ele será regerado. O perfil interno `limpo` não usa template (`None`). |
| `Modelo é protegido` / não consigo excluir outro modelo | Além do `chaveiro_qr`, qualquer modelo com `"protegido": true` no `modelo.json` é bloqueado (HTTP 400). Remova a chave do manifesto se o modelo for seu e puder ser excluído. |
| `python -m pytest` ou `python -m ruff check .` falham / dependências de teste | Instale `python -m pip install -r requirements-dev.txt` (inclui runtime + pytest + ruff). A suíte atual tem **114 testes passando e 1 skip** (symlink no Windows); o CI roda em Ubuntu/Windows com Python 3.12/3.13. Se alterou `perfis/`, veja `tests/test_perfis_impressao.py`; para vazado/rebaixo, `tests/test_chaveiro_vazado.py`, `tests/test_importado_vazado.py` e `tests/test_malha_rebaixo.py`. |
| Item antigo com `superficie` única aplica os três elementos na mesma face | Esperado no fallback: se `superficie_nome`/`superficie_logo`/`superficie_qr` estiverem ausentes ou vazios, `relevo._valor_superficie` usa `item["superficie"]` (ou `"0"`). Após a migração 3→4 as chaves novas já vêm preenchidas com a face antiga; para separar, escolha outra face nos seletores de cada grupo ou clique no 3D. |
| `vista3d` sem `faces`/`ids_faces` ou com `ids_faces` cheio de `-1` | `faces` só é preenchido quando `detectar_faces_planas` encontra ao menos uma face plana acima do limiar; `ids_faces` fica `-1` em triângulos fora dos clusters (faces curvas, degraus, detalhes). Em vista `"placa"` esses metadados não existem. Verifique se o preview é de um modelo importado no schema 6 com `base.stl` válido e se a malha tem superfícies planas suficientes. |
| 3MF com configuração de outro perfil/regra ou cache antigo | O template final fica em `saida/.cache_perfis/<sha1>.3mf` e a chave inclui perfil + contexto canônico + hash do conteúdo de `base.3mf`, material, qualidade e regras; mudanças nos JSONs invalidam automaticamente. Confirme o `perfil` enviado em `/gerar`/CLI e o contexto da peça (`servicos.regras_impressao.contexto_peca`: `tipo_peca`, `multicor`, dimensões/esbeltez, overhang, contato na mesa). Para limpar, apague a pasta `saida/.cache_perfis/` com o app parado. |
| Item do mesmo modelo saiu com configuração diferente do outro | Esperado: o template é gerado **por item** conforme o contexto da peça (ex.: um item multicor usa torre de purga e outro monocor/vazado não; o brim muda com altura/esbeltez/contato). Cada resultado traz seu `perfil` e o plugin recebe o caminho do template final daquele item. |
| Modelo importado some ou dá erro de estado | Confira se a pasta continua em `modelos/importado_<slug>/` (ou com sufixo `_2`, `_3`), se `id` no `modelo.json` é igual ao nome da pasta e se `estado` é `"modelos/<id>/dados.json"`. Apagar a pasta (ou usar **Excluir modelo**/DELETE) remove o modelo da galeria. |
| Modelo não aparece na galeria | Não há `modelos/<id>/modelo.json`; JSON inválido (veja o AVISO no console do `app.py`); `id` com caractere inválido ou diferente do esperado; falta `gerador.py` (aí aparece, mas falha ao abrir). Reinicie/recarregue após criar. |
| `Plugin sem gerador.py` / `Modelo nao encontrado` | Confira o nome da pasta versus `id` e se `obter_manifesto` recebeu o id exato. |
| `KeyError` em `visualizar` ou `gerar` | Parâmetro não enviado (ex.: `cfg["largura"]`). Use `_cfg` com padrões (`cfg.get("largura", 40)`) e valide; `visualizar({}, {})` deve funcionar. |
| Item sem campo obrigatório | A interface só marca visualmente; o plugin precisa validar e levantar `ValueError("[rótulo] preencha o campo 'x'.")`. O `/gerar` devolve isso em `erros[]`. |
| Logo não aparece | Caminho deve ser `logos/<arquivo>` (ou relativo/absoluto dentro de `logos/`) e resolvido com `nucleo.caminhos.caminho_logo(logo, raiz=RAIZ)`; caminhos fora de `logos/` são rejeitados com aviso. Veja os AVISOS. SVG com `clip-path`/`mask`/gradiente/`stroke`/`<text>` pode sair vazio ou preto; PNG opaco claro não gera máscara (use PNG transparente). |
| `[WinError 3]`/arquivo não encontrado ao abrir asset | Caminho relativo errado. `RAIZ` correto = três `dirname` a partir de `gerador.py`, ou use `nucleo.modelos.RAIZ`. |
| Orientação Y invertida no preview 3D ou na malha | Nas máscaras e em `contorno`/`furos`, `y` cresce **para baixo** (a partir do topo). `malha_extrusada` já converte para Y para cima; se você montar `V` manualmente, inverta: `y_malha = H/2 - y_mm` (ou equivalente centralizado). |
| Textura 3D com fundo preto/opaco em vez de transparente | Não use `Image.new("RGB")` nem converta para RGB; use `preview.mascara_rgba`/`textura_*_data_url`, que deixam alpha 0 fora de `placa`. Garanta `textura_topo`/`textura_base` com exatamente `(H, W)` da placa. |
| Verso espelhado errado | `base` deve ficar espelhada no mundo (`base[:, ::-1]`); `preview_verso` desespelha para exibir; `textura_base` recebe `base` já espelhada. Não espelhe duas vezes. |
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
  dos inlays (`trimesh.boolean.difference(..., engine="manifold")`), inclusive no preview dos vazados. O
  aviso de corpos separados foi removido da geração (a contagem de corpos não é mais usada para avisar).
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
