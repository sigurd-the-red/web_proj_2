# Exalted Chronicle — Gerenciador de Campanhas de Exalted 1ª Edição
 
Aplicação web em Flask baseada no site do Trabalho 1 do grupo. Ela mantém o visual escuro com detalhes dourados, os textos de lore e de mecânica, as categorias do construtor de personagens Solares e os locais do mapa de Creation, e acrescenta contas de usuário, fichas de personagem salvas no banco de dados, campanhas, ferramentas para o Narrador (Storyteller), sessões, notas, NPCs e um rolador de dados d10 com atualizações em tempo real.
 
- Aplicação no PythonAnywhere: https://gustavteixeira.pythonanywhere.com/
 
---
 
## 1. Preâmbulo
 
### Nome do grupo
 
Exalted
 
### Componentes do grupo e divisão de tarefas
 
Gustavo Teixeira — Validação, Supervisão, Investigação, Administração do projeto, Escrita (revisão e edição), CI e Deploy.
 
Miguel Enne — Software (implementação do aplicativo), Investigação e Escrita (revisão e edição).
 
Pedro Chaboudt — Conceitualização, Metodologia, Software (implementação do aplicativo), Recursos, Escrita (rascunho original) e Investigação.
 
A divisão segue a taxonomia CRediT (Contributor Roles Taxonomy). Na implementação do aplicativo, a parte de software ficou com Miguel Enne e Pedro Chaboudt; Pedro também concebeu a proposta e a metodologia e reuniu os recursos (textos, mapa e regras do site original); Gustavo Teixeira cuidou da administração do projeto, da validação do que foi entregue e da publicação da aplicação.
 
 ## 2. Organização da aplicação
 
### Visão geral da arquitetura
 
A aplicação usa o padrão de fábrica (`create_app`) e é dividida em blueprints, um por área funcional. As regras de negócio mais pesadas ficam em módulos próprios (`sheet.py`, `realtime.py`, `events.py`, `access.py`), de forma que as rotas fiquem curtas. O banco é SQLite por padrão e as tabelas faltantes são criadas na inicialização com `db.create_all()`.
 
As atualizações em tempo real usam o padrão Observer: no servidor, o `EventBus` (em `events.py`) é o sujeito e observadores registrados gravam cada mudança numa tabela de eventos; no navegador, o `LiveChannel` (em `live_updates.js`) consulta esse histórico a cada poucos segundos e substitui apenas os painéis que ficaram desatualizados.
 
### Estrutura de diretórios
 
```text
web_proj_2/
├── app/
│   ├── __init__.py
│   ├── extensions.py
│   ├── forms.py
│   ├── models.py
│   ├── access.py
│   ├── sheet.py
│   ├── events.py
│   ├── realtime.py
│   ├── blueprints/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── auth.py
│   │   ├── characters.py
│   │   ├── campaigns.py
│   │   └── sessions.py
│   ├── templates/
│   │   ├── base.html
│   │   ├── home.html
│   │   ├── mechanics.html
│   │   ├── map.html
│   │   ├── dashboard.html
│   │   ├── auth/
│   │   ├── characters/
│   │   ├── campaigns/
│   │   ├── sessions/
│   │   └── errors/
│   └── static/
│       ├── css/styles.css
│       ├── js/
│       └── assets/exalted_map.jpeg
├── tests/
├── .github/workflows/tests.yml
├── config.py
├── run.py
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt
├── .gitignore
└── README.md
```
 
Durante a execução também é criado o diretório `instance/`, com o banco SQLite (`instance/exalted.db`) e os logs (`instance/logs/`). Ele não vai para o GitHub (está no `.gitignore`).
 
### Arquivos da raiz
 
`run.py` — ponto de entrada. Cria a aplicação com `create_app()` e a expõe como `app`; é o arquivo importado pelo WSGI do PythonAnywhere. Rodando `python run.py`, o servidor de desenvolvimento sobe apenas em `127.0.0.1:5000`.
 
`config.py` — classe `Config` com as configurações lidas de variáveis de ambiente (via python-dotenv): `SECRET_KEY`, `LOG_LEVEL` (padrão `DEBUG`), `TIMEZONE` (padrão `America/Sao_Paulo`), `DATABASE_URL` (padrão SQLite em `instance/exalted.db`) e `SESSION_COOKIE_SECURE`. Também define cookies `HttpOnly` e `SameSite=Lax` e desliga o limite de tempo do token CSRF
 
