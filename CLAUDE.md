# Claude hygiene
Checks a Claude Code setup, and a team web app for hygiene and usage.
- Tests: `python3 -m unittest discover -s tests`, run in the root, in `usage-tracking/` and in `webapp/`
- Deploy the web app: `python3 webapp/deploy.py`
- The repo is public: no secrets, names or account ids
- Python 3.9+, standard library only (deploy.py also needs boto3)
- Files in `tests/golden/fixtures/` are broken on purpose. Do not fix them.
