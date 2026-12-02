# Exalted Chronicle — Exalted 1st Edition Campaign Manager

A Flask web application based on the group's original Exalted 1E website. It keeps the original dark, gold-accented visual language and the supplied lore, mechanics, Solar character-builder categories, and Creation map locations, while adding accounts, persisted character sheets, campaigns, Storyteller tools, session records, notes, NPCs, and a d10 roller.

## Group and contribution division

- **Group name:** Exalted-Proj (the name used by the original project README)
- **Members and implementation responsibilities:** The uploaded files do not identify member names or individual contributions. Confirm the members and map the actual work to the following implementation areas before publication:
  - Requirements, architecture, Flask application factory, configuration, and logging — member to confirm.
  - SQLAlchemy models, authentication, and campaign membership/permissions — member to confirm.
  - Character builder, server-side point validation, and Exalted rules/dice roller — member to confirm.
  - Campaign, NPC, session, and note workflows — member to confirm.
  - Jinja templates, visual design, lore/mechanics/map, tests, README, and deployment — member(s) to confirm.
- **Application:** Exalted Chronicle — Exalted 1st Edition
- **Deployment URL:** To be added after publishing the application on PythonAnywhere.
- **GitHub repository URL:** To be added after the group creates/publishes the repository.

## Features

### Public reference pages

- **Lore:** retains the supplied history article, covering the Primordial Age, the Primordial War, the First Age, the Age of Bronze, and the return of the Solars.
- **Mechanics:** retains the supplied explanation of the Storyteller and players, character creation, scenes, d10 pools, successes, botches, Willpower, Virtues, and stunts.
- **Map of Creation:** retains the seven supplied location descriptions. The original `assets/exalted_map.jpeg` was not part of the uploaded files, so the project includes an original schematic SVG background. The old marker coordinates were measured against the missing JPEG and are only illustrative on this replacement; use the original JPEG and verify marker placement if the group has it.

### User accounts and character sheets

- Register, sign in, and sign out. Passwords are stored as password hashes.
- Create, view, edit, and delete Solar character sheets. The **Player** field is always your own account name: it is shown read-only in the builder and set by the server, so it cannot be changed (a tampered request is ignored).
- Character sheets store the Caste, concept, Nature, Anima, Physical/Social/Mental Attributes, Abilities, specialties, Virtues, Willpower, Essence, motes, and backgrounds.
- The browser provides live point-spend feedback. The server independently validates submitted values and point budgets, so bypassing JavaScript does not bypass the rules enforced by the application.
- Attribute priorities must use 8, 6, and 4 points exactly once. Attribute dots range from 1 to 5. The five Caste-favored Abilities receive a starting dot; up to 20 additional Ability dots can be distributed. Abilities range from 0 to 5. Willpower ranges from 1 to 10, Essence from 1 to 5, and Virtues from 1 to 5.

### Campaign and Storyteller tools