`requirements.txt` — dependências da aplicação: Flask, Flask-SQLAlchemy, Flask-WTF, Flask-Login, email-validator, python-dotenv e tzdata.
 
`requirements-dev.txt` — dependências de desenvolvimento, usadas para rodar os testes (pytest).
 
`pytest.ini` — configura o pytest (diretório `tests/` e caminhos de importação).
 
`.gitignore` — ignora `.env`, ambientes virtuais, caches, o banco SQLite e os logs.
 
`.github/workflows/tests.yml` — GitHub Actions: instala as dependências e roda o pytest a cada push e pull request.
 
### Diretório `app/` — núcleo da aplicação
 
`__init__.py` — fábrica `create_app()`. Carrega a configuração, cria a pasta `instance/` e a de logs, inicia as extensões, registra os observadores de eventos, cria as tabelas, registra os blueprints, define o filtro de template `localtime` (converte UTC para o fuso configurado), as páginas de erro 403, 404 e 500 e o log rotativo.
 
`extensions.py` — instâncias compartilhadas de `SQLAlchemy` (`db`), `LoginManager` (`login_manager`) e `CSRFProtect` (`csrf`), para evitar importações circulares.
 
`models.py` — os models do banco:
- `User`: conta do usuário, com senha guardada apenas como hash.
- `Character`: ficha de personagem Solar (Caste, conceito, Nature, Anima e a ficha completa em JSON).
- `Campaign`: campanha, com código de convite único; o criador é o Narrador.
- `CampaignMembership`: participação de um usuário numa campanha (papel de jogador ou Narrador) e o personagem escolhido.
- `SessionRecord`: sessão agendada de uma campanha.
- `SessionPresence`: quem está presente na tela ao vivo de uma sessão.
- `SessionNote`: nota de sessão, visível ao grupo ou só ao Narrador.
- `NPC`: personagem do Narrador.
- `RollRecord`: rolagem de dados guardada (parada, dificuldade, dados, sucessos, botch).
- `ChangeEvent`: histórico de mudanças consultado pelas páginas abertas para se atualizarem.
 
`forms.py` — os formulários Flask-WTF listados no preâmbulo. Os pontos dinâmicos da ficha (atributos, habilidades etc.) não são campos do formulário: são lidos e validados em `sheet.py`.
 
`access.py` — funções de controle de acesso reutilizadas pelos blueprints: `campaign_membership` (devolve 403 para quem não participa da campanha), `require_storyteller` (exige o papel de Narrador) e `populate_character_choices` (preenche a lista de personagens do usuário nos formulários).
 
`sheet.py` — regras da ficha de personagem: grupos de atributos, habilidades por Caste e virtudes; validação, no servidor, dos orçamentos de pontos (prioridades 8/6/4, 20 pontos extras de habilidades, limites de Vontade, Essência e Virtudes); e funções que montam os dados do editor da ficha.
 
`events.py` — o padrão Observer no servidor. A classe `EventBus` publica eventos por tópico (`roster`, `notes`, `rolls` e `presence`). Os observadores `record_change` (grava um `ChangeEvent` na mesma transação da mudança) e `log_change` (registra uma linha de debug) são registrados em `register_default_observers()`.
 
`realtime.py` — suporte ao modo ao vivo: execução da rolagem de dados (`perform_roll`), controle de presença com janela de 30 segundos (`touch_presence`, `active_members`), paginação do histórico de rolagens (20 por página), filtro de notas visíveis e renderização dos painéis atualizáveis (`render_panel`).
 
### Diretório `app/blueprints/` — camada HTTP
 
`__init__.py` — função `register_blueprints(app)`, que registra os cinco blueprints.
 
`main.py` — blueprint `main`: página inicial com a lore (`/`), mecânicas (`/mechanics`), mapa de Creation (`/map`) e painel do usuário (`/dashboard`). Também registra em log o início de cada requisição.
 
`auth.py` — blueprint `auth`: cadastro (`/register`), login por nome de usuário ou e-mail (`/login`) e logout (`/logout`, somente POST). Redirecionamentos pelo parâmetro `next` só aceitam endereços do próprio site.
 
`characters.py` — blueprint `characters`: lista, criação, visualização, edição e exclusão das fichas do próprio usuário, mais a visualização somente leitura da ficha de um jogador pelo Narrador da campanha. O campo Player é sempre o nome do usuário logado e definido pelo servidor.
 
