# Exalted Chronicle — Exalted 1st Edition Campaign Manager

A Flask web application based on the group's original Exalted 1E website. It keeps the original dark, gold-accented visual language and the supplied lore, mechanics, Solar character-builder categories, and Creation map locations, while adding accounts, persisted character sheets, campaigns, Storyteller tools, session records, notes, NPCs, and a d10 roller.

## Group and contribution division

- **Group name:** [PREENCHER — nome do grupo]
- **Members and implementation responsibilities:**

  | Member | Responsibilities |
  |---|---|
  | [PREENCHER — nome 1] | Requirements, architecture, application factory, configuration, logging |
  | [PREENCHER — nome 2] | SQLAlchemy models, authentication, campaign membership/permissions |
  | [PREENCHER — nome 3] | Character builder, server-side point validation, dice roller |
  | [PREENCHER — nome 4] | Campaign, NPC, session and note workflows |
  | [PREENCHER — nome 5] | Templates, visual design, lore/mechanics/map, tests, README, deployment |

  Adjust the rows to the real members and the real division of work.
- **Application:** Exalted Chronicle — Exalted 1st Edition
- **Deployment URL:** [PREENCHER — https://USUARIO.pythonanywhere.com]
- **GitHub repository URL:** [PREENCHER — https://github.com/USUARIO/REPOSITORIO]

## Features

### Public reference pages

- **Lore:** retains the supplied history article, covering the Primordial Age, the Primordial War, the First Age, the Age of Bronze, and the return of the Solars.
- **Mechanics:** retains the supplied explanation of the Storyteller and players, character creation, scenes, d10 pools, successes, botches, Willpower, Virtues, and stunts.
- **Map of Creation:** the original map image (`assets/exalted_map.jpeg`) with clickable markers for the seven supplied locations (Imperial City, Gem, The Lap, Paragon, Chiaroscuro, Nexus, Lookshy), built with Leaflet.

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
| At least 5 routes | 37 routes in 5 blueprints (`main`, `auth`, `characters`, `campaigns`, `sessions`) covering reference pages, authentication, characters, campaigns, sessions, NPCs, and dice rolls |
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
web_proj_2/
├── app/
│   ├── __init__.py              # Flask application factory, extension setup, logging
│   ├── extensions.py            # SQLAlchemy and Flask-Login instances
│   ├── forms.py                 # Flask-WTF forms
│   ├── models.py                # User, Character, Campaign, Membership, Session, NPC, Note, Roll, ChangeEvent
│   ├── events.py                # Observer pattern: EventBus (subject) + observers that record/log changes
│   ├── blueprints/              # HTTP layer, one Flask Blueprint per area
│   │   ├── __init__.py          # register_blueprints(app)
│   │   ├── main.py              # blueprint "main": lore, mechanics, map, dashboard, request debug log
│   │   ├── auth.py              # blueprint "auth": register, login, logout
│   │   ├── characters.py        # blueprint "characters": own sheets CRUD + Storyteller read-only view
│   │   ├── campaigns.py         # blueprint "campaigns": campaigns, membership, NPCs, roster, live change feed
│   │   └── sessions.py          # blueprint "sessions": sessions, notes, live Session screen, dice rolls
│   ├── access.py                # Shared permission helpers (campaign membership, Storyteller check)
│   ├── sheet.py                 # Character-sheet rules and server-side point-budget validation
│   ├── realtime.py              # Dice rolling, presence heartbeat, roll pagination, live panel rendering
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
│       ├── js/rolls_pager.js    # Roll history pages (20 rolls each) without reloading
│       ├── js/session_live.js   # Live Session screen: dice form and leave beacon
│       ├── js/session_notes.js  # Posts notes without a reload
│       ├── js/map.js            # Leaflet markers and location popups
│       └── assets/exalted_map.jpeg # Original map of Creation (Leaflet image overlay)
├── migrations/                  # Alembic initial schema (not used at runtime; app uses db.create_all())
├── instance/                    # Local SQLite database and log directory at runtime
├── .github/workflows/tests.yml  # GitHub Actions: runs pytest on every push and pull request
├── tests/test_app.py            # Account, budget, permissions, dice, live feed and blueprint/url_for tests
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
2. Open PowerShell in the extracted project folder. In File Explorer, open that folder, click the address bar, type `powershell`, and press Enter.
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


The tests also run automatically on GitHub Actions (`.github/workflows/tests.yml`) on every push and pull request; results appear in the repository's **Actions** tab.

To run the automated tests, install the test dependency and execute pytest:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The SQLite database is stored in `instance\exalted.db`; logs are stored in `instance\logs\exalted.log`. Back up the database before deleting or replacing the project folder.

### macOS / Linux

Run these commands from the extracted project directory. If `python3 -m venv` is unavailable on Debian/Ubuntu, install the `python3-venv` package first.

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

Choose a pool from 0 to 50 dice, a difficulty from 1 to 10, and either a standard or damage roll. The difficulty is the number each die is compared with: a die equal to or above it is a success (green) and a die below it is a failure (red). For a standard roll a success on a 10 counts as two; for damage, a 10 counts as one. A roll with at least one success succeeds. A botch is recorded when a roll has no successes and at least one die shows 1. Every roll is stored and displayed in the campaign or session history.

## Complete route list

The application registers 37 application routes (plus Flask's static-file route), split across five blueprints. Endpoint names are `<blueprint>.<function>` and are used with `url_for`, e.g. `url_for('campaigns.detail', campaign_id=1)`. The URLs themselves are unchanged. Access control is enforced server-side.

| Blueprint | Module | Endpoints |
|---|---|---|
| `main` | `app/blueprints/main.py` | `home`, `mechanics`, `map_page`, `dashboard` |
| `auth` | `app/blueprints/auth.py` | `register`, `login`, `logout` |
| `characters` | `app/blueprints/characters.py` | `index`, `new`, `detail`, `edit`, `delete`, `campaign_detail` |
| `campaigns` | `app/blueprints/campaigns.py` | `index`, `new`, `join`, `detail`, `update_character`, `edit`, `delete`, `add_npc`, `edit_npc`, `delete_npc`, `remove_member`, `leave`, `updates` |
| `sessions` | `app/blueprints/sessions.py` | `create`, `detail`, `edit`, `delete`, `toggle_status`, `edit_note`, `delete_note`, `live`, `live_leave`, `rolls`, `roll` |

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
| GET | `/sessions/<session_id>/rolls?page=N` | One page of the roll history as JSON/HTML (member) |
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

Pages poll every 3 s (live screen, which doubles as the presence heartbeat) or 4–5 s (other pages, paused while the tab is hidden). To add a new live panel: create a `_panel.html` partial, add its topics to `PANEL_TOPICS` and a branch in `render_panel` in `app/realtime.py`, publish the event where the change happens, and mark the container with `data-live-panel`.

## Logging and tests

- Logs: `instance/logs/exalted.log` (rotating file handler).
- Run the basic tests after installing dependencies:

  ```bash
  pip install -r requirements-dev.txt
  pytest -q
  ```

The tests live in `tests/` (`conftest.py` holds the shared fixtures, `helpers.py` the shared helper functions):

| File | Covers |
|---|---|
| `test_app.py` | smoke tests: registration, characters and point budgets, invitation flow, 403 for outsiders, live feed basics, pagination, blueprint/`url_for` checks |
| `test_dice_rolls.py` | green/red dice vs. difficulty, double 10s, damage, botches, pool 0, input validation, presence and membership requirements, stored records and events |
| `test_updates_feed.py` | `/campaigns/<id>/updates`: cursors, panel selection, per-session and per-campaign scoping, heartbeat, private notes, access control |
| `test_note_permissions.py` | who can write, read, edit and delete notes (author, Storyteller, other players, outsiders, anonymous), visibility rules, validation, events |
| `test_presence.py` | live-screen presence: heartbeat, expiry and reaping, leaving, active panel, per-session tracking, access control |
| `test_login.py` | invalid credentials, validation, logging without passwords, safe `next` redirects, logout, CSRF |

## Notes and limitations

- The supplied source is presented as Exalted 1st Edition. The character builder and dice roller implement the allocation and resolution rules explicitly represented in the supplied JavaScript and mechanics page; they are not a complete implementation of every rule in the tabletop books.
- The application is a campaign-management companion, not a full virtual tabletop. It does not yet provide grid combat, initiative automation, map drawing, live chat, or file uploads. Live updates use short polling (every 3–5 s) rather than WebSockets, which keeps it compatible with PythonAnywhere's WSGI hosting.
- The Storyteller's ability to create and manage a campaign is permission-checked on the server. Character sheets are private to their owner by default. The Storyteller can view a read-only copy of a character sheet when its owner has assigned that character to the Storyteller’s campaign.


## Guia do usuário (Português)

1. **Criar conta:** acesse `Register`, informe nome de usuário, e-mail e senha.
2. **Criar personagem:** abra `Characters` e escolha `Create Solar`. Informe nome, jogador, Caste, conceito, Nature e Anima. Distribua os atributos usando as prioridades 8, 6 e 4 (cada uma uma única vez), respeitando o limite de cada categoria. Distribua até 20 pontos adicionais entre as Abilities; as cinco habilidades favorecidas pela Caste começam com um ponto. Salve a ficha.
3. **Criar campanha:** abra `Campaigns` e escolha `Create campaign`. Quem cria a campanha torna-se Storyteller e recebe um código de convite.
4. **Entrar em campanha:** outro usuário informa o código em `Join campaign`. Pode selecionar um personagem próprio ou fazer isso posteriormente na página da campanha.
5. **Gerenciar campanha:** o Storyteller pode editar a campanha, administrar o roster, remover jogadores, cadastrar/editar/excluir NPCs e criar/editar/excluir sessões.
6. **Participar de sessões:** participantes podem consultar sessões e registrar notas para o grupo. O Storyteller também pode registrar notas privadas. Autores podem editar/excluir suas próprias notas.
7. **Rolar dados:** informe o tamanho da parada, a dificuldade e o tipo de rolagem. Os resultados são armazenados no histórico da campanha ou sessão. A dificuldade é comparada com cada dado: acima dela é sucesso (verde), igual é empate (amarelo, sem sucesso) e abaixo é falha (vermelho). Em rolagens normais, um 10 acima da dificuldade vale dois sucessos; em dano, vale um. Uma rolagem sem sucessos que contenha ao menos um 1 é um botch.
8. **Horários:** datas e horas são inseridas/exibidas no fuso configurado em `TIMEZONE` (por padrão, `America/Sao_Paulo`); timestamps de auditoria são armazenados em UTC.

## Screenshots

Inclua nesta seção capturas reais das páginas Home, Character Builder, Campaign Detail (visão Storyteller), Session Detail e Map após executar a aplicação. As capturas não foram fabricadas: elas precisam ser obtidas do aplicativo em execução com dados de demonstração do grupo.
