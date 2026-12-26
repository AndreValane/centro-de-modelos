# Arquitetura

Documento técnico do **Centro de Modelos**: camadas, fluxo de uma requisição, contratos de plugin e manifesto, API HTTP, estado/cache, fontes, perfis automáticos de impressão, acabamento vazado (rebaixo raso), frontend modular, segurança local e testes. O guia detalhado de criação de modelos continua em [`../AGENTES.md`](../AGENTES.md).

## Visão geral

O Centro de Modelos é uma aplicação web **local** (single-user) executada por `python app.py`. O navegador carrega a interface estática modular de `web/` e conversa com a API JSON no mesmo host, por padrão em `http://127.0.0.1:8765`. Os `.3mf` gerados são gravados em `saida/`, e os templates finais de perfil (por perfil + contexto da peça) são cacheados em `saida/.cache_perfis/`. Não há fatiamento nem geração de G-code: o `.3mf` sai com configurações prontas para abrir no Creality Print 07.03.03.6461.

```text
web/ (index.html, style.css, app.js + js/ modular + Three.js local)
        │  fetch JSON (API) / download de arquivos
        ▼
servidor/  (Handler fino, roteador por tabela, rotas/ por domínio, respostas, erros)
        ▼
servicos/  (casos de uso: catálogo, estado, perfis, regras_impressao, geração,
            importação, logos, arquivos, fontes)
        ▼
nucleo/  +  modelos/<id>/gerador.py  (domínio, 3MF, malha, relevo, preview, plugins,
                                      perfis_impressao, importados)
        ▼
saida/*.3mf   saida/.cache_perfis/*.3mf   modelos/<id>/dados.json   logos/   fontes/
modelos/importado_<slug>/   perfis/{k2pro/base.3mf,materiais/*.json,qualidades/*.json,regras.json}
```

`app.py` é apenas a entrada da aplicação (~79 linhas): lê `--host`, `--port` e `--no-browser`, cria `Configuracao(raiz=AQUI)`, garante `logos/` e `saida/`, chama `servicos.importacao.atualizar_modelos_importados(cfg)` (que delega para `nucleo.importar.atualizar_modelos_importados`) e sobe o servidor com `servidor.http.criar_servidor(cfg, host, porta)`, tentando portas seguintes se a inicial estiver ocupada. Também reexporta alguns nomes antigos (`Handler`, `criar_servidor`, `Configuracao`, limites, `json_limpo`, `_slug_arquivo_logo`) por compatibilidade.

`gerar_chaveiro.py` é a CLI legada do chaveiro: resolve o perfil com `servicos.geracao.resolver_perfil` (padrão `abs_normal`, `--perfil limpo` ainda aceito) e gera os itens salvos com `servicos.geracao.gerar_do_estado`, sem duplicar regra de geração.

### Camadas

| Camada | Responsabilidade | Não deve |
|---|---|---|
| `servidor/` | Traduzir HTTP: roteamento por tabela, validação de `Host`/`Origin`/`Content-Type`, leitura/limite de corpo, respostas JSON/arquivo, arquivos estáticos, cabeçalhos de segurança, contenção de caminhos via serviços. | Conter regra de geração de 3MF, de perfis ou de negócio. |
| `servicos/` | Orquestrar casos de uso: listar/salvar estado, resolver perfil e gerar o template final por item, extrair o contexto da peça, chamar `visualizar`/`gerar`, calcular nomes únicos, importar STL/3MF, salvar logo, listar fontes, resolver estáticos/saída, montar ZIP em arquivo temporário, excluir modelo. | Falar HTTP diretamente (status, headers) ou abrir sockets. |
| `nucleo/` | Biblioteca compartilhada sem dependência de HTTP: constantes/erros/util/caminhos/cache, validação de manifesto, manifestos, perfis (fachada) e motor de perfis, plugins, estado atômico, fontes, 3MF, malha, imagem, preview, relevo, importação e plugin dos importados. | Conhecer rotas, `Configuracao` ou o frontend. |
| `modelos/<id>/` | Plugin do modelo: `modelo.json` (manifesto) + `gerador.py` (código) + assets opcionais e `dados.json` local. | Escolher perfil de impressão, gerar template por conta própria, salvar estado ou renomear arquivos. |
| `perfis/` | Dados de impressão: `k2pro/base.3mf` (3MF base da máquina, somente leitura), `materiais/*.json`, `qualidades/*.json` e `regras.json` (regras declarativas por contexto). | Ser modificado em tempo de execução (o cache fica em `saida/.cache_perfis/`). |
| `fontes/` | Pasta para fontes `.ttf`/`.otf` empacotadas (com licença); hoje contém apenas `README.md` e pode receber fontes redistribuíveis adicionais. A listagem de fontes (empacotadas + sistema/overrides) tem limite de 1000 entradas (`LIMITE_FONTES` em `nucleo/fontes.py`). | Conter fontes proprietárias sem permissão de redistribuição. |
| `web/` | Interface: galeria (com fotos 3D e drawer responsivo), formulário dinâmico, preview somente 3D com modo expandido e câmera persistente, seleção de face no modo explícito, tema claro/escuro, seletores Material × Qualidade, chamadas à API, persistência local de preferências. | Acessar o sistema de arquivos diretamente ou fazer `fetch` fora de `js/api.js`. |
| `tests/` | Testes automatizados com pytest (HTTP, serviços, núcleo, fontes, vazado/rebaixo, perfis/regras, plugins). | Depender de rede ou de caminhos absolutos da máquina. |

A direção das dependências é `servidor/` → `servicos/` → `nucleo/` → plugins em `modelos/`.

### Inventário de módulos

**`servidor/`**

- `http.py` — `Handler` enxuto, `Requisicao`, `ServidorCentro` (`ThreadingHTTPServer`), `criar_servidor`, `hosts_permitidos`. `_despachar` valida segurança, percorre `rotas.ROTAS` e envia a `Resposta`; `_enviar_resposta` adiciona `Cache-Control: no-store` e `X-Content-Type-Options: nosniff` e faz streaming de arquivos em blocos de 64 KB.
- `rotas/__init__.py` — monta a tabela central `ROTAS` a partir dos módulos de domínio (rotas de arquivos catch-all por último).
- `rotas/modelos.py`, `perfis.py`, `logos.py`, `importacao.py`, `fontes.py`, `arquivos.py` — views finas que convertem a `Requisicao` em chamadas aos serviços e devolvem `json_resposta`/`arquivo_resposta`/`Resposta`.
- `respostas.py` — `Resposta`, `json_bytes` (passa por `json_limpo`), `json_resposta`, `erro_resposta`, `arquivo_resposta`, `tipo_mime` (`text/javascript` → `application/javascript`).
- `erros.py` — `status_para_erro` e `resposta_erro` (mapeamento centralizado de exceções de domínio para HTTP/JSON).

**`servicos/`**

- `config.py` — `Configuracao` (dataclass `cfg`) com `raiz`, diretórios (`modelos_dir`, `perfis_dir`, `perfis_cache_dir`, `logos_dir`, `saida_dir`, `web_dir`, `fontes_dir`) derivados de `raiz` e normalizados (`perfis_cache_dir` padrão `<saida_dir>/.cache_perfis`), `fontes_dirs_sistema`/`fontes_dirs_override` (`None` = padrão do SO/env; lista, mesmo vazia, substitui) e limites `LIMITE_JSON = 90 MB`, `LIMITE_IMPORTACAO = 60 MB`, `LIMITE_LOGO = 10 MB`; `configuracao_padrao()`.
- `catalogo.py` — `listar_modelos` (remove chaves `_...`, carrega estado, captura erro por modelo), `obter_manifesto`, `excluir_modelo` (bloqueia `MODELO_BASE = "chaveiro_qr"` e manifesto com `protegido is True`, valida id/`safe_join`, apaga sob lock do modelo, invalida caches de plugins e de malhas).
- `estado.py` — casos de uso de leitura/salvamento do estado.
- `perfis.py` — serviço de perfis: `listar_perfis(cfg)` devolve o contrato público de `GET /api/perfis` (`ok`, `padrao=PERFIL_PADRAO`, `materiais`, `qualidades`, `perfis`); `obter_perfil(cfg, id)`; `caminho_template(cfg, id)` (template neutro, contexto vazio; `None` para `limpo`); `template_para_geracao(cfg, id, contexto)` (template final cacheado no contexto da peça; `None` para `limpo`).
- `regras_impressao.py` — contexto determinístico da peça (`contexto_peca(cfg, manifest, parametros, item)`), sem IA nem fatiador, e helpers `classificar_tipo_peca`, `e_multicor`, `tem_vazado` (ver seção de perfis).
- `geracao.py` — `previsualizar`, `gerar_modelos` (API `/gerar`) e `gerar_do_estado` (CLI). `resolver_perfil(cfg, perfil_id)` usa `PERFIL_PADRAO` quando vazio/ausente; para cada item, `_template_do_item` calcula o contexto com `regras_impressao.contexto_peca` e pede o template final a `servicos.perfis.template_para_geracao` antes de chamar `plugin.gerar`.
- `importacao.py`, `logos.py`, `arquivos.py`, `fontes.py` — casos de uso correspondentes (ver contratos e API abaixo).

**`nucleo/`**

