# Aurora Design System v1

Fonte única: `design/aurora-ds/aurora-ds.css`. As cópias nas aplicações são geradas por `python -B ops/dev/ds_check.py --sync`. O teste `ops/test_design_system.py` falha se uma cópia divergir da fonte.

## Marca e nomenclatura

- **Aurora** é a marca comercial. **Aurora OS** é o sistema tecnológico central.
- **Superfícies comerciais** (chat, apps): o símbolo oficial, sem alterações, seguido da palavra "Aurora" composta em texto.
- **Superfícies de sistema** (painel de administração, instalador, Supervisor): o logótipo completo "Aurora OS", sem alterações.
- **Derivados do logótipo:** são só recortes e redimensionamentos dos píxeis originais. Nada é redesenhado nem recolorido.
- **Ficheiros do cliente:**
  - `aurora-mark.webp` (96 px);
  - `aurora-mark-256.webp`;
  - `favicon.png` (64 px);
  - `apple-touch-icon.png` (180 px).
- **Tema claro:** o símbolo mantém-se legível tal como está. A palavra que acompanha o símbolo é texto, por isso adapta-se ao tema. O logótipo "Aurora OS" tem a palavra quase branca e só deve ser usado sobre fundo escuro.

## Cores

- **Tokens:** `--au-*`. Há dois temas, claro e escuro.
- **Escolha do tema:** sem preferência guardada, segue o sistema (`prefers-color-scheme`). Pode ser forçado com `<html data-theme="light|dark">`.
- **No cliente:** a escolha Auto/Claro/Escuro fica guardada no aparelho (`localStorage.aurora_theme`). É aplicada antes da primeira pintura, para evitar o clarão de tema errado.
- **Cores da marca:** azul, índigo, violeta, rosa e pêssego, tiradas do símbolo. São decorativas e nunca são usadas sozinhas para texto.
- **Contraste:** todos os pares de texto e fundo têm contraste de pelo menos 4,5:1 (WCAG 2.2 AA), nos dois temas. O mínimo medido é 4,81, no texto branco sobre o botão principal escuro. O relatório está em `evidence/design/contrast_report.json`.

## Tipografia

- **Tipos de letra:** só os do sistema operativo (SF Pro, Segoe UI Variable, Roboto, entre outros). Não há fontes web, por isso não há licenças de fontes nem pedidos externos, e a política de segurança fica `default-src 'self'`.
- **Escala:** 12 · 13,5 · 15 · 17 · 22 · 30 px.
- **Entrelinha:** 1,6.
- **Títulos:** espaçamento entre letras de −0,02 em.

## Espaço, raios e elevação

- **Espaço:** 4 · 8 · 12 · 16 · 24 · 32 · 48 px.
- **Raios:** 8 · 12 · 18 · 26 px, mais o raio total.
- **Sombra e brilho** definidos por tema (`--au-shadow`, `--au-glow`).

## Movimento

- **Durações:** 120, 200 e 320 ms.
- **Curvas:** `cubic-bezier(.2,.8,.2,1)` e `(.16,1,.3,1)`.
- **Animações base:** `au-rise` (entrada de mensagens e diálogos), `au-fade` e `au-pulse` (indicador de geração).
- **Movimento reduzido:** com `prefers-reduced-motion: reduce`, todas as animações e transições passam a 1 ms.

## Iconografia

- **Desenho:** sprite SVG próprio, desenhado para a Aurora, numa grelha de 24 unidades, com traço de 1,75 e `currentColor`.
- **Ícones:** mais, pesquisa, enviar, parar, menu, exportar, ajustes, ligação, sol, lua, ecrã, lixo, editar, regenerar e copiar.
- **Bibliotecas:** não usa nenhuma biblioteca de ícones de terceiros.

## Componentes (só os que existem e funcionam)

- **Botões:** `au-btn`, com as variantes `--ghost`, `--quiet`, `--danger`, `--sm` e `--icon`.
- **Formulários:** campos `au-field` e etiquetas `au-label`.
- **Etiquetas de estado:** `au-chip`, com a variante `--warn`.
- **Controlo segmentado:** `au-seg`, usado na escolha do tema.
- **Diálogos:** `au-dialog`.
- **Acessibilidade e ícones:** texto só para leitores de ecrã `au-sr` e ícones `au-icon`.

Não há componentes para imagem, vídeo, áudio ou artefactos. Esses motores ainda não existem (MISSING), e a regra é não haver botões fictícios.

## Acessibilidade

- **Foco:** contorno visível com `:focus-visible` em todos os controlos.
- **Nomes acessíveis:** todos os botões só com ícone têm `aria-label`.
- **Leitores de ecrã:** etiquetas escondidas para os campos; o registo de mensagens anuncia as respostas novas (`aria-live="polite"`).
- **Contraste:** AA, verificado por teste.
- **Movimento:** respeita a preferência de movimento reduzido.
- **Áreas de toque no telemóvel:** 34 a 40 px. O ideal são 44 px; está pendente.

## Estado

- **Cliente novo `apps/aurora-universal/web`:** aplicado. Verificado com inferência real nos dois temas (`evidence/ui_universal_{dark,light}_2026-12-09.json`).
- **Capturas de layout com dados de demonstração** (não são inferência real): `evidence/design/ds_*.png`.
- **Painel de administração (`dashboard/index.html`):** tem agora tema claro e tema escuro, com deteção do tema do sistema.
  - **Alteração:** um único bloco, acrescentado a seguir ao estilo existente. As regras anteriores ficaram iguais, e nenhum PR (#1, #2, #3) tinha alterado este ficheiro.
  - **Tipografia:** passou a ser a do Design System.
  - **Botão "Tema":** fica no cabeçalho e alterna entre Auto, Claro e Escuro. A escolha é guardada no aparelho.
  - **Logótipo "Aurora OS":** mantém-se sem alterações. No tema claro, o cartão principal continua escuro e o logótipo da barra lateral fica sobre um mosaico escuro. É assim que se mantém legível sem mexer na imagem.
  - **Testes do painel:** dashboard_ui 30/30 e auth_ui 11/11, antes e depois da alteração; depois da alteração correram no tema claro (o tema por omissão do browser de teste). O versions_ui não corre neste ambiente, porque falta git ao teste (o mesmo acontece na base).
  - **Integridade:** o hash do ficheiro foi atualizado no manifesto.
  - **Pendente:** este é um componente do Core e precisa da revisão do proprietário antes de ser instalado no Acer.
  - **Defeitos que já existiam** e ficaram por corrigir, por pertencerem ao Core: a página de chaves mostra o texto "null"; há uma faixa no fundo das páginas longas; há pedidos que dão 404 na consola.
- **`apps/aurora-chat` (ConstruPilot):** não alterado, para preservar a identidade e as integrações da ConstruPilot.