- Create a campaign; its creator becomes the Storyteller.
- Invite players using the campaign's unique invitation code.
- Players can join with one of their own characters or join before choosing a character, then update their campaign character later from the campaign page.
- The Storyteller can edit or delete their campaign, create/edit/delete NPCs, and create/edit/delete scheduled sessions.
- Every participant can open campaign sessions and add party-visible notes. Authors can edit/delete their own notes; the Storyteller can edit/delete all notes and can add private notes visible only to the Storyteller. The Storyteller can remove players, and players can leave campaigns.
- Each scheduled session has a live **Session** screen listing the campaign members currently present. Only members present on that screen can roll d10s; rolls are saved to the session record.
- **Live updates (no page reloads).** The party roster, session notes, roll history and the active-users list refresh on their own when someone rolls, posts a note, joins/leaves/is removed from the campaign, or enters/leaves the Session screen. See [Live updates](#live-updates-observer-pattern) below.

## Assignment requirements checklist

| Requirement | Implementation |
|---|---|
| At least 5 routes | More than 20 routes covering reference pages, authentication, characters, campaigns, sessions, NPCs, and dice rolls |
| At least 3 models | 9 models: `User`, `Character`, `Campaign`, `CampaignMembership`, `SessionRecord`, `SessionPresence`, `SessionNote`, `NPC`, and `RollRecord` |
| At least 2 forms | 10 Flask-WTF forms: registration, login, character, campaign, join campaign, character selection, session, session note, NPC, and dice roller |
| Debug / information logging | Python logging with a rotating file at `instance/logs/exalted.log`; `LOG_LEVEL` configures the logger independently of Flask debug mode (DEBUG logs request paths; important changes are INFO/WARNING) |
| Persistent storage | Flask-SQLAlchemy with SQLite by default |

## Technology

- Python and Flask
- Jinja2 templates
- Flask-WTF and WTForms (including CSRF protection)
- Flask-Login
- Flask-SQLAlchemy / SQLAlchemy (creates missing tables at startup)
- SQLite by default; another SQLAlchemy-supported database can be configured with `DATABASE_URL`
- python-dotenv for environment configuration; `LOG_LEVEL` controls logging, `TIMEZONE` controls displayed/entered local times, and production requires an explicitly configured `SECRET_KEY`
- Bootstrap 5, Leaflet, and the original custom CSS/JavaScript builder

## Application organization

```text
exalted-flask/
├── app/
│   ├── __init__.py              # Flask application factory, extension setup, logging
│   ├── extensions.py            # SQLAlchemy and Flask-Login instances
│   ├── forms.py                 # Flask-WTF forms
│   ├── models.py                # User, Character, Campaign, Membership, Session, NPC, Note, Roll, ChangeEvent
│   ├── events.py                # Observer pattern: EventBus (subject) + observers that record/log changes
│   ├── routes.py                # HTTP routes, permissions, validation, dice logic
│   ├── templates/
│   │   ├── base.html            # Shared navigation, flashes, footer
│   │   ├── home.html            # Supplied Exalted history/lore page
│   │   ├── mechanics.html       # Supplied mechanics page
│   │   ├── map.html             # Interactive Creation map
│   │   ├── dashboard.html       # Signed-in user's overview
│   │   ├── auth/                # Login and registration
│   │   ├── characters/          # Character list, builder, character detail
│   │   ├── campaigns/           # Campaign list, form, Storyteller dashboard, _roster.html live panel
│   │   └── sessions/            # Session details, live screen, _notes/_rolls/_active.html live panels
│   └── static/
│       ├── css/styles.css       # Supplied theme plus application components
│       ├── js/character.js      # Caste bonuses and client-side dot allocation
│       ├── js/live_updates.js   # LiveChannel: polls the change feed and refreshes panels (observer)
│       ├── js/session_live.js   # Live Session screen: dice form and leave beacon
│       ├── js/session_notes.js  # Posts notes without a reload
│       ├── js/map.js            # Leaflet markers and location popups
│       └── assets/creation-map.svg # Local map background; replaceable asset
├── instance/                    # Local SQLite database and log directory at runtime
├── tests/test_app.py            # Account, budget, permissions, and dice tests
├── pytest.ini                   # Ensures project root is on pytest's import path
├── config.py                    # Environment-based configuration
├── run.py                       # Local entry point and WSGI import target
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── .gitignore
└── README.md
```

## Installation and local execution

Python 3.10 or newer is recommended.

### Windows 10 (PowerShell)

1. Extract the ZIP to a normal user folder, such as `Documents\Exalted-Chronicle`. Do not extract it into `Windows`, `Program Files`, or another protected system folder.
2. Open PowerShell in the extracted `exalted-flask` folder. In File Explorer, open that folder, click the address bar, type `powershell`, and press Enter.
3. Check that Python is installed: `py --version`. Python 3.10 or newer is recommended. If `py` is not recognized, install Python from the official Python website and reopen PowerShell.
4. Create an isolated virtual environment and install the project packages without administrator privileges:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

5. Create a local environment file and set a secret key:

   ```powershell
   Copy-Item .env.example .env
   py -c "import secrets; print(secrets.token_hex(32))"
   notepad .env
   ```

   Copy the random value printed by Python into `.env`, filling the empty `SECRET_KEY=` value. Keep `APP_ENV=development` for local testing; the default environment without an explicit setting is production and refuses to start without a secret key. Keep `SESSION_COOKIE_SECURE=false` for local HTTP testing. Keep `.env` private; it is excluded from Git by `.gitignore`.
6. Start the application. The app creates any missing database tables automatically on startup; no migration command is required. The SQLite database is created at `instance/exalted.db`.

   ```powershell
   .\.venv\Scripts\python.exe run.py
   ```

7. Visit `http://127.0.0.1:5000` in your browser. The development server listens only on this computer. Stop it with `Ctrl+C` in PowerShell. Do not change the host to `0.0.0.0` or expose this development server to the internet.

If you change the models while the database is still disposable and do not need its contents, stop the app and delete `instance\exalted.db`; the next start will create a fresh database using the current models. `db.create_all()` creates missing tables but does not alter existing tables or columns.


To run the automated tests, install the test dependency and execute pytest:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The SQLite database is stored in `instance\exalted.db`; logs are stored in `instance\logs\exalted.log`. Back up the database before deleting or replacing the project folder.

### macOS / Linux

Run these commands from the extracted `exalted-flask` project directory. If `python3 -m venv` is unavailable on Debian/Ubuntu, install the `python3-venv` package first.

1. Create and activate a virtual environment, then install application and test dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -r requirements-dev.txt
   ```

2. Create `.env` only if it does not already exist, generate a secret, and edit the file:

   ```bash
   cp .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"
   nano .env
   ```

   Put the generated value after `SECRET_KEY=`. Keep `APP_ENV=development`, `LOG_LEVEL=DEBUG`, `TIMEZONE=America/Sao_Paulo`, and `SESSION_COOKIE_SECURE=false` for local HTTP testing. Do not overwrite an existing `.env` or its secret key.
3. Run the automated tests, then start the application:

   ```bash
   python -m pytest -q
   python run.py
   ```

   The app creates missing database tables automatically at startup; no migration command is required. Visit `http://127.0.0.1:5000`. Stop it with `Ctrl+C`. The development server binds only to this computer and should not be exposed directly to the internet.

If you change the models while the database is still disposable and do not need its contents, stop the app and delete `instance/exalted.db`; the next start creates a fresh database from the current models. `db.create_all()` creates missing tables but does not alter existing tables or columns.

## User guide

### 1. Create an account

Open **Join the Chronicle**, provide a username, email, and password, then submit the registration form. After registration the application signs you in and opens your dashboard.

### 2. Create a Solar character

Open **Characters → Create Solar**. Enter the character identity (the Player field is your account name and is locked) and choose one of the five Solar Castes. Select Physical, Social, and Mental priorities using 8, 6, and 4 points once each. Distribute Attribute dots within those budgets. The selected Caste determines the five favored Abilities, which start at one dot; distribute up to 20 more Ability dots. Enter specialties, Virtues, Willpower, Essence, motes, and backgrounds, then save. The server validates the submitted sheet before it is stored.

Open a saved sheet to review its values, edit it, or delete it.

### 3. Start a campaign as Storyteller

Open **Campaigns → Create campaign**, enter a name, starting location, and premise. The account that creates the campaign becomes its Storyteller. The campaign page displays a unique invitation code; share that code with your players.

The Storyteller can edit the campaign, schedule sessions, add NPCs, and record GM-only session notes.

### 4. Join a campaign as a player

Open **Campaigns**, enter the invitation code, and optionally select one of your character sheets. After joining, the campaign appears in your campaign hall and dashboard. Players can view session information, add party-visible notes, and use the campaign dice roller.

### 5. Run sessions and keep a chronicle

Open a campaign and select a session. The session page contains the date, session brief, notes and roll history; **Join Session** opens the live Session screen, where present members see each other and roll d10s. Players' notes are visible to the party. The Storyteller may choose **Storyteller only** for private preparation or secrets. The Storyteller can switch a session between planned and completed.

### 6. Roll dice

Choose a pool from 0 to 50 dice, a difficulty from 1 to 10, and either a standard or damage roll. For a standard roll, every 7–9 is one success and each 10 is two. For damage, a 10 counts as one success. A botch is recorded when a roll has no successes and at least one die shows 1. Every roll is stored and displayed in the campaign or session history.

## Complete route list

The application registers 34 application routes (plus Flask's static-file route). Access control is enforced server-side.

| Methods | URL | Purpose / permission |
|---|---|---|
| GET | `/` | Lore / home |
| GET | `/mechanics` | Rules reference |
| GET | `/map` | Creation map |
| GET, POST | `/register` | Account registration |
| GET, POST | `/login` | Account login |
| POST | `/logout` | Account logout |
| GET | `/dashboard` | Signed-in dashboard |
| GET | `/characters` | Own character list |
| GET, POST | `/characters/new` | Create own character |
| GET | `/characters/<character_id>` | View own character |
| GET | `/characters/<character_id>/edit` | Edit own character |
| POST | `/characters/<character_id>/delete` | Delete own character |
| GET | `/campaigns` | Campaign list / join form |
| GET, POST | `/campaigns/new` | Create campaign |
| POST | `/campaigns/join` | Join using invite code |
| GET | `/campaigns/<campaign_id>` | Campaign page (member only) |
| GET | `/campaigns/<campaign_id>/characters/<character_id>` | Assigned character sheet, read-only (Storyteller) |
| POST | `/campaigns/<campaign_id>/character` | Assign own character |
| GET, POST | `/campaigns/<campaign_id>/edit` | Edit campaign (Storyteller) |
| POST | `/campaigns/<campaign_id>/delete` | Delete campaign (Storyteller) |
| POST | `/campaigns/<campaign_id>/sessions/new` | Create session (Storyteller) |
| GET, POST | `/sessions/<session_id>` | View session / add note (member) |
| GET, POST | `/sessions/<session_id>/edit` | Edit session (Storyteller) |
| POST | `/sessions/<session_id>/delete` | Delete session (Storyteller) |
| POST | `/sessions/<session_id>/status` | Toggle planned/completed (Storyteller) |
| POST | `/campaigns/<campaign_id>/npcs` | Create NPC (Storyteller) |
| GET, POST | `/npcs/<npc_id>/edit` | Edit NPC (Storyteller) |
| POST | `/npcs/<npc_id>/delete` | Delete NPC (Storyteller) |
| GET, POST | `/notes/<note_id>/edit` | Edit own note or any note (Storyteller) |
| POST | `/notes/<note_id>/delete` | Delete own note or any note (Storyteller) |
| POST | `/campaigns/<campaign_id>/members/<user_id>/remove` | Remove player (Storyteller) |
| POST | `/campaigns/<campaign_id>/leave` | Leave campaign (player) |
| GET | `/sessions/<session_id>/live` | Live Session screen (member) |
| GET | `/campaigns/<campaign_id>/updates` | Live change feed polled by open pages: fresh HTML for stale panels; optional presence heartbeat (member) |
| POST | `/sessions/<session_id>/live/leave` | Leave the Session screen (member) |
| POST | `/sessions/<session_id>/roll` | Roll dice in session (active member only, JSON) |

## Deployment on PythonAnywhere

1. Push the application code to the group's GitHub repository, then create a PythonAnywhere account.
2. Open a Bash console on PythonAnywhere and clone the repository:

   ```bash
   git clone https://github.com/YOUR-GROUP/YOUR-REPOSITORY.git
   cd YOUR-REPOSITORY
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   # Edit .env: set SECRET_KEY, APP_ENV=production, LOG_LEVEL=INFO,
   # TIMEZONE=America/Sao_Paulo, SESSION_COOKIE_SECURE=true
   ```

3. Edit `.env` and set a long, random `SECRET_KEY`. Set `SESSION_COOKIE_SECURE=true` on the HTTPS PythonAnywhere deployment. Ensure the `instance/` directory is writable by the PythonAnywhere account. The default SQLite database will be located there.
4. In the PythonAnywhere **Web** tab, create a Flask web app using the Python version matching the virtual environment.
5. Set the virtualenv path to the repository's `.venv` directory.
6. Edit the WSGI configuration file and point it to the cloned repository. Example (replace the username and directory):

   ```python
   import sys
   project_home = '/home/YOUR_USERNAME/YOUR-REPOSITORY'
   if project_home not in sys.path:
       sys.path.insert(0, project_home)

   from run import app as application
   ```

7. Reload the web app from the PythonAnywhere **Web** tab and test registration, character creation, campaign creation, and a session roll.
8. Add the resulting application URL to the group submission and to the preamble above.

The application creates missing tables automatically when it starts. This lightweight setup is intended for the pre-launch project while its data is disposable. If the models change and you do not need the existing data, stop the application and delete `instance/exalted.db`; the next start creates a new database from the current models. Existing tables are not altered in place. Once the application has real users and valuable data, do not delete the live database when changing its structure; plan a non-destructive database update first.

## Live updates (observer pattern)

Open pages no longer need a manual reload. The design is an observer pattern on both ends:

**Server (`app/events.py`).** `EventBus` is the *subject*. Routes call `bus.publish(topic, campaign_id=..., session_id=...)` after a change, with topics `roster`, `notes`, `rolls` and `presence`, and know nothing about who listens. Observers are subscribed in `create_app`: `record_change` appends a row to the `ChangeEvent` table (the change feed) in the same transaction as the change, and `log_change` writes a debug log line. Because the feed lives in the database, it also works with several server processes. Silent departures (closed laptop, lost connection) are detected by the presence heartbeat and published as `presence` events too.

**Browser (`static/js/live_updates.js`).** `LiveChannel` is the client-side subject: it polls `GET /campaigns/<id>/updates?after=<last event id>&panels=...`. The server answers with the new cursor plus freshly rendered HTML (the same Jinja partials used for the first page load, so permissions such as Storyteller-only notes are applied server-side) for only those panels whose topics changed. Each element marked `data-live-panel="<name>"` is an observer that swaps in the new HTML; other scripts can `channel.subscribe(name, callback)`.

| Panel | Page | Refreshes when |
|---|---|---|
| `roster` | Campaign page | a player joins, leaves, is removed, or changes their campaign character |
| `notes` | Session page | a note is added, edited or deleted |
| `rolls` | Session page and live Session screen | a die roll is made |
| `active` | Live Session screen | someone enters/leaves the screen, or the roster changes |

Pages poll every 3 s (live screen, which doubles as the presence heartbeat) or 4–5 s (other pages, paused while the tab is hidden). To add a new live panel: create a `_panel.html` partial, add its topics to `PANEL_TOPICS` and a branch in `_render_panel` in `routes.py`, publish the event where the change happens, and mark the container with `data-live-panel`.

## Logging and tests

- Logs: `instance/logs/exalted.log` (rotating file handler).
- Run the basic tests after installing dependencies:

  ```bash
  pip install -r requirements-dev.txt
  pytest -q
  ```

The tests cover application initialization, account registration/login, character persistence, campaign creation, invitation-based membership, invalid Attribute point budgets, forbidden access to another campaign, botches, damage-roll 10s, the locked Player name, and the live change feed (rolls, notes, roster, presence, note privacy and membership checks).

## Notes and limitations

- The supplied source is presented as Exalted 1st Edition. The character builder and dice roller implement the allocation and resolution rules explicitly represented in the supplied JavaScript and mechanics page; they are not a complete implementation of every rule in the tabletop books.
- The application is a campaign-management companion, not a full virtual tabletop. It does not yet provide grid combat, initiative automation, map drawing, live chat, or file uploads. Live updates use short polling (every 3–5 s) rather than WebSockets, which keeps it compatible with PythonAnywhere's WSGI hosting.
- The Storyteller's ability to create and manage a campaign is permission-checked on the server. Character sheets are private to their owner by default. The Storyteller can view a read-only copy of a character sheet when its owner has assigned that character to the Storyteller’s campaign.
- The map image is a new schematic asset because the referenced JPEG was absent from the supplied files. The original seven location descriptions were retained. Their numeric coordinates came from the missing original JPEG and cannot be verified against the replacement schematic; if the group has `exalted_map.jpeg`, replace the SVG and restore/verify those original coordinates before presenting the map as geographically accurate.


## Complete route list

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Lore / home |
| GET | `/mechanics` | Rules reference |
| GET | `/map` | Creation map |
| GET, POST | `/register` | Register account |
| GET, POST | `/login` | Sign in |
| POST | `/logout` | Sign out |
| GET | `/dashboard` | User dashboard |
| GET | `/characters` | Character vault |
| GET, POST | `/characters/new` | Create character |
| GET | `/characters/<id>` | View owned character |
| GET, POST | `/characters/<id>/edit` | Edit owned character |
| POST | `/characters/<id>/delete` | Delete owned character |
| GET | `/campaigns` | Campaign list |
| GET, POST | `/campaigns/new` | Create campaign |
| POST | `/campaigns/join` | Join with invitation code |
| GET | `/campaigns/<id>` | Campaign overview |
| POST | `/campaigns/<id>/character` | Assign own character |
| GET, POST | `/campaigns/<id>/edit` | Edit campaign (Storyteller) |
| POST | `/campaigns/<id>/delete` | Delete campaign (Storyteller) |
| POST | `/campaigns/<id>/sessions/new` | Create session (Storyteller) |
| GET, POST | `/sessions/<id>` | View session / add note |
| GET, POST | `/sessions/<id>/edit` | Edit session (Storyteller) |
| POST | `/sessions/<id>/delete` | Delete session (Storyteller) |
| POST | `/sessions/<id>/status` | Toggle planned/completed |
| POST | `/campaigns/<id>/npcs` | Create NPC (Storyteller) |
| GET, POST | `/npcs/<id>/edit` | Edit NPC (Storyteller) |
| POST | `/npcs/<id>/delete` | Delete NPC (Storyteller) |
| GET | `/sessions/<id>/live` | Live Session screen |
| GET | `/campaigns/<id>/updates` | Live change feed: fresh HTML for stale panels (JSON) |
| POST | `/sessions/<id>/live/leave` | Leave the Session screen |
| POST | `/sessions/<id>/roll` | Roll dice in session (active members only) |
| GET | `/campaigns/<id>/characters/<character_id>` | Storyteller read-only character sheet |
| GET, POST | `/notes/<id>/edit` | Edit own note / Storyteller edit |
| POST | `/notes/<id>/delete` | Delete own note / Storyteller delete |
| POST | `/campaigns/<id>/members/<user_id>/remove` | Remove player (Storyteller) |
| POST | `/campaigns/<id>/leave` | Leave campaign (player) |

## Guia do usuário (Português)

1. **Criar conta:** acesse `Register`, informe nome de usuário, e-mail e senha.
2. **Criar personagem:** abra `Characters` e escolha `Create Solar`. Informe nome, jogador, Caste, conceito, Nature e Anima. Distribua os atributos usando as prioridades 8, 6 e 4 (cada uma uma única vez), respeitando o limite de cada categoria. Distribua até 20 pontos adicionais entre as Abilities; as cinco habilidades favorecidas pela Caste começam com um ponto. Salve a ficha.
3. **Criar campanha:** abra `Campaigns` e escolha `Create campaign`. Quem cria a campanha torna-se Storyteller e recebe um código de convite.
4. **Entrar em campanha:** outro usuário informa o código em `Join campaign`. Pode selecionar um personagem próprio ou fazer isso posteriormente na página da campanha.
5. **Gerenciar campanha:** o Storyteller pode editar a campanha, administrar o roster, remover jogadores, cadastrar/editar/excluir NPCs e criar/editar/excluir sessões.
6. **Participar de sessões:** participantes podem consultar sessões e registrar notas para o grupo. O Storyteller também pode registrar notas privadas. Autores podem editar/excluir suas próprias notas.
7. **Rolar dados:** informe o tamanho da parada, a dificuldade e o tipo de rolagem. Os resultados são armazenados no histórico da campanha ou sessão. Em rolagens normais, 7–9 vale um sucesso e 10 vale dois; em dano, 10 vale um. Uma rolagem sem sucessos que contenha ao menos um 1 é um botch.
8. **Horários:** datas e horas são inseridas/exibidas no fuso configurado em `TIMEZONE` (por padrão, `America/Sao_Paulo`); timestamps de auditoria são armazenados em UTC.

## Screenshots

Inclua nesta seção capturas reais das páginas Home, Character Builder, Campaign Detail (visão Storyteller), Session Detail e Map após executar a aplicação. As capturas não foram fabricadas: elas precisam ser obtidas do aplicativo em execução com dados de demonstração do grupo.