`campaigns.py` — blueprint `campaigns`: lista e criação de campanhas, entrada por código de convite, página da campanha, troca do personagem da campanha, edição e exclusão da campanha, CRUD de NPCs, remoção de jogadores, saída da campanha e o endereço de atualizações (`/campaigns/<id>/updates`) consultado pelas páginas abertas.
 
`sessions.py` — blueprint `sessions`: criação, visualização, edição, exclusão e troca de status (planejada/concluída) das sessões, notas (criar, editar, excluir), a tela ao vivo da sessão, a saída dela, o histórico de rolagens paginado e a rolagem de dados.
 
### Diretório `app/templates/` — páginas (Jinja2)
 
`base.html` — layout comum: barra de navegação, mensagens flash e rodapé. As demais páginas estendem este arquivo.
 
`home.html`, `mechanics.html`, `map.html` — páginas públicas de lore, mecânicas e mapa.
 
`dashboard.html` — resumo do usuário logado (personagens e campanhas).
 
`auth/` — `login.html` e `register.html`.
 
`characters/` — `list.html` (lista de personagens), `form.html` (construtor de ficha) e `detail.html` (ficha completa, também usada na visão do Narrador).
 
`campaigns/` — `list.html` (campanhas e formulário de entrada por código), `form.html` (criar/editar campanha), `detail.html` (página da campanha), `npc_form.html` (NPC) e `_roster.html` (painel do grupo atualizado ao vivo).
 
`sessions/` — `detail.html` (sessão, notas e histórico), `live.html` (tela ao vivo com dados), `form.html` (criar/editar sessão), `note_form.html` (editar nota) e os painéis atualizáveis `_active.html`, `_notes.html` e `_rolls.html`.
 
`errors/` — `403.html`, `404.html` e `500.html`.
 
### Diretório `app/static/` — arquivos estáticos
 
`css/styles.css` — tema escuro com dourado e componentes próprios da aplicação.
 
`assets/exalted_map.jpeg` — imagem do mapa de Creation, usada pelo Leaflet.
 
`js/character.js` — construtor de fichas no navegador: bônus por Caste, distribuição de pontos e contagem dos pontos gastos em tempo real.
 
`js/map.js` — marcadores clicáveis e janelas de detalhe dos sete locais do mapa.
 
`js/live_updates.js` — `LiveChannel`, o lado cliente do Observer: consulta periodicamente o endereço de atualizações e troca o HTML dos painéis marcados com `data-live-panel`.
 
`js/rolls_pager.js` — paginação do histórico de rolagens sem recarregar a página.
 
`js/session_live.js` — tela ao vivo: envio do formulário de dados e aviso de saída da sessão.
 
`js/session_notes.js` — envio de notas sem recarregar a página.
 
### Diretório `tests/` — testes automatizados (pytest)
 
`conftest.py` — fixtures compartilhadas (aplicação com banco SQLite em memória e CSRF desligado). `helpers.py` — funções auxiliares usadas pelos testes.
 
`test_app.py` — testes gerais: páginas públicas, cadastro, fichas e orçamento de pontos, fluxo de convite, 403 para quem não participa da campanha, nome do jogador travado, paginação de rolagens e blueprints.
 
`test_dice_rolls.py` — resultado das rolagens (sucesso, 10 duplo, dano, botch, parada zero), validações, exigência de presença e de participação, e eventos publicados.
 
`test_updates_feed.py` — endereço de atualizações: cursores, seleção de painéis, isolamento por campanha e sessão, notas privadas e controle de acesso.
 
`test_note_permissions.py` — quem pode criar, ler, editar e excluir notas (autor, Narrador, outros jogadores, visitantes).
 
`test_presence.py` — presença na tela ao vivo: batimento, expiração, saída e lista de ativos.
 
`test_login.py` — login e logout: credenciais inválidas, redirecionamento seguro, registro em log sem senhas e proteção CSRF.
 
---
 
## 3. Guia do usuário
### Usando a aplicação

