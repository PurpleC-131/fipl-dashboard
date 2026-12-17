from sqlmodel import Session, create_engine

from app.config import DATABASE_URL

# SQLite needs this one extra setting to work with a web server
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)


def get_session():
    """Opens a session for one request and closes it afterwards."""
    with Session(engine) as session:
        yield session
