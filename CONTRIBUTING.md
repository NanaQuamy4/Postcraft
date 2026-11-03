# Contributing to Postcraft

Thanks for helping. Postcraft is built for independent designers, so the bar for every change is: does it make posting finished work easier for someone who isn't technical?

## Ways to help

- **Report a bug or confusing step:** open an issue. Say what you did, what you expected and what happened. Screenshots help. Never paste API keys, tokens or your `.env`.
- **Suggest a feature:** open an issue describing the problem first, before the solution.
- **Improve the setup guides:** the instructions shown in the setup wizard live in `core/settings.py` (`help`, `link` and `steps` on each setting). If a link or a Meta screen has changed, fixing it there fixes it for everyone.
- **Send code:** see below.

## Setting up

You need Windows, Python 3.11+ and Node 20+.

```
pip install -r requirements.txt
pip install playwright pyinstaller        # tests and building
cd frontend && npm install && cd ..
python main.py                            # runs at http://127.0.0.1:8765
```

To work on the interface with live reload, keep `python main.py` running and run `npm run dev` in `frontend/`.

Use a separate data folder so testing never touches your real account:

```
set POSTCRAFT_HOME=%TEMP%\postcraft-dev
set POSTCRAFT_PORT=8799
python main.py
```

## Before you open a pull request

1. Run the tests. All three must pass:
   ```
   python tests/test_projects.py
   python tests/test_page_token.py
   python tests/ui_smoke.py
   ```
   They use throwaway data, simulated Facebook responses and the installed Edge, and they never post anything.
2. If you changed the interface, run `npm run build` in `frontend/` and commit the updated `web/dist/`. Installs use those built files and don't need Node.
3. Keep changes focused: one fix or feature per pull request.
4. Match the surrounding code: short comments that explain *why*, plain language in anything a user sees.

## Ground rules for the code

- **Never post without the user's approval.** Every path to publishing goes through `core/projects.py` and the scheduler.
- **Secrets stay encrypted and on the user's computer.** Add new keys to the schema in `core/settings.py` with `secret=True`. Never log or return them unmasked.
- **No personal defaults.** Nothing specific to one brand, place or person in code or defaults.
- **New settings** go in `SCHEMA` in `core/settings.py` and `SETTING_KEYS` in `frontend/src/api.ts`. Add a `link` and `steps` if users have to get the value from somewhere.

## License

Postcraft is licensed under the [GNU AGPL-3.0](LICENSE). By contributing, you agree that your contributions are licensed under the same terms.