**1. Acessar o site.** Para começar a utilizar a aplicação, acesse [https://gustavteixeira.pythonanywhere.com/](https://gustavteixeira.pythonanywhere.com/). Na página inicial, você poderá consultar as páginas públicas ou criar uma conta para acessar as funcionalidades da aplicação.

**2. Criar uma conta.** Na página inicial, clique em "Join the Chronicle" e informe nome de usuário (3 a 40 caracteres), e-mail e senha (mínimo de 8 caracteres) duas vezes. Ao concluir, você já entra logado e vai para o seu painel. Nas próximas vezes, entre em "Sign in" com nome de usuário ou e-mail; a opção "Remember me" mantém o login. Para sair, use o botão de logout da barra de navegação.

**3. Páginas públicas.** Sem precisar de conta, o menu oferece Lore (a história de Exalted), Mechanics (as regras básicas: Narrador e jogadores, criação de personagem, cenas, paradas de d10, sucessos, botches, Força de Vontade, Virtudes e stunts) e Map (o mapa de Creation, com marcadores clicáveis para Imperial City, Gem, The Lap, Paragon, Chiaroscuro, Nexus e Lookshy).

**4. Criar um personagem Solar.** Abra "Characters" e escolha "Create Solar". Informe o nome do personagem, a Caste (Dawn, Zenith, Twilight, Night ou Eclipse), o conceito, a Nature e a Anima. O campo Player aparece travado com o nome da sua conta e não pode ser alterado. Distribua os pontos de atributos: as categorias Físico, Social e Mental recebem prioridades de 8, 6 e 4 pontos, cada uma usada uma única vez, e cada atributo vai de 1 a 5. As cinco habilidades favorecidas pela Caste começam com um ponto e você pode distribuir até 20 pontos adicionais, com cada habilidade entre 0 e 5. Preencha também especialidades, Virtudes (1 a 5), Força de Vontade (1 a 10), Essência (1 a 5), motes e antecedentes. O navegador mostra os pontos gastos em tempo real, mas o servidor confere tudo de novo ao salvar, então valores fora das regras são recusados. Na lista de personagens você pode abrir, editar ou excluir cada ficha.

**5. Criar uma campanha como Narrador.** Abra "Campaigns", escolha criar campanha e informe o nome, o local inicial e a premissa. Quem cria a campanha vira o Narrador e recebe um código de convite único, exibido na página da campanha; compartilhe esse código com os jogadores. O Narrador pode editar ou excluir a campanha, cadastrar, editar e excluir NPCs, remover jogadores e criar, editar, excluir e marcar sessões como planejadas ou concluídas.

**6. Entrar numa campanha como jogador.** Em "Campaigns", digite o código de convite e, se quiser, escolha um dos seus personagens (também é possível entrar sem personagem e escolher depois, na página da campanha). A campanha passa a aparecer na sua lista e no painel. Você pode trocar o personagem da campanha quando quiser e sair da campanha a qualquer momento. O Narrador consegue ver, somente para leitura, a ficha do personagem que você atribuiu à campanha dele; fora isso, suas fichas são privadas.

**7. Sessões e notas.** Dentro de uma campanha, abra uma sessão para ver data, resumo, notas e histórico de rolagens. Qualquer participante pode escrever notas visíveis ao grupo; o autor pode editar e excluir as suas. O Narrador também pode marcar uma nota como "Storyteller only" (visível só para ele) e pode editar ou excluir qualquer nota.

**8. Tela ao vivo e rolagem de dados.** Na sessão, entre na tela ao vivo ("Join Session"). Ali aparece a lista de quem está presente naquele momento (quem fecha a página ou perde a conexão some da lista depois de cerca de 30 segundos) e o rolador de dados. Somente quem está na tela ao vivo pode rolar. Informe a quantidade de dados (0 a 50 dados), a dificuldade (1 a 10) e o tipo de rolagem, padrão ou dano. Cada dado é um d10 comparado com a dificuldade: dado igual ou acima dela é sucesso (verde) e abaixo é falha (vermelho). Na rolagem padrão, um 10 vale dois sucessos; na de dano, vale um. Se não houver nenhum sucesso e ao menos um dado mostrar 1, a rolagem é um botch. Todas as rolagens ficam salvas e aparecem no histórico da sessão, 20 por página.

**9. Atualizações sem recarregar.** O grupo (roster) da campanha, as notas, o histórico de rolagens e a lista de presentes se atualizam sozinhos quando alguém rola dados, escreve ou edita uma nota, entra, sai ou é removido da campanha, ou abre ou fecha a tela ao vivo. A página consulta o servidor a cada 3 a 5 segundos e pausa isso quando a aba está oculta.

**10. Horários.** Datas e horas das sessões são digitadas e exibidas no fuso configurado em `TIMEZONE` (padrão `America/Sao_Paulo`); internamente tudo é guardado em UTC.

### Instalação e execução local
 
Requer Python 3.10 ou mais novo.
 
No Windows (PowerShell), dentro da pasta do projeto:
 
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```
 
No macOS ou Linux:
 
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```
 
Depois, abra `http://127.0.0.1:5000` no navegador. Para parar o servidor, use `Ctrl+C`. As tabelas do banco são criadas sozinhas na primeira execução.
 
Nada é obrigatório na configuração, mas é possível criar um arquivo `.env` na raiz do projeto com `LOG_LEVEL`, `TIMEZONE`, `DATABASE_URL`, `SECRET_KEY` ou `SESSION_COOKIE_SECURE` para alterar os padrões.
 
Para rodar os testes:
 
```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```
 
Se o banco local estiver descartável e os models forem alterados, apague `instance/exalted.db`; um banco novo será criado na próxima execução (`db.create_all()` não altera tabelas já existentes).
 
### Rotas da aplicação
As rotas estão organizadas em cinco blueprints, conforme suas responsabilidades:

**Páginas públicas** (`main`)
- `GET /` — página inicial (lore).
- `GET /mechanics` — mecânicas do jogo.
- `GET /map` — mapa de Creation.
- `GET /dashboard` — painel do usuário (exige autenticação).

**Autenticação** (`auth`)
- `GET, POST /register` — cadastro.
- `GET, POST /login` — login.
- `POST /logout` — logout (exige autenticação).

**Personagens** (`characters`)
- `GET /characters` — lista de personagens.
- `GET, POST /characters/new` — criação de personagem.
- `GET /characters/<id>` — visualização da ficha.
- `GET, POST /characters/<id>/edit` — edição da ficha.
- `POST /characters/<id>/delete` — exclusão da ficha.
- `GET /campaigns/<campaign_id>/characters/<character_id>` — visualização somente leitura da ficha de um jogador pelo Narrador da campanha.

**Campanhas** (`campaigns`)
- `GET /campaigns` — lista de campanhas.
- `GET, POST /campaigns/new` — criação de campanha.
- `POST /campaigns/join` — entrada em campanha por código de convite.
- `GET /campaigns/<id>` — detalhes da campanha.
- `POST /campaigns/<id>/character` — alteração do personagem associado à campanha.
- `GET, POST /campaigns/<id>/edit` — edição da campanha.
- `POST /campaigns/<id>/delete` — exclusão da campanha.
- `POST /campaigns/<id>/npcs` — cadastro de NPC.
- `GET, POST /npcs/<id>/edit` — edição de NPC.
- `POST /npcs/<id>/delete` — exclusão de NPC.
- `POST /campaigns/<id>/members/<user_id>/remove` — remoção de jogador.
- `POST /campaigns/<id>/leave` — saída de campanha.
- `GET /campaigns/<id>/updates` — consulta do histórico de atualizações para os painéis em tempo real (retorna JSON).

**Sessões** (`sessions`)
- `POST /campaigns/<campaign_id>/sessions/new` — criação de sessão.
- `GET, POST /sessions/<id>` — visualização da sessão e criação de notas.
- `GET, POST /sessions/<id>/edit` — edição de sessão.
- `POST /sessions/<id>/delete` — exclusão de sessão.
- `POST /sessions/<id>/status` — alteração do status da sessão.
- `GET, POST /notes/<id>/edit` — edição de nota.
- `POST /notes/<id>/delete` — exclusão de nota.
- `GET /sessions/<id>/live` — tela ao vivo da sessão.
- `POST /sessions/<id>/live/leave` — saída da tela ao vivo.
- `GET /sessions/<id>/rolls` — histórico paginado de rolagens (retorna JSON com HTML e informações de paginação).
- `POST /sessions/<id>/roll` — execução de rolagem de dados (retorna JSON).

O controle de permissões é feito no servidor: quem não participa de uma campanha recebe a página 403, e ações do Narrador (editar campanha, NPCs, sessões, notas privadas, remover jogadores) são recusadas para jogadores.
 
### Limitações
 
O construtor de fichas e o rolador implementam as regras presentes no material original do grupo; não são uma implementação completa dos livros de Exalted. A aplicação é um apoio para gerenciar campanhas, e não uma mesa virtual completa: não há combate em grade, automação de iniciativa, chat ao vivo nem envio de arquivos. As atualizações ao vivo usam consultas periódicas (polling) em vez de WebSockets, o que é compatível com a hospedagem WSGI do PythonAnywhere.