- `constantes.py` — `RAIZ`, `MODELOS_DIR`, `PERFIS_DIR`, `PERFIL_LIMPO = "limpo"`, `PERFIL_PADRAO = "abs_normal"`.
- `erros.py` — `ErroDominio` e subclasses: `Validacao` (400), `NaoEncontrado` (404), `Conflito` (409), `AcessoNegado`, `HostInvalido`, `OrigemInvalida` (403), `TipoMidiaInvalido` (415), `PluginInvalido`, `ErroInterno` (500). Mantém herança com `ValueError`/`KeyError` onde o contrato antigo dependia disso.
- `util.py` — `fmt` (vírgula decimal), `coerce_bool`/`para_bool`, `json_limpo`, `garantir_extensao`.
- `caminhos.py` — `slug`, `id_valido`, `validar_id`, `esta_dentro` (comparação por `realpath` + `commonpath`), `safe_join`, `caminho_logo`, `caminho_relativo`.
- `cache.py` — `CacheLRU(maxsize=12)` com `RLock` (get/put/invalidar_prefixo por caminho), registro global (`registrar_cache`) e `invalidar_caminho(prefixo)`.
- `validacao.py` / `contratos.py` — `TIPOS_CAMPO = ("texto", "numero", "checkbox", "select", "logo", "fonte")` e `validar_manifesto(manifesto, pasta=None)`.
- `manifestos.py` — `pasta_modelo`, `listar_manifestos`, `obter_manifesto`, `nomes_arquivos`, `caminho_template`.
- `perfis.py` — fachada de perfis: `listar_perfis`, `listar_catalogo`, `obter_perfil`, `caminho_perfil_template(id, perfis_dir=None, cache_dir=None, contexto=None)`. O perfil interno `limpo` continua aceito (template `None`), mas não aparece em `listar_perfis`.
- `perfis_impressao.py` — motor puro: descoberta/validação dos JSONs de `materiais/` e `qualidades/`, `listar_catalogo`/`listar_catalogo_publico`, `obter_definicao` (id `material_qualidade` ou `limpo`), leitura/validação de `regras.json`, condição declarativa (`condicao_corresponde`, operadores `eq/ne/gt/gte/lt/lte/in/not_in/entre/existe`), `aplicar_ajustes`, `montar_configuracao` (base → material → qualidade → regras), leitura de blobs do `base.3mf` e `Metadata/project_settings.config`, `substituir_config_3mf` (JSON compacto UTF-8 sem BOM), e `gerar_template_cache` (cache por sha1 em `cache_dir`, lock, escrita atômica, `None` para `limpo`).
- `plugins.py` — protocolo `Plugin`/`PluginComEstado`, carregamento com cache por `(caminho, mtime_ns, tamanho)`, validação de `visualizar`/`gerar` e invalidação por prefixo.
- `estado.py` — `caminho_estado`, `normalizar_estado`, `obter_lock`/`lock_do_modelo`, `escrita_atomica`, `escrever_json_atomico`, `carregar_estado`, `salvar_estado`, migração legada do chaveiro. `carregar_estado` mescla os defaults do manifesto (`parametros_padrao` e, para `parametros[]`, `default`/`padrao`) **sem sobrescrever** os valores já salvos (`_defaults_manifesto` / `_com_defaults_manifesto`), em memória; o arquivo `dados.json` não é reescrito por isso.
- `fontes.py` — descoberta/cache de fontes `.ttf`/`.otf` e resolução segura (`resolver_fonte`).
- `modelos.py` — fachada de compatibilidade que reexporta a API histórica de registro/estado/perfis usando os valores atuais de `RAIZ`/`MODELOS_DIR`/`PERFIS_DIR` (permite monkeypatch em testes e imports antigos em plugins/CLI).
- `imagem.py` — máscaras SVG/PNG, texto/QR, `carregar_fonte` (resolução segura com fallback e aviso).
- `relevo.py` — faces planas, prismas de relevo saliente/inlay e cortador de rebaixo raso (`_parte_vazada`), fallback de face antiga e avisos.
- `importado.py` — plugin compartilhado dos importados: preview/geração, escala, união dos salientes, diferença dos vazados (rebaixo) e inlays, pintura, metadados de face.
- `importar.py` — importação de STL/3MF, manifesto schema 6 (`SCHEMA_IMPORTADO = 6`, `tipo_peca: "importado"`, sem `template`) e migração versionada (`_PASSOS_MIGRACAO` inclui 4→5 e 5→6).
- `malha.py` — `malha_extrusada(placa, topo, base, res, espessura, outline, hole, rebaixo_base=None, profundidade_rebaixo=0.0)`: rebaixo raso na face inferior das células marcadas, com 3 níveis de Z (0, `profundidade_rebaixo` e `espessura`), paredes internas do bolsão e malha watertight.
- `tresmf.py` — `escrever_3mf`/`escrever_3mf_generico`: 3MF limpo ou com template (injeta malha, valida template, preserva blobs) e **posicionamento automático na mesa** no `<build><item>` do `3dmodel.model` lendo `printable_area`/`printable_height` do `project_settings.config`.
- `preview.py` — imagens/texturas RGBA; `COR_REBAIXO = (212, 212, 208)` e parâmetro opcional `rebaixo` em `mascara_rgba`, `preview_verso` e `textura_base_data_url`.

## Fluxo de uma requisição HTTP

