import logging
from logging.config import fileConfig

from flask import current_app

from alembic import context

# Alembic's runtime config object — reads settings from alembic.ini
config = context.config

# Set up Python logging from alembic.ini (log levels, handlers, etc.)
fileConfig(config.config_file_name)
logger = logging.getLogger('alembic.env')


def get_engine():
    """
    Return the SQLAlchemy engine from Flask-SQLAlchemy.

    Flask-Migrate stores the db instance on the app as app.extensions['migrate'].db.
    This helper handles both Flask-SQLAlchemy v2 and v3 APIs.
    """
    try:
        # Flask-SQLAlchemy < 3
        return current_app.extensions['migrate'].db.get_engine()
    except (TypeError, AttributeError):
        # Flask-SQLAlchemy >= 3
        return current_app.extensions['migrate'].db.engine


def get_engine_url():
    """
    Build the database URL string from the Flask app's config.

    Flask-Migrate injects this into alembic.ini at runtime so migrations
    use SQLALCHEMY_DATABASE_URI (from .env / Config), not the placeholder
    in alembic.ini.
    """
    try:
        return get_engine().url.render_as_string(hide_password=False).replace(
            '%', '%%')
    except AttributeError:
        return str(get_engine().url).replace('%', '%%')


# Override alembic.ini's sqlalchemy.url with the real URL from Flask config.
# This runs inside a Flask app context (provided by `flask db ...` commands).
config.set_main_option('sqlalchemy.url', get_engine_url())

# The Flask-SQLAlchemy db instance registered by Migrate(app, db)
target_db = current_app.extensions['migrate'].db


def get_metadata():
    """
    Return the MetaData object Alembic uses for autogenerate.

    Autogenerate compares this metadata (your models) against the live DB
    to detect new tables, columns, etc.

    Flask-SQLAlchemy 3.x uses db.metadatas[None]; older versions use db.metadata.
    """
    if hasattr(target_db, 'metadatas'):
        return target_db.metadatas[None]
    return target_db.metadata


def run_migrations_offline():
    """
    Run migrations in 'offline' mode.

    Offline mode generates SQL as text without connecting to the database.
    Useful for reviewing SQL or environments where you can't connect live.

    Usage: flask db upgrade --sql
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=get_metadata(),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """
    Run migrations in 'online' mode (the normal path).

    Connects to the database and applies migration scripts directly.
    Usage: flask db upgrade
    """
    # Skip creating an empty migration when autogenerate finds no schema changes
    def process_revision_directives(context, revision, directives):
        if getattr(config.cmd_opts, 'autogenerate', False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info('No changes in schema detected.')

    # Extra Alembic options Flask-Migrate may pass (compare_type, etc.)
    conf_args = current_app.extensions['migrate'].configure_args
    if conf_args.get("process_revision_directives") is None:
        conf_args["process_revision_directives"] = process_revision_directives

    connectable = get_engine()

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=get_metadata(),
            **conf_args
        )

        with context.begin_transaction():
            context.run_migrations()


# Alembic picks offline vs online based on how the command was invoked
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()