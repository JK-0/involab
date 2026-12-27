# Contributing to InvoLab

Thanks for your interest! This guide covers setup, how the code is organized, and what a pull request needs. For architecture diagrams and every flow in detail, see the [product manual](docs/MANUAL.md).

## Development setup

You need Python 3.13 and the WeasyPrint system libraries.

```bash
git clone https://github.com/JK-0/involab.git
cd involab/app

# WeasyPrint libraries (Debian/Ubuntu; macOS: brew install pango)
sudo apt-get install -y libpango-1.0-0 libpangoft2-1.0-0 libpangocairo-1.0-0 \
    libglib2.0-0 libcairo2 libfontconfig1 libharfbuzz0b fonts-liberation

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # the defaults work for development
python manage.py migrate
python manage.py seed_templates   # built-in invoice templates
python manage.py createsuperuser
python manage.py runserver
```

Or with Docker: `cp .env.example .env && docker compose up`, then run `docker compose exec web python manage.py migrate` and `… seed_templates`.

With `DEBUG=true` the app uses SQLite and local file storage, so no other services are needed. `python manage.py seed_dummy_data you@example.com` adds sample data.

## Before opening a pull request

```bash
cd app
SECRET_KEY=test python manage.py check
SECRET_KEY=test python manage.py test
```

GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)) runs both on every push and pull request. A PR needs a green check.

## Where things live

| You want to change… | Look in |
|---|---|
| Models | `app/apps/db/models.py` (shared), or the feature app's `models.py` |
| The dashboard | `app/apps/user_admin/admin.py` (the per-user `AdminSite`) |
| Sign-in | `app/apps/user_admin/views.py`, `app/apps/db/backends.py` |
| PDF and email rendering | `app/common/invoice_render.py`, `app/common/invoice_email.py` |
| The REST API | `app/apps/api_v1/` |
| Credit purchases | `app/apps/billing/<gateway>/` |
| Client payments | `app/apps/invoice_payments/<gateway>/` |
| The AI assistant | `app/apps/assistant/` |
| Public pages | `app/apps/marketing/`, `app/templates/marketing/` |
| Settings and modules | `app/core/settings.py`, `app/core/loader.py` |
| MCP tools | `mcp_server/server.py` |

### Adding a feature module

1. Create an app under `app/apps/<name>/`.
2. Optionally add `conf.py` with `INSTALLED_APPS`, `MIDDLEWARE`, `AUTHENTICATION_BACKENDS` and `MODULE_SETTINGS`, which are merged into the settings.
3. Optionally add `urls.py` with `urlpatterns` and a `URL_PREFIX`, which are mounted automatically.
4. Add `'apps.<name>'` to `ENABLED_MODULES` in `app/core/settings.py`.
5. Add tests in `app/tests/test_<name>.py`.

### Adding a setting

Read it from the environment with a safe default, in `settings.py` or your module's `conf.py`. Document it in `app/.env.example` and in the [configuration reference](docs/MANUAL.md#8-configuration-reference).

## Guidelines

- **Never commit secrets.** Real values belong in `.env`, which is git-ignored, or your deployment's secret store. Use obvious placeholders in examples.
- **Scope every query to the user.** Dashboard and API code must only return the signed-in user's or key owner's data. Add a test that another user can't see it.
- **Credits:** anything that creates an invoice through the dashboard must deduct a credit in the same transaction.
- **Migrations:** include them with model changes (`python manage.py makemigrations`), and don't edit migrations that already exist.
- **Keep each PR focused** on one change, and explain what it does and why.
- **Update the docs** (README, manual, `.env.example`) when you change behavior or configuration.

By contributing, you agree that your work is released under the project's [Apache 2.0 license](LICENSE).

## Reporting bugs and ideas

Open an issue at https://github.com/JK-0/involab/issues with the steps to reproduce, what you expected, and what happened. **Report security problems privately** as described in [SECURITY.md](SECURITY.md).