1. `Handler._despachar(metodo)` separa o path com `urlparse`, valida **sempre** o `Host` (`_validar_host`), valida `Origin` em `POST`/`DELETE` quando presente (`_validar_origem`) e exige `Content-Type: application/json` em `POST` (`_validar_content_type`).
2. Percorre `rotas.ROTAS` na ordem e usa a primeira regex que casar com método + caminho; monta `Requisicao(handler, metodo, caminho, match, cfg)`.
3. A view lê o JSON quando necessário via `req.ler_json()` → `Handler._ler_json(cfg)`: rejeita `Transfer-Encoding`, valida `Content-Length` (limite `cfg.limite_json`), decodifica UTF-8, exige objeto JSON raiz; corpo vazio vira `{}`.
4. A view chama o serviço e devolve uma `Resposta`. `Handler._enviar_resposta` envia status, `Content-Type`, `Content-Length`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` e cabeçalhos extras; para arquivo, faz streaming em blocos e remove `limpar_arquivo` no `finally` (usado pelo ZIP temporário).
5. Exceções `ErroDominio` são convertidas por `resposta_erro`; erros inesperados imprimem traceback e viram `{"ok": false, "erro": ...}` HTTP 500.

Códigos de erro: **400** validação/regra de domínio, **403** `Host`/`Origin` inválidos, **404** rota/recurso não encontrado, **409** conflito, **415** `Content-Type` diferente de `application/json`, **500** `PluginInvalido`, `ErroInterno` ou exceção inesperada. (Na prática, `previsualizar` converte exceções do plugin em `Validacao` → 400; `gerar_modelos` converte perfil inexistente/inválido/antigo em `Validacao("Perfil de impressão inválido: ...")` → 400.)

## Contrato de plugin

Um modelo é uma pasta `modelos/<id>/` (`id` em `[A-Za-z0-9_-]+`, igual ao nome da pasta) com:

- `modelo.json` — manifesto: `id`, `nome`, `descricao`, `icone`, `miniatura` (opcional), `protegido` (opcional, bool), `tipo_peca` (opcional: `"chaveiro"`/`"importado"`; inferido pelo id/motor se ausente), `schema_modelo`, `motor` (`"placa"` ou `"malha"`), `layout` (`"fixo"` ou `"flexivel"`), `estado` (opcional; resolvido sempre dentro da pasta do modelo, padrão `dados.json`), `template` (opcional/legado; a geração via API/CLI usa o template do perfil), `prefixo_arquivo`, `parametros_padrao`, `schema_importado` (modelos importados, atual **6**), `campos[]` (por item) e `parametros[]` (globais). Cada campo/parâmetro tem `id`, `rotulo`, `tipo` (`texto`, `numero`, `checkbox`, `select`, `logo`, `fonte`), `grupo`, `obrigatorio`, `padrao`/`default`, `placeholder`, `ajuda`, `min`/`max`/`passo`, `opcoes` e `multilinha` conforme o tipo. O `chaveiro_qr` e os importados novos não declaram `template` (o template de geração vem do perfil; importados migrados antigos podem manter o campo legado, que é ignorado pela geração via perfil).
- `gerador.py` — funções obrigatórias:
  - `visualizar(parametros, item) -> dict` — não grava arquivos; funciona com `parametros={}`, `item={}`. Retorna `vista3d` (tipo `"placa"` ou `"malha"`), opcionalmente `frente`, `verso`, `info`, `avisos`, `arquivo_sugerido`, `faces`/`ids_faces`.
  - `gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None) -> dict` — grava `dir_saida/nome_arquivo` e retorna `arquivo`, `verts`, `tris`, `tamanho_mb`, `avisos`, `info` (opcional), `caminho` (opcional). `caminho_template` pode ser `None` (perfil interno `limpo`): repasse-o a `nucleo.tresmf`. Quando houver perfil, `caminho_template` é o caminho absoluto do **template final** já ajustado ao contexto daquele item (cacheado em `saida/.cache_perfis/`); o plugin não deve montar nem alterar o template.
  - Erros esperados (campo obrigatório vazio, medida inválida, arquivo ausente, espessura insuficiente para rebaixo vazado) devem ser `ValueError`/`KeyError` com mensagem amigável em português; o servidor os converte em HTTP 400 (preview/validações) ou em erro por item na resposta de geração.
- Hooks opcionais de estado: `carregar_estado(caminho)` e `salvar_estado(caminho, estado)`. O formato canônico é sempre `{"parametros": {...}, "itens": [...]}`. Mesmo com hook, `carregar_estado` do núcleo mescla os defaults ausentes do manifesto em memória.

### Manifestos e validação

`nucleo.manifestos.listar_manifestos()` lê `modelos/*/modelo.json` em ordem alfabética, preenche em memória os defaults `schema_modelo = 1`, `motor = "malha"` se houver `base.stl` (senão `"placa"`) e `layout = "flexivel"` para `"malha"` (senão `"fixo"`), anexa `_pasta` e valida com `nucleo.validacao.validar_manifesto`. Manifestos inválidos são ignorados com `AVISO` no console.

`validar_manifesto` verifica: objeto raiz; `id` válido e igual ao nome da pasta; campos de texto (`nome`, `descricao`, `icone`, `miniatura`, `template`, `prefixo_arquivo`, `estado`) quando presentes; `schema_modelo`/`schema_importado` inteiros não negativos; e, em `campos`/`parametros`: lista de objetos, `id` válido e único em cada lista, `tipo` em `TIPOS_CAMPO`, e `select` com `opcoes` não vazia de objetos contendo `valor`.

### Estado, locks e caches

- `caminho_estado(manifest)` resolve o estado **sempre dentro da pasta do modelo**: ausente/vazio → `<pasta>/dados.json`; o caminho legado `"modelos/<id>/dados.json"` (ou `<pasta>/dados.json`) é mapeado para `<pasta>/dados.json`; caminhos absolutos, com drive ou com `..` são rejeitados (`Validacao`); demais relativos passam por `safe_join(pasta, rel)`.
- `carregar_estado` usa o hook do plugin se existir, senão lê o JSON e normaliza (`{parametros, itens}` ou formato plano com `variantes`). Em seguida mescla os defaults do manifesto ausentes (`parametros_padrao` e `default`/`padrao` de `parametros[]`) sem sobrescrever os valores salvos — é o que faz `vazado_profundidade_mm` valer 0,8 em `dados.json` antigo. Para `chaveiro_qr`, se o `dados.json` não existir, procura `variantes_backup_v1.json` / `variantes.json` na raiz (`LEGADO_POR_MODELO`), converte e grava o canônico. Sem arquivo, devolve `{"parametros": <defaults do manifesto>, "itens": []}` — é o que permite o `chaveiro_qr` funcionar sem `dados.json`.
- `salvar_estado` grava com **escrita atômica** (temporário no mesmo diretório + `os.replace`) e `RLock` por pasta de modelo (`obter_lock`); usa hook `salvar_estado` do plugin se existir, senão JSON UTF-8 indentado com `fsync`.
- `plugins.carregar_plugin` mantém cache thread-safe por caminho absoluto, invalidado automaticamente quando `(mtime_ns, tamanho)` muda; valida que `visualizar` e `gerar` existem e são chamáveis (`PluginInvalido` caso contrário). `invalidar_cache_plugins(prefixo)` é chamado na exclusão do modelo.
- `nucleo.cache.CacheLRU` é um LRU thread-safe com `invalidar_prefixo`; caches são registrados no registro global e `invalidar_caminho(prefixo)` é chamado por `servicos.catalogo.excluir_modelo`, liberando malhas/faces/corpos do modelo excluído. Os modelos importados usam três caches registrados (`_CACHE`, `_CACHE_FACES`, `_CACHE_CORPOS`), com tamanho configurável por `CENTRO_MODELOS_CACHE_MAX` (padrão 12). `servicos.regras_impressao` usa um cache próprio (`CacheLRU(16)`) por `(caminho, mtime_ns, tamanho)` da `base.stl` para extrair dimensões/overhang/contato.
- **Cache de templates de perfil**: `nucleo.perfis_impressao.gerar_template_cache` grava `<cache_dir>/<sha1>.3mf` (padrão `saida/.cache_perfis/`), onde a chave é o sha1 de `perfil | hash(material.json) | hash(qualidade.json) | hash(base.3mf) | hash(regras.json) | contexto_canonico`; usa lock de módulo e escrita atômica (`tempfile` no cache + `os.replace`). Mudanças nos JSONs/base/regras invalidam automaticamente o cache.
- `tresmf.escrever_3mf_generico` valida o template antes de usar: arquivo existente, ZIP legível, `3D/3dmodel.model` presente e UTF-8, blocos `<resources>` e `<build>` localizados exatamente uma vez, XML final bem formado; caso contrário levanta `ValueError("Template 3MF inválido...")`. Para o template vindo do perfil, a malha é injetada em `3D/Objects/object_3.model`, `3D/3dmodel.model` recebe um objeto id `3` com componente apontando para `/3D/Objects/object_3.model`, o `<build>` recebe o item id `3` com o transform de posicionamento na mesa, e `Metadata/model_settings.config` é reescrito com a matriz identidade.

## API HTTP

Respostas JSON seguem `{"ok": true, ...}` ou `{"ok": false, "erro": "<mensagem>"}`. Todas as rotas passam por validação de `Host` e de `Origin` (POST/DELETE); todo POST exige `Content-Type: application/json` (415 caso contrário).

| Método | Rota | Descrição |
|---|---|---|
| GET | `/`, `/index.html`, `/style.css`, `/app.js`, `/js/*`, `/vendor/*` | Interface estática de `web/`, resolvida com `safe_join` (escape → 404). |
| GET | `/api/modelos` | Lista manifestos (sem chaves `_...`, com defaults de `schema_modelo`/`motor`/`layout`) e o `estado` carregado de cada modelo (`erro` por modelo se a leitura falhar). |
| GET | `/api/perfis` | `{"ok": true, "padrao": "abs_normal", "materiais": [{"id", "nome", "descricao"}], "qualidades": [{"id", "nome", "descricao"}], "perfis": [{"id", "nome", "descricao", "material", "qualidade"}]}`; 9 combos `material_qualidade` (ABS/PETG/PLA × rápido/normal/qualidade), nomes “Material — Qualidade”; `limpo` não é listado. |
| GET | `/api/logos` | Lista logos de `logos/` com extensão da allowlist (`.svg`, `.png`, `.jpg`, `.jpeg`, `.webp`). |
| POST | `/api/logos` | Corpo `{"nome", "conteudo"}` (base64 ou data URL); valida extensão allowlist, limite de 10 MB decodificados, slug + extensão e grava atomicamente em `logos/`; retorna `{"ok", "nome", "caminho", "url"}`. |
| GET | `/api/fontes` | `{"ok": true, "padrao": "<valor>", "fontes": [{"valor", "rotulo"}, ...]}`; `valor` é caminho absoluto normalizado com `/`; `padrao` é a fonte automática (ou `""` se nenhuma disponível). |
| POST | `/api/importar` | Corpo `{"nome_arquivo", "conteudo", "nome"?}` (`.stl`/`.3mf`, base64/data URL, até 60 MB decodificados; estimativa antes de decodificar); cria `modelos/importado_<slug>/` no schema **6** e retorna `{"ok", "id", "info", "avisos", "dimensoes", "faces", "vertices"}`. |
| POST | `/api/modelos/<id>/estado` | Corpo `{"parametros", "itens"}`; salva no estado canônico do modelo e retorna `{"ok", "estado"}`. |
| POST | `/api/modelos/<id>/preview` | Corpo `{"parametros", "item"}`; chama `plugin.visualizar` e devolve `{"ok", "preview"}` (exceção do plugin → 400). Em importados, `vista3d` tipo `"malha"` inclui `faces`/`ids_faces` usados pela seleção de face no 3D; o backend continua devolvendo `frente`/`verso` no payload (`verso` é o render visto por baixo, `azim=122`, `elev=-32`), mas o frontend atual usa apenas `vista3d`. Com acabamento vazado, o preview aplica a diferença booleana do cortador raso sobre a base simplificada (fallback seguro avisando no console se falhar). |
| POST | `/api/modelos/<id>/gerar` | Corpo `{"parametros", "itens", "indice"?, "perfil"?}`; `perfil` ausente/vazio → `abs_normal`; id válido deve ser um combo `material_qualidade` (ou `limpo`, aceito internamente); perfis antigos/inválidos → 400 `Perfil de impressão inválido: ...`. Salva o estado, calcula nomes únicos, gera o template final de cada item conforme o contexto da peça, chama `plugin.gerar` e devolve `{"ok": len(erros)==0, "perfil", "perfil_nome", "resultados", "erros"}` (HTTP 200 com `ok: false` se algum item falhar); cada resultado/erro traz `"perfil"`. |
| POST | `/api/zip` | Corpo `{"arquivos": [basenames]}`; valida nomes (rejeita `/`, `\`, `.`, `..`, caracteres inválidos, não strings) e existência em `saida/`, cria o ZIP `ZIP_DEFLATED` em arquivo temporário do sistema, responde `application/zip` com `Content-Disposition: attachment; filename="arquivos.zip"` e remove o temporário ao final. |
| DELETE | `/api/modelos/<id>` | Remove `modelos/<id>/` sob lock, invalida caches e devolve `{"ok": true, "id"}`. Bloqueia `chaveiro_qr` (400) e qualquer manifesto com `"protegido": true` (400 "Este modelo é protegido e não pode ser excluído."); id inválido → 400; inexistente → 404. |
| GET | `/saida/<arquivo>` | Download de arquivo existente em `saida/` (com `Content-Disposition: attachment`); escape de caminho → 404. |
| GET | `/logos/<arquivo>` | Serve logo de `logos/`; escape → 404; `.svg` recebe `Content-Security-Policy: sandbox`. |

Limites: corpo JSON ≤ 90 MB, importação ≤ 60 MB decodificados, logo ≤ 10 MB decodificados, fontes listadas até 1000.

### Serviços

- `servicos.geracao.previsualizar(cfg, id_modelo, parametros, item)` carrega manifesto/plugin e converte qualquer exceção de `visualizar` em `Validacao`.
- `servicos.geracao.gerar_modelos(cfg, id_modelo, corpo)` resolve perfil via `servicos.perfis` (padrão `PERFIL_PADRAO = "abs_normal"`), valida `itens`/`indice`, salva o estado, calcula `manifestos.nomes_arquivos(manifest, itens)`, cria `saida_dir` e, para cada item, calcula o contexto da peça (`regras_impressao.contexto_peca`), gera/reutiliza o template final (`perfis.template_para_geracao`) e chama o plugin. `gerar_do_estado(cfg, id_modelo, perfil_id, ao_resultado)` é o fluxo do CLI (carrega estado, gera todos com contexto por item, levanta `ErroGeracaoItem` na primeira falha).
- `servicos.perfis.listar_perfis(cfg)` chama `nucleo.perfis_impressao.listar_catalogo_publico(cfg.perfis_dir)` e devolve o contrato de `/api/perfis`; `obter_perfil(cfg, id)` valida via `nucleo.perfis.obter_perfil`; `caminho_template` gera o template neutro (contexto `{}`); `template_para_geracao` gera o template no contexto da peça em `cfg.perfis_cache_dir`. Perfis antigos (`k2pro_abs_v1`, `k2pro_abs_v2`) e ids inexistentes não estão no catálogo e caem em `NaoEncontrado`/`Validacao` (convertido em 400 no `/gerar`); `limpo` é aceito apenas como perfil interno (template `None`).
- `servicos.catalogo.excluir_modelo` bloqueia o modelo base pelo `id` e pelo campo `protegido`; valida id, resolve com `safe_join`, apaga com `shutil.rmtree` sob lock e invalida caches.
- `servicos.logos.salvar_logo` valida allowlist/limite/base64 e grava com temporário + `os.replace`.
- `servicos.arquivos` resolve estáticos/saída com `safe_join` e monta o ZIP em arquivo temporário (`mkstemp`), que o servidor remove em `limpar_arquivo`.

## Perfis de impressão automáticos (`perfis/`, `nucleo/perfis_impressao.py`, `servicos/regras_impressao.py`)

### Estrutura e formato dos JSONs

```text
perfis/
  k2pro/base.3mf          # 3MF base da Creality K2 Pro 0.4 mm (hardware/placa/código; sem perfil de qualidade antigo)
  materiais/<id>.json     # {"id", "nome", "ordem", "descricao", "ajustes"}
  qualidades/<id>.json    # {"id", "nome", "ordem", "descricao", "ajustes"}
  regras.json             # {"versao", "descricao", "regras": [{"id", "descricao", "quando", "ajustes"}]}
```

- `materiais/` e `qualidades/` são descobertos dinamicamente: cada arquivo `.json` precisa ser um objeto com `id` válido (`[A-Za-z0-9_-]+`) **igual ao nome do arquivo sem extensão**, `nome` não vazio, `descricao` string (padrão `""`), `ordem` numérica opcional e `ajustes` objeto com chaves de `Metadata/project_settings.config` e valores finitos. Arquivos inválidos/duplicados são ignorados com `AVISO` no console; a ordem de listagem é `ordem` (nulos por último), depois nome e id. Adicionar um material/qualidade novo = criar o JSON (sem mudar código).
- **Materiais atuais**:
  - `abs`: ABS — bico 240 °C (1ª camada 245 °C), mesa 105 °C, câmara 50 °C ligada (`activate_chamber_temp_control=1`), ventoinha máx. 50%, volumétrico 12, fluxo 1,0, flush 1,8.
  - `petg`: PETG — bico 235 °C (1ª camada 240 °C), mesa 80 °C, câmara desligada, ventoinha máx. 70%, volumétrico 10, flush 1,0.
  - `pla`: PLA — bico 210 °C (1ª camada 215 °C), mesa 60 °C, câmara desligada, ventoinha 100%, volumétrico 18, flush 0,8.
- **Qualidades atuais**:
  - `rapido`: Rápido — camada 0,24 mm / 1ª 0,30 mm, 2 paredes, topo/base 4/3, infill 15%, acelerações/velocidades altas, sem ironing.
  - `normal`: Normal — camada 0,16 mm / 1ª 0,22 mm, 3 paredes, topo/base 5/4, infill 20%, velocidades médias.
  - `qualidade`: Qualidade — camada 0,10 mm / 1ª 0,20 mm, 4 paredes, topo/base 6/5, infill 25%, velocidades lentas, ironing no topo, padrões monotonic.
- O catálogo combina `materiais × qualidades` em perfis `id = "<material>_<qualidade>"`, `nome = "<Nome material> — <Nome qualidade>"`, `descricao = "<desc material> · <desc qualidade>"`. Total atual: 9 perfis (`abs_rapido`, `abs_normal`, `abs_qualidade`, `petg_rapido`, `petg_normal`, `petg_qualidade`, `pla_rapido`, `pla_normal`, `pla_qualidade`). Padrão: `PERFIL_PADRAO = "abs_normal"` em `nucleo/constantes.py`.

### Regras declarativas (`perfis/regras.json`)

O motor (`nucleo/perfis_impressao.py`) lê e valida `regras.json` (`ler_regras`; ausente = sem regras; JSON inválido/estrutura inválida = `Validacao`). Cada regra tem `id` (texto obrigatório), `descricao` opcional, `quando` (objeto de condições, padrão `{}` = sempre aplica) e `ajustes` (objeto obrigatório).

- **Montagem da configuração** (`montar_configuracao`): parte do `project_settings.config` do `base.3mf`, aplica `material.ajustes`, depois `qualidade.ajustes`, depois cada regra aplicável em ordem (`regras_aplicaveis`). As últimas regras que casarem sobrescrevem as anteriores.
- **Condições** (`condicao_corresponde`): todas as chaves de `quando` precisam bater (**AND**). Cada chave aceita:
  - valor direto (`"chaveiro"`, `true`, número etc.): igualdade estrita (números comparados como float; booleano ausente/`None` no contexto vale `False` para condição booleana);
  - objeto `{operador: alvo}` com operadores `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, `entre` (`[min, max]` inclusivo) e `existe` (`true`/`false`; testa presença e não `None`). Operadores numéricos exigem número finito no contexto; `in`/`not_in` exigem lista no JSON; operadores desconhecidos são rejeitados na validação.
- **Regras atuais**:
  - `chaveiro_placa_solida_sem_suporte`: `tipo_peca = "chaveiro"` → `sparse_infill_density=100%`, `enable_support=0`, `brim_type=auto_brim`.
  - `multicor_torre_purga_ligada`: `multicor = true` → `enable_prime_tower=1`, `purge_in_prime_tower=1`, `prime_tower_width=40`, `prime_tower_brim_width=5`.
  - `monocor_torre_purga_desligada`: `multicor = false` (inclui vazado, que é rebaixo no próprio filamento 1) → `enable_prime_tower=0`.
  - `importado_overhang_suporte_ligado`: `tipo_peca = "importado"` e `overhang = true` → `enable_support=1`, `support_type=normal(auto)`, `support_style=default`, `support_threshold_angle=35`, `support_on_build_plate_only=0`, `support_base_pattern=rectilinear`, `support_interface_top_layers=2`, `support_interface_bottom_layers=2`, `support_top_z_distance=0.2`, `support_bottom_z_distance=0.2`, `support_object_xy_distance=0.35`, `support_remove_small_overhang=1`, `independent_support_layer_height=1`.
  - `sem_overhang_suporte_desligado`: `overhang = false` (sem overhang ou contexto vazio) → `enable_support=0`.
  - `peca_alta_brim`: `z > 80` → `brim_type=auto_brim`, `brim_width=8`.
  - `peca_alta_estreita_brim`: `z > 30` e `esbeltez > 3` → `brim_type=auto_brim`, `brim_width=8`.
  - `peca_contato_mesa_pequeno_brim`: `contato_mesa_ratio < 0.12` e `z > 10` → `brim_type=auto_brim`, `brim_width=8`.

### Contexto da peça (`servicos/regras_impressao.py`)

`contexto_peca(cfg, manifest, parametros, item)` é determinístico, sem IA nem fatiador, e devolve:

- `tipo_peca`: `"chaveiro"` (id `chaveiro_qr`, `motor == "placa"` ou `tipo_peca == "chaveiro"`), `"importado"` (`motor == "malha"` ou `tipo_peca == "importado"`) ou `"generico"`. O `chaveiro_qr` declara `"tipo_peca": "chaveiro"` e os importados novos declaram `"tipo_peca": "importado"`; importados migrados antigos podem não ter `tipo_peca` (o tipo é inferido pelo motor/id) e podem manter o campo legado `template`. Manifestos novos não declaram `template`.
- `multicor` / `tem_relevo` / `tem_vazado`: `multicor` é `True` quando algum elemento é impresso no 2º filamento (`"8"`). No chaveiro, o default das flags `incluir_nome`/`incluir_logo`/`incluir_qr` é `True`; QR e nome/logo com acabamento `filamento` contam, enquanto `vazado` **não** conta (vira rebaixo no filamento 1). Nos importados, as flags default são `False`, o QR sempre usa `"8"`, nome/logo usam `"8"` exceto quando `vazado`. `tem_vazado` indica a presença de nome/logo com acabamento `vazado`.
- `dimensoes` / `x` / `y` / `z` / `altura_mm` / `min_xy` / `esbeltez`: no chaveiro vêm de `largura`/`altura`/`espessura` (com defaults de `parametros_padrao`); no importado, da `base.stl` × `escala/100` (`_analise_importado`). `min_xy = min(x, y)` e `esbeltez = z / min_xy`.
- `overhang` / `overhang_ratio` / `overhang_area_mm2` (importados): triângulos com `normal.z < -0.5` cujo centroide está acima de `max(2 mm, 2% da altura)` da base; significativo quando a área é `>= 1 mm²` **e** `>= 1%` da área total. A face apoiada na mesa (`z ≈ 0`) é ignorada; a área é escalada por `(escala/100)²`.
- `contato_mesa_mm2` / `contato_mesa_ratio`: triângulos com `normal.z < -0.8` junto à base (centroide até `max(0,2 mm, 1% da altura)` acima do mínimo de Z); área escalada por `(escala/100)²`.
- A análise da `base.stl` usa `trimesh` com cache por `(caminho, mtime_ns, tamanho)`; falhas/ausência de malha deixam dimensões/overhang nulos ou `False` sem quebrar as regras (contexto vazio → só regra de suporte desligado casa).

### Template final, cache e posicionamento na mesa

- `nucleo.perfis_impressao.gerar_template_cache(perfis_dir, cache_dir, id_perfil, contexto)`:
  1. `id_perfil == "limpo"` → `None` (3MF limpo);
  2. resolve `obter_definicao` (`material`/`qualidade`), lê `k2pro/base.3mf` e `regras.json` (via `ler_blobs_3mf`, `ler_settings_de_blobs`);
  3. calcula o hash sha1 da assinatura `perfil | hash(material) | hash(qualidade) | hash(base.3mf) | hash(regras.json) | contexto_json_canonico` (`sort_keys`, sem NaN);
  4. se `<cache>/<sha1>.3mf` já existe, retorna; senão monta a configuração (`montar_configuracao`), substitui `Metadata/project_settings.config` por JSON compacto UTF-8 **sem BOM** (`config_para_bytes`), preserva os demais blobs do `base.3mf` e grava atomicamente (`tempfile` no cache + `os.replace`) sob lock de módulo.
- `cache_dir` vem de `cfg.perfis_cache_dir` (padrão `<saida_dir>/.cache_perfis`, ou seja, `saida/.cache_perfis/`). O cache é compartilhado entre itens/modelos com mesmo perfil+contexto e invalidado automaticamente por mudança nos JSONs/base/regras.
- **Posicionamento automático** (`nucleo/tresmf.py::escrever_3mf_generico`), no modo com template:
  - `_ler_mesa_template(blobs)` lê `Metadata/project_settings.config`: `printable_area` (ex.: `["0x0","300x0","300x300","0x300"]` ou lista de pares) define `min_x`, `min_y`, largura e altura; `printable_height` define a altura máxima; sem config/inválida, fallback `(0, 0, 300, 300, 300)`.
  - `_transform_build(V, blobs)` calcula o bbox de `V`, centraliza X/Y na mesa e apoia a base em Z=0: `tx = (bed_x - (max_x - min_x))/2 - min_x`, `ty` idem, `tz = -min_z`; formato `"1 0 0 0 1 0 0 0 1 tx ty tz"` (`_num_3mf` arredonda 6 casas, evita `-0`). Peça maior que a mesa é centralizada sem erro (os avisos de tamanho do plugin continuam).
  - O transform é gravado no `<build><item>` do `3D/3dmodel.model`; `Metadata/model_settings.config` continua com matriz identidade (`1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1`).
  - O template `limpo`/`None` continua usando o `<build>` mínimo com transform identidade; os kwargs `rebaixo_base`/`profundidade_rebaixo` de `escrever_3mf` são preservados.

## Acabamento vazado (rebaixo raso)

Campos de item `acabamento_nome` e `acabamento_logo` (nos manifestos do chaveiro e dos importados; schema **6**) são `select` com `"filamento"` (padrão: preenchido com outro filamento / pintado `"8"`) ou `"vazado"` (**rebaixo raso**, não um furo passante; não existe opção passante). `nucleo.relevo._normalizar_acabamento` e o `gerador.py` do chaveiro aceitam `vazado`/`vazada` sem diferenciar caixa/acentos; qualquer outro valor cai em `"filamento"`.

Parâmetro **global** `vazado_profundidade_mm` — rótulo “Profundidade do vazado (mm)”, padrão **0,8 mm**, mínimo 0,2 mm, passo 0,1, máximo 5. Está em `parametros_padrao` e `parametros[]` do `chaveiro_qr`, em `parametros[]`/dados iniciais dos importados, e o estado antigo recebe o default 0,8 em memória via merge de defaults do manifesto.

Regra de limite: `profundidade_efetiva = min(solicitada, espessura_local - 0,4)` (parede mínima de 0,4 mm). Se limitada, emite aviso com a profundidade efetiva; se `espessura_local - 0,4 < 0,2 mm`, retorna erro claro (`ValueError`).

### `chaveiro_qr` (`modelos/chaveiro_qr/gerador.py`)

- `_desenhar` cria as máscaras `placa`, `topo`, `base` e `rebaixo`. Logo/nome com acabamento `vazado` entram na máscara `rebaixo` em vez de `base`; `espelhar_base` espelha `base` e `rebaixo` juntos. A placa **não** é furada (`placa_final = placa`): `base_final = base & ~rebaixo & placa`, `topo_final = topo & placa`, e `rebaixo_base = rebaixo & placa` é o rebaixo raso na face de baixo (o restante do filamento 1 continua no fundo do bolsão).
- `_profundidade_vazado(cfg, avisos, rotulo)` valida o parâmetro (inválido → padrão 0,8 com aviso; abaixo do mínimo → 0,2 com aviso), verifica `espessura - 0,4 >= 0,2` (senão `ValueError` de espessura insuficiente) e limita por `espessura - 0,4` com aviso quando necessário.
- Avisos do rebaixo: ocupa > 60% da placa; não fica sobre a placa; ultrapassa a borda ou o furo (a parte fora não é rebaixada); encosta na borda ou no furo. O QR no topo permanece intacto; continuam os avisos de QR fora da placa/parte quadrada e de logo/nome fora da placa.
- Preview 2D (devolvido no payload) e texturas 3D: `preview.preview_verso(placa, base, rebaixo=...)` e `preview.textura_base_data_url(placa, base, rebaixo=...)` aplicam `COR_REBAIXO = (212, 212, 208)` (cinza sutil) no miolo do rebaixo; `preview_frente`/`textura_topo` não mudam. A interface exibe somente o 3D (a textura 3D da base mostra o rebaixo; `frente`/`verso` continuam no payload do backend). `_diagnostico`/`info` mostram `(vazado 0,8 mm — rebaixo)` e `Acabamento do nome/logo: vazado (rebaixo raso de ... mm; não atravessa a placa)`.
- Geração: `tresmf.escrever_3mf(..., rebaixo_base=rebaixo_mask, profundidade_rebaixo=profundidade_rebaixo)` → `malha_extrusada` com **3 níveis de Z** (0, `profundidade_rebaixo`, `espessura`): a face inferior das células rebaixadas é elevada para `z = profundidade_rebaixo`, as paredes internas do bolsão vão de 0 a `profundidade_rebaixo`, as células vizinhas não rebaixadas descem até z = 0 e a face superior continua em `z = espessura`; a malha é fechada/watertight. Sem rebaixo (máscara vazia/`None` ou profundidade ≤ 0), a malha é idêntica à extrusão anterior. `malha_extrusada` valida dimensões da máscara e `profundidade < espessura`.
- O manifesto `modelos/chaveiro_qr/modelo.json` tem `protegido: true`, `tipo_peca: "chaveiro"`, sem `template`, `parametros_padrao` completos (22 parâmetros, incluindo `vazado_profundidade_mm: 0.8`), 22 parâmetros em `parametros[]` (incluindo `vazado_profundidade_mm` com default/padrao 0.8), 6 campos (4 em `Peça` + `acabamento_nome`/`acabamento_logo` em `Acabamento`, opções `filamento`/`vazado (rebaixo raso)` com ajuda) e `fonte` com `"tipo": "fonte"`; `nome_mm` tem rótulo `"Tamanho do texto (mm)"`.

### Modelos importados (`nucleo/relevo.py` e `nucleo/importado.py`)

- `relevo._parte_vazada(elemento, rotulo, mask, x_mm, y_mm, cell_mm, face, mesh, profundidade_mm=VAZADO_PROFUNDIDADE_PADRAO_MM, h_externo=VAZADO_EXTERNO_MM, avisos=None)` gera um prisma-cortador fechado de **rebaixo raso**: topo em `+0,5 mm` (`VAZADO_EXTERNO_MM`) para fora da face e base em `-profundidade_efetiva` dentro da peça (não atravessa). A espessura local é medida pela projeção dos vértices na normal da face (`t = (V - origem)·normal`, `espessura_local = max(0, -min(t))`); se `espessura_local - 0,4 < 0,2`, levanta `ValueError("Espessura insuficiente na face para rebaixo vazado do ...")`; senão `profundidade_efetiva = min(max(solicitada, 0,2), espessura_local - 0,4)`, com aviso quando limitada. Retorna `modo = "vazado"`, `altura_mm = 0,5 + profundidade_efetiva` e `profundidade_mm = profundidade_efetiva`.
- `construir_relevo` lê `vazado_profundidade_mm` (padrão 0,8, mínimo 0,2; sem máximo rígido aqui porque o limite é a espessura local) e passa `profundidade_mm` a `_parte_vazada`. Nome/logo `"vazado"` usam `_parte_vazada` (sem inlay); nome/logo em `"filamento"` seguem saliente ou inlay automático; QR Code sempre usa `_parte_relevo` (saliente/inlay) e nunca é vazado. Resumos usam `(vazado 0,8 mm)` (`_sufixo_modo` formata a profundidade efetiva com 2 casas).
- `gerar_importado` separa `salientes`, `vazados` e `inlays`: união booleana (`manifold`) dos salientes, depois `difference` dos cortadores vazados (`ValueError("Não foi possível rebaixar o vazado na peça: ...")` em falha/resultado vazio) e depois `difference` dos inlays; os prismas de inlay continuam concatenados com pintura `"8"` em todos os triângulos. `_pintar_relevo` ignora partes `"inlay"` e `"vazado"` (o rebaixo fica no próprio filamento 1, sem pintura `"2"`).
- `visualizar_importado` → `_combinar_preview`: aplica a diferença booleana dos cortadores vazados sobre a base simplificada do preview; em falha, imprime `AVISO: rebaixo vazado ignorado no preview (...)` e segue com a base sem o rebaixo (fallback seguro). Partes `"vazado"` não são concatenadas ao preview; o restante (salientes/inlay) continua como antes. `info`/`_linhas_personalizacao` mostram `(vazado 0,8 mm)` (ou `(vazado)` se a profundidade não estiver disponível).

### Schema 6 e migração 4→5→6 (`nucleo/importar.py`)

- `SCHEMA_IMPORTADO = 6`; manifestos novos têm **22 campos** nos mesmos grupos do schema 5 (Peça: `nome`, `arquivo`; Nome: `superficie_nome`, `incluir_nome`, `texto_nome`, `nome_mm`, `nome_x`, `nome_y`, `acabamento_nome`; Logo: `superficie_logo`, `incluir_logo`, `logo`, `logo_mm`, `logo_x`, `logo_y`, `acabamento_logo`; QR Code: `superficie_qr`, `incluir_qr`, `qr`, `qr_mm`, `qr_x`, `qr_y`) e **5 parâmetros** (`escala`, `relevo_mm`, `vazado_profundidade_mm`, `fonte` tipo `"fonte"` com padrão `""`, `resolucao_relevo_px_por_mm`). `nome_mm` tem rótulo `"Tamanho do texto (mm)"`; as opções/ajudas de `acabamento_nome`/`acabamento_logo` dizem `"Vazado (rebaixo raso)"` e explicam que não é furo passante. `tipo_peca: "importado"`; **não** há `"template"` no manifesto novo (o template vem do perfil). Estado inicial (`_parametros_iniciais()`): `escala: 100`, `relevo_mm: 0.6`, `vazado_profundidade_mm: 0.8`, `fonte: ""`, `resolucao_relevo_px_por_mm: 6`; itens com `acabamento_nome`/`acabamento_logo: "filamento"`.
- `atualizar_modelos_importados(modelos_dir=None)` percorre pastas com `base.stl` + `modelo.json` e aplica passos em sequência via `_PASSOS_MIGRACAO`: schemas 0–3 → `_migrar_legado_ate_4` (recalcula manifesto e reescreve `dados.json` preservando valores/herdando `superficie`), schema 4 → `_migrar_4_para_5` (somente manifesto: insere `acabamento_nome`/`acabamento_logo`, atualiza rótulo/ajuda de `nome_mm`, transforma `fonte` em tipo `"fonte"`), schema 5 → `_migrar_5_para_6` (somente manifesto, **sem tocar em `dados.json`**: acrescenta `vazado_profundidade_mm` com padrão 0,8 se faltar ou atualiza a definição existente e atualiza os textos/ajudas/opções de `acabamento_nome`/`acabamento_logo`). Todos os passos garantem `schema_modelo: 1`, `motor: "malha"`, `layout: "flexivel"` e gravam `schema_importado: 6`. Modelos já em schema ≥ 6 mas sem as capacidades recebem apenas os três campos de capacidade; a operação é idempotente. Manifestos migrados preservam `template` antigo se já existia (apenas os novos não o trazem; o campo é ignorado pela geração via perfil).
- `servicos.importacao.atualizar_modelos_importados(cfg)` é chamado no início de `app.py`; falha geral vira `AVISO: não foi possível migrar modelos importados: ...` e o servidor sobe mesmo assim.
- **Defaults em estados antigos**: independentemente da migração de manifestos, `nucleo.estado.carregar_estado` mescla os defaults do manifesto (`parametros_padrao` e, em `parametros[]`, `default`/`padrao`) com o estado lido, sem sobrescrever chaves já salvas, de modo que um `dados.json` antigo (sem `vazado_profundidade_mm`) passe a exibir 0,8 na interface/API sem reescrita até o próximo salvamento.

## Frontend modular (`web/`)

A interface não usa bundler: `web/index.html` declara o `<script type="importmap">` apontando `three` para `/vendor/three.module.min.js`, carrega `/app.js` como `type="module"` e o entrypoint `web/app.js` apenas importa `./js/main.js`. Traz ainda um sprite SVG inline no início do `<body>` (`<symbol id="icone-...">` para cubo, importar, baixar, lixo, mais, expandir, recolher, fechar, sol, lua, camera-reset, zoom-in, zoom-out, menu, seta e alerta), usado pelos botões estáticos via `criarIcone(nome, classe)` (em `dom.js`; o botão de download em `geracao.js` usa `criarIcone('baixar')`), e um script inline no `<head>` que aplica o tema antes da primeira pintura. Em `web/js/` há 21 módulos ES (22 arquivos JS contando o entrypoint):

- Base: `main.js` (eventos e inicialização: chama `inicializarTema()`, `inicializarVisor3D()`, `carregarMiniaturas()`, `inicializarEventosPreview()`, `inicializarEventosGaleria()` e, após `carregarModelos()`, `gerarMiniaturasFaltantes()`), `api.js` (**único cliente HTTP**: `apiGet`, `apiPost`, `apiDelete`, `apiPostBlob`, `apiBeaconEstado`; todo POST envia `Content-Type: application/json`), `estado.js` (estado global, UI por modelo, snapshot, localStorage, `state.materiais`/`qualidades`/`perfis`/`perfilPadrao`/`perfilSelecionado`/`perfilPreferido`), `dom.js` (`els` com os novos elementos de tema, drawer, preview expandido e câmera; `criarIcone(nome, classe)` monta o `<svg><use href="#icone-...">`), `util.js`, `config.js` (chaves de storage `CHAVE_MODELO_SALVO`, `CHAVE_DESTINO_FACE`, `CHAVE_PERFIL_IMPRESSAO`, `CHAVE_TEMA = 'centroDeModelos.tema'` e `CHAVE_MINIATURAS = 'centroDeModelos.miniaturas3d'`; `TEMA_CLARO`/`TEMA_ESCURO`; `PREFIXO_CONTROLE_INCLUSAO = "incluir_"`, `DESTINOS_FACE`, `DESTINO_FACE_PADRAO`, `LIMITE_CLIQUE_PX = 3`, `LIMITE_CLIQUE_MS = 350`, `PERFIL_LIMPO_ID`/`PERFIL_LIMPO_FALLBACK`, prefixo de fonte não instalada), `tema.js` (`inicializarTema`, `alternarTema`, `aplicarTema`, `definirTema`, `temaAtual`), `modelo.js` (`normalizarModelo`, `modeloProtegido`, `eControleInclusao`, `gruposCondicionais`, `itemPadrao`, `resumoItem`, `normalizarOpcoesPerfil`, `normalizarMateriais`, `normalizarQualidades`, `derivarOpcoesDosPerfis`, `normalizarCatalogoPerfis`, `normalizarPerfis` preservando `material`/`qualidade`).
- Componentes em `web/js/componentes/`: `avisos.js` (toasts/confirmação), `persistencia.js` (salvamento com debounce + beacon ao fechar), `logos.js` (catálogo/upload), `fontes.js` (`/api/fontes`, opções/provisória/fallback), `campos.js` (renderização/coleta de campos, upload de logo, `tipo: "fonte"`; o fallback textual sem prévia ainda usa "📁"), `itens.js` (lista/formulário de itens, campos condicionais generalizados para qualquer checkbox `incluir_*` do mesmo grupo; chama `definirModoSelecao(false)` e `resetarVista3D()` em `selecionarItem`/`novoItem`, e `definirModoSelecao(false)` ao remover item), `galeria.js` (cartões com foto 3D, seleção, exclusão com `removerMiniatura(modelId)`, drawer responsivo com `abrirGaleria`/`fecharGaleria`/`estaGaleriaAberta`/`inicializarEventosGaleria` e atualização ao vivo pelo evento `centro-miniatura-atualizada`), `importacao.js` (upload/validação de STL/3MF), `preview.js` (somente 3D + modo expandido: `atualizarPreview`, `agendarPreview`, `renderizarPreview`, `renderizarDetalhesPreview`, `inicializarEventosPreview`, `estaExpandido`, `definirExpandido`, `alternarExpandido`; chama `agendarMiniaturaDoPreview(modeloId, vista)` a cada preview novo), `visor3d.js` (Three.js carregado dinamicamente, OrbitControls, modo explícito “Selecionar face”, destaque de faces, câmera persistente/relativa, `resetarVista3D`, `zoomCamera`, `gerarMiniatura3D`, controles flutuantes de zoom/reset), `miniaturas.js` (fotos 3D dos modelos cacheadas em `localStorage`: `carregarMiniaturas`, `miniaturaDoModelo`, `agendarMiniaturaDoPreview`, `gerarMiniaturasFaltantes`, `removerMiniatura`, `EVENTO_MINIATURA`), `perfis.js` (catálogo Material × Qualidade), `geracao.js` (gerar itens com `perfil: perfilId`, resultados com perfil e ZIP; download usa `criarIcone('baixar')`).

### Seleção de face no 3D (`web/js/componentes/visor3d.js`)

- `construirMalha(dados)` monta `BufferGeometry` não indexada (3 vértices por triângulo, `vertexColors`), com `idsPorTriangulo` vindo de `ids_faces`; `interacao = {facesPorIndice, idsPorTriangulo, totalFaces}` só existe se houver `faces` e `ids_faces` (vista `"malha"`). Destinos em `DESTINOS_FACE`: `nome` → `superficie_nome` (azul `#3b82f6`), `logo` → `superficie_logo` (violeta `#8b5cf6`), `qr` → `superficie_qr` (âmbar `#f59e0b`); padrão `qr`, persistido em `centroDeModelos.destinoFace3d`.
- **Modo explícito**: `visor.modoSelecao` começa `false` (modo girar). O botão `#visor3d-modo-face` (criado em `#visor3d-modos` quando a barra está visível) alterna `Selecionar face` ↔ `Selecionando face (Esc cancela)` com `aria-pressed`, classe `ativa`, cursor `crosshair` (`sincronizarModoSelecaoUI`) e dica contextual. `definirModoSelecao(ativo)`/`alternarModoSelecao()` mantêm botão, cursor, dica e `aria-label` em sincronia; `aoKeyDown3D` cancela com `Esc`/`Escape`.
- **Clique válido** (`aoPointerDown3D`/`aoPointerMove3D`/`aoPointerUp3D`): no modo girar, qualquer `pointerup` retorna sem selecionar. No modo selecionar, só conta se: ponteiro primário/botão esquerdo (ou toque); não houve segundo ponteiro/botão durante o gesto (`aoPointerDownJanela3D` cancela); deslocamento `<= 3 px` (`LIMITE_CLIQUE_PX`); duração `< 350 ms` (`LIMITE_CLIQUE_MS`); soltou dentro do canvas; e `controlesMudaramDesde(inicio)` é falso (flag `controlesMudaram` do evento `change` do OrbitControls e comparação de azimute/polar/distância com tolerância). Arrastar continua girando sem selecionar.
- `tratarCliqueFace3D` faz raycast em `visor.malha`, mapeia `intersection.faceIndex` → `idsPorTriangulo[faceIndex]`; sem interseção não altera; `-1` mostra `Nenhuma face detectada neste ponto.` e não altera; face válida chama `aplicarFaceNoItem`, que grava `String(faceId)` no campo `superficie_*` do destino ativo, re-renderiza o formulário, agenda salvamento/preview (`aoEditarItem`) e mostra toast `<Destino>: <rótulo>`. Se o valor já era o mesmo, só informa. Se aplicou (`aplicou === true`), `aoPointerUp3D` chama `definirModoSelecao(false)` (volta ao modo girar); clique sem face mantém o modo ativo.
- **Reset do modo**: `limparCenaVisor()`, `renderizar3DSeNecessario()` (nova cena/preview), `atualizarBarra3D()` quando a barra deixa de ser visível (troca de modelo/sem faces/overlay), `selecionarItem`/`novoItem` em `itens.js` (troca/criação de item) e remoção de item chamam reset/`definirModoSelecao(false)`; não há abas (o visualizador 3D é sempre visível).
- **Destaque**: `atualizarDestaque3D()` cria o grupo `DestaqueFaces` com um mesh translúcido por face atual (opacidade 0,5 no destino ativo, 0,18 nos demais, `depthWrite: false`, `polygonOffset`, `raycast` desativado); atualizado ao mudar item/face/destino/cena e removido por `removerDestaque3D()`/`limparCenaVisor()`.
- Modelos com vista `"placa"` (o `chaveiro_qr`) não têm `faces`/`ids_faces` e nunca mostram a barra nem o botão.

### UI e contrato de perfis (`web/index.html`, `perfis.js`, `modelo.js`, `geracao.js`)

- `web/index.html` tem, dentro de `.perfil-campos` na área "Gerar arquivos .3mf", dois selects: `#seletor-material` (rótulo "Material") e `#seletor-qualidade` (rótulo "Qualidade"), em grid de 2 colunas (1 coluna em telas estreitas via `style.css`), mantendo `#perfil-descricao` e `#perfil-aviso` (aviso de falha/fallback).
- `perfis.js::carregarPerfis()` chama `GET /api/perfis`, normaliza com `normalizarCatalogoPerfis` (aceita respostas antigas/parciais derivando listas de `perfis` ou do id `material_qualidade`), guarda `state.materiais`, `state.qualidades`, `state.perfis` e `state.perfilPadrao` (padrão `abs_normal`). Em falha de API, cai no fallback local `limpo` (`PERFIL_LIMPO_FALLBACK`) com aviso em `#perfil-aviso` (a geração continua funcionando com `limpo`).
- `renderizarSeletorPerfis()` preenche os dois selects no modo grade (material/qualidade) e compõe `id = ${material}_${qualidade}`; sem grade (fallback/legado), o primeiro select lista os perfis diretamente e o segundo fica desabilitado. Preferência: escolha explícita na sessão (`state.perfilAlterado`) > `localStorage` (`centroDeModelos.perfilImpressao`) > `state.perfilPadrao` > `limpo` > primeiro; se a preferência for inválida, usa `abs_normal`/perfil válido. `selecionarPerfilNoCatalogo` persiste o **id combinado** em `CHAVE_PERFIL_IMPRESSAO`, sincroniza os dois selects e atualiza a descrição (`descricao` do combo ou `descricao material · descricao qualidade`). `perfilSelecionadoAtual()` devolve o id combinado atual; `nomeDoPerfil(id, nomeInformado)` mostra “ABS — Normal” (via catálogo, compõe com material/qualidade se preciso, ou o id).
- `geracao.js` mantém o payload `"perfil": perfilId` em `POST /api/modelos/<id>/gerar` e exibe `Perfil: <nome>` nos resultados (preferindo `perfil_nome` da resposta; se algum resultado trouxer perfil diferente do cabeçalho, mostra também no cartão); o botão `#btn-baixar-zip` continua enviando `POST /api/zip` e salvando `chaveiros.zip`.

### Tema claro/escuro (`web/js/tema.js`)

- `tema.js` aplica o tema em `<html data-tema="claro|escuro">` (`aplicarTema`, `definirTema`, `alternarTema`, `temaAtual`, `inicializarTema`). A preferência fica em `localStorage` (`CHAVE_TEMA = 'centroDeModelos.tema'`); sem preferência salva, segue `prefers-color-scheme` e acompanha mudanças do sistema. O botão `#btn-tema` no cabeçalho alterna (ícone de lua no claro, sol no escuro) e atualiza `aria-pressed`, `aria-label`, `title` e `meta[name="theme-color"]`. Um script inline no `<head>` de `index.html` lê a mesma chave e aplica `data-tema` antes da primeira pintura (evita FOUC). O CSS (`style.css`) usa tokens em `:root` (claro) e `:root[data-tema="escuro"]` (escuro), com `color-scheme` por tema e sem cores hard-coded fora dos tokens.

### Modo expandido do 3D (`preview.js` + CSS `.expandida`)

- `#btn-expandir-preview` ("Expandir"/"Recolher", `aria-pressed`) chama `alternarExpandido()`/`definirExpandido()`; a classe `.expandida` em `#preview-caixa` transforma a caixa em um overlay fixo quase em tela cheia, com `#preview-expandido-topo`, `#btn-fechar-expandido`, `#preview-scrim` e `body.preview-expandida`; `#preview-caixa` ganha `role="dialog"`, `aria-modal` e foco gerenciado (vai para o botão fechar ao expandir e volta ao botão Expandir ao recolher). Os detalhes (`info`/avisos/arquivo sugerido) ficam fora do overlay. Atalhos registrados em `inicializarEventosPreview()`: `F` alterna expandir/recolher; `Esc` fecha o overlay quando não está no modo "Selecionar face" nem há diálogo aberto. O preview do backend ainda devolve `frente`/`verso`, mas `preview.js` trata somente `vista3d` (além de cabeçalho, detalhes e expansão).

### Câmera persistente e miniaturas 3D

- **Câmera**: `visor3d.js` guarda `visor.centro`/`visor.raio`; `capturarCameraRelativa()` captura `{direcao, fator, alvoOffset}` (o `fator` é normalizado pela distância padrão do aspecto atual) e `configurarCamera(centro, raio, relativa)` reaplica a pose após reconstruir a cena. Editar campos/parâmetros do mesmo item mantém exatamente o ângulo/zoom que o usuário estava vendo. `redimensionarVisor()` reaplica a pose normalizada quando o aspecto muda (expandir/recolher, redimensionar a janela) para o modelo continuar inteiro na tela. A câmera volta à vista padrão (`resetarVista3D()`) ao trocar/criar item (`selecionarItem`/`novoItem` em `itens.js`), ao trocar/excluir modelo (`limparCenaVisor()` zera `centro`/`raio`), pelo botão `#btn-camera-reset` ou pela tecla `R`. Controles flutuantes `.visor3d-camera`: `#btn-camera-zoom-in`, `#btn-camera-zoom-out` e `#btn-camera-reset` (`zoomCamera(fator)`).
- **Miniaturas ("fotos" 3D)**: `gerarMiniatura3D(vista, opcoes)` em `visor3d.js` renderiza a vista em um `WebGLRenderer` offscreen (224 px, PNG com fundo transparente; fallback de 160 px se a data URL passar de 600 KB) e devolve um data URL. `componentes/miniaturas.js` agenda a geração a cada preview novo (`agendarMiniaturaDoPreview(modeloId, vista)`, chamado por `preview.js`, com debounce ~700 ms e hash da vista para evitar regenerar) e gera em segundo plano as faltantes no início (`gerarMiniaturasFaltantes()` em `main.js` após `carregarModelos()`; ignora o modelo aberto e faz `POST /api/modelos/<id>/preview` do primeiro item). Cache em `localStorage` na chave `CHAVE_MINIATURAS = 'centroDeModelos.miniaturas3d'`, no formato `{ "<modelId>": { "d": "<dataUrl>", "h": "<hash>", "t": <timestamp> } }` (máx. 30 entradas; em falta de cota descarta as mais antigas). `removerMiniatura(modelId)` é chamada ao excluir o modelo. O evento `window` `centro-miniatura-atualizada` (`EVENTO_MINIATURA`, detail `{modelId, dataUrl}`) atualiza ao vivo os cartões e o cabeçalho. Prioridade do ícone na galeria e no cabeçalho do modelo: foto 3D gerada (`miniaturaDoModelo`) → `miniatura` do manifesto → texto `icone`/inicial. Marcadores: cartão `.cartao-icone.cartao-icone-miniatura > img.cartao-miniatura`; cabeçalho `.modelo-icone.modelo-icone-foto > img.modelo-icone-img`.

### Responsividade e drawer da galeria

- Breakpoints em `web/style.css`: **≥1280 px** — galeria fixa de 272 px + editor + preview (coluna lateral `minmax(430px, 46%)`, cena 3D com altura `clamp(380px, 56vh, 660px)`, coluna lateral sticky com rolagem própria); **≤1279 px** — a galeria vira drawer off-canvas (`#btn-abrir-galeria` no cabeçalho, `#btn-fechar-galeria`, `#scrim-galeria`, classe `.aberta` em `#coluna-galeria`, `body.galeria-aberta`; `Esc`, clique no scrim ou selecionar um modelo fecham; o foco vai para o botão fechar e volta ao botão abrir ao abrir/fechar — `abrirGaleria`, `fecharGaleria`, `estaGaleriaAberta`, `inicializarEventosGaleria` em `galeria.js`); **≤1023 px** — uma coluna, `.coluna-lateral { display: contents }` e `.painel-preview` fica sticky no topo enquanto o formulário rola por baixo (nos detalhes, só os avisos ficam visíveis); **≤640 px** — cabeçalho compacto, grades em uma coluna, overlay expandido em tela cheia e alvos de toque maiores. Testado sem overflow horizontal em 390, 820 e 1440 px.

`web/index.html` e `web/style.css` concentram a marcação e os estilos; o estado de preferências (modelo, destino de face 3D, perfil e tema) e o cache de miniaturas 3D ficam em `localStorage`. O estado dos modelos é salvo na API (`POST /api/modelos/<id>/estado`) com debounce e uma última tentativa via `sendBeacon`.

## Segurança local

O app foi projetado para uso local em loopback, não para exposição na internet:

- **Bind padrão**: `127.0.0.1:8765`. Alterar `--host` para `0.0.0.0` expõe a API na rede local e deve ser feito com cautela.
- **Host (DNS rebinding)**: `hosts_permitidos` aceita `localhost`, `127.0.0.1`, `::1`, o host configurado (exceto `0.0.0.0`/`::`/vazio), `allowed_hosts` e variáveis extras (`CENTRO_HOSTS_EXTRAS`, `GERADOR_HOSTS_EXTRAS`, `CENTRO_MODELOS_HOSTS`, `CENTRO_MODELOS_HOSTS_EXTRAS`, `HOSTS_EXTRAS`, separadas por vírgula/ponto e vírgula/espaço). `Host` ausente ou fora da lista → 403.
- **Origin**: em `POST`/`DELETE`, se `Origin` estiver presente, precisa ser `http://` e ter hostname e porta iguais ao cabeçalho `Host` (porta padrão 80 quando ausente); `null`/malformado/divergente → 403. Requisições sem `Origin` (ex.: `curl`) passam.
- **Content-Type**: todo `POST` exige `application/json` (parâmetros após `;` são aceitos); caso contrário 415. O servidor rejeita `Transfer-Encoding`, valida `Content-Length` e o limite de 90 MB, decodifica UTF-8 e exige objeto JSON raiz.
- **Caminhos**: ids de modelo/perfil validados por `[A-Za-z0-9_-]+`; estáticos, `/saida/`, `/logos/` e templates resolvidos com `safe_join`: decodifica percent-encoding repetido (até 3 vezes), rejeita NUL, `\`, caminhos absolutos/drives, segmentos `.`/`..` e valida contenção por `realpath`/`commonpath` (`esta_dentro`). Escape em estáticos/logos/saída vira 404; o ZIP aceita somente basenames existentes em `saida/`; logos usam slug + extensão allowlist (`.svg`, `.png`, `.jpg`, `.jpeg`, `.webp`) e limite de 10 MB decodificados; materiais/qualidades exigem id válido e igual ao nome do arquivo; o cache de perfis só grava dentro de `cfg.perfis_cache_dir`.
- **Cabeçalhos**: todas as respostas incluem `X-Content-Type-Options: nosniff` e `Cache-Control: no-store`; `/logos/*.svg` recebe `Content-Security-Policy: sandbox`.
- **Estado e arquivos**: estado sempre dentro da pasta do modelo, gravação atômica e lock por modelo; ZIP em arquivo temporário removido ao final; upload de logo gravado atomicamente (temporário + `os.replace`); cache de template com lock + `tempfile` + `os.replace`; JSONs de perfil/base são somente leitura em runtime.
- **Plugins e assets**: `gerador.py` é código local executado no processo do servidor — só adicione modelos confiáveis. Logos em plugins são restritas a `logos/` (`caminhos.caminho_logo`); fontes a `fontes/` + diretórios de sistema/override (`nucleo.fontes.resolver_fonte`); modelos importados têm `dados.json` dentro da pasta do modelo.
- **Exclusão**: `DELETE /api/modelos/<id>` só remove a pasta do modelo dentro de `modelos/`; `chaveiro_qr` e manifestos com `"protegido": true` são bloqueados; caches são invalidados.
- **Segredos**: o projeto não precisa de credenciais; `.env`, `saida/` (incluindo `.cache_perfis/`) e arquivos temporários/logs estão no `.gitignore`.

## Testes e CI

- `tests/` usa pytest; `pyproject.toml` define `testpaths = ["tests"]`, `addopts = "-q"`, `pythonpath = ["."]`, Python alvo 3.12.
- Arquivos: `test_http.py` (estáticos, Host/Origin/Content-Type, limites de corpo, endpoints completos incluindo o contrato de `/api/perfis` e perfis antigos → 400, upload de logo), `test_servicos.py` (catálogo, perfis, logos, ZIP, importação, estado, geração, CLI), `test_estado.py` (caminho seguro, atomicidade/concorrência, hooks, legado, merge de defaults do manifesto), `test_plugins_validacao.py` (cache/validação de plugin e manifestos), `test_caminhos_cache.py` (`safe_join`, LRU, invalidação global), `test_fontes.py` (API/cache/resolução/fallback), `test_chaveiro_padroes.py` (manifesto/estado/parâmetros padrão, `vazado_profundidade_mm`), `test_chaveiro_vazado.py` (vazado como rebaixo raso no chaveiro, limite por espessura, preview cinza, fonte), `test_importado_vazado.py` (schema 6, vazado raso com limite local, preview/geração, migração 4→6 e 5→6 preservando `dados.json`), `test_malha_rebaixo.py` (`malha_extrusada` com 3 níveis de Z, watertight, pintura do fundo, validações), `test_perfis_impressao.py` (catálogo/ordem/nomes, novo material sem mudar código, montagem base→material→qualidade→regras, operadores/condições, 9 combos, cache/invalidação/thread-safety, regras de chaveiro/importado/brim, fachada `nucleo.modelos`, posicionamento automático na mesa e fallback/limpo). Total atual: **114 passed, 1 skipped** (symlink no Windows).
- Use `tmp_path`, `Configuracao(raiz=...)` e `rodar_servidor`/`requisitar` de `tests/conftest.py` (a fixture `cfg` copia `perfis/` do projeto para a raiz temporária); não dependa de rede nem de caminhos absolutos da máquina.
- Lint com ruff (`E`, `F`, `W`; `line-length = 120`, `ignore = ["E501"]`; exclui `web/vendor`, `modelos/importado_*`, `saida`, caches). Exceções pontuais para código legado ficam em `[tool.ruff.lint.per-file-ignores]`.
- O workflow `.github/workflows/ci.yml` roda em `ubuntu-latest` e `windows-latest` com Python 3.12 e 3.13: instala `requirements.txt` + `requirements-dev.txt`, executa `python -m ruff check .` e `python -m pytest`, com `MPLBACKEND=Agg` e `PYTHONUTF8=1` e cache de pip.

## Onde adicionar

### Novo campo de um tipo existente

1. Declare o campo em `campos[]` (por item) ou `parametros[]` (global) no `modelo.json`, com `id`, `rotulo`, `tipo`, `grupo`, `padrao`, `obrigatorio`, etc., e rode `python -m pytest` (o teste `test_validar_manifestos_reais` valida os manifestos reais).
2. No `gerador.py`, leia `parametros.get("<id>")` ou `item.get("<id>")`, aplique valor padrão para estados antigos, valide e use em `visualizar` e `gerar`.
3. O frontend renderiza o campo automaticamente via `web/js/componentes/campos.js` (`criarCampoFormulario`), com valor inicial de item em `web/js/modelo.js` (`itemPadrao`) e agrupamento em `anexarCamposAgrupados`. Qualquer checkbox `incluir_*` controla a visibilidade dos demais campos do mesmo grupo via `eControleInclusao`/`gruposCondicionais` (`web/js/modelo.js`).
4. Para campos novos em modelos importados, incremente `SCHEMA_IMPORTADO` em `nucleo/importar.py`, adicione um passo em `_PASSOS_MIGRACAO` (só manifesto quando possível, sem reescrever `dados.json`) e atualize `_campos_importado`/`_parametros_importado`/`_item_inicial`/`_parametros_iniciais`. Para um novo parâmetro global que deva aparecer em estados antigos, ele também pode entrar em `parametros_padrao`/`parametros[]` (o merge de defaults em `nucleo.estado` cobre os ausentes).
5. Documente o campo em `AGENTES.md` quando o comportamento for relevante.

### Novo tipo de campo (exemplo: `fonte`)

1. Adicione o tipo em `TIPOS_CAMPO` (`nucleo/validacao.py`) e descreva as chaves extras (como `opcoes`, `min`/`max`/`passo`, `multilinha`).
2. Em `web/js/componentes/campos.js`, implemente a renderização/coleta (para `fonte`, apoiado em `componentes/fontes.js` e no endpoint `GET /api/fontes`) e, se precisar, estilos em `web/style.css`.
3. Se o tipo exigir fonte de dados/arquivo, crie a rota em `servidor/rotas/` (registrada em `servidor/rotas/__init__.py`), o serviço em `servicos/` e a lógica pura em `nucleo/` (como `fontes` → `GET /api/fontes` → `nucleo.fontes.listar_com_padrao`; `logo` → `POST /api/logos` → `logos/<arquivo>`).
4. O plugin continua responsável por converter/validar o valor; para caminhos (logos, fontes, estado) use os helpers seguros do núcleo (`caminhos.caminho_logo`, `fontes.resolver_fonte`, `estado.caminho_estado`). Mantenha compatibilidade com manifestos e estados antigos.
5. Cubra com testes em `tests/` e documente o tipo em `AGENTES.md`.

### Novo material, qualidade ou regra de impressão

1. **Material/qualidade**: crie `perfis/materiais/<id>.json` ou `perfis/qualidades/<id>.json` com `id` igual ao nome do arquivo, `nome`, `ordem`, `descricao` e `ajustes` (chaves de `project_settings.config`). Sem mudança de código; o catálogo e a API se atualizam sozinhos e o cache é invalidado por hash de conteúdo.
2. **Regra**: acrescente um objeto em `perfis/regras.json` com `id`, `descricao`, `quando` (chaves do contexto de `servicos/regras_impressao.py`, operadores suportados) e `ajustes`. Lembre que as regras rodam depois de base → material → qualidade, combinam condições com AND e as últimas que casarem vencem.
3. **Novo sinal de contexto**: adicione o campo em `servicos/regras_impressao.py::contexto_peca` (determinístico, sem IA/slicer), documente nesta seção (fonte única de perfis/regras) e cubra em `tests/test_perfis_impressao.py`. Se o sinal depender de malha, reutilize o cache `_CACHE` por `(caminho, mtime_ns, tamanho)` e trate ausência/falha retornando valores neutros.
4. Se mudar o formato do `base.3mf` ou a forma de substituir `Metadata/project_settings.config`/posicionamento, revise `nucleo/tresmf.py` e os testes de posicionamento em `test_perfis_impressao.py`.

### Nova rota ou serviço

1. Crie um módulo em `servidor/rotas/` com views finas e `ROTAS = [(metodo, regex, view), ...]`; adicione o módulo à tupla `_MODULOS` em `servidor/rotas/__init__.py` (rotas catch-all de arquivos por último).
2. Implemente o caso de uso em `servicos/` usando `cfg` (`Configuracao`) e levantando erros de `nucleo.erros` (`Validacao`, `NaoEncontrado`, `Conflito`, etc.) para o mapeamento automático de status.
3. Coloque a lógica pura/segura em `nucleo/`, sem HTTP. Se precisar de cache, use `nucleo.cache.CacheLRU` registrado e invalide por caminho quando aplicável.
4. Adicione testes em `servidor/`/`servicos/` (`tests/test_http.py`, `tests/test_servicos.py`) e atualize a tabela de endpoints neste documento (fonte única), ajustando links nos demais sem duplicar.

### Novo modelo

Siga [`../AGENTES.md`](../AGENTES.md) (seções 2–4 para o contrato e 5–9 para o fluxo manual, exemplo `placa_nome` e checklist). Para modelos importados, use `POST /api/importar` ou `nucleo.importar.importar_modelo`; para um esquema novo de importado, incremente `SCHEMA_IMPORTADO` e registre o passo em `_PASSOS_MIGRACAO`.

### Nova fonte

Coloque o `.ttf`/`.otf` em `fontes/` com o arquivo de licença (a pasta hoje contém apenas `README.md`; o aplicativo também lista fontes do sistema); a descoberta é automática (`GET /api/fontes` prioriza fontes empacotadas como padrão). Não edite manifestos para listar fontes; declare apenas campos/parâmetros `"tipo": "fonte"`. Para diretórios extras, use `CENTRO_MODELOS_FONTES_DIRS` (separado por `os.pathsep`).
